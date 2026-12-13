from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from ..database import get_db, SessionLocal
from .auth import get_current_user, require_roles
from ..models import Product, Order, SalesHistory
from ..ml.forecast_model import demand_forecast
from .product import _decode_csv, _normalise_header, _number, MAX_UPLOAD_BYTES
from collections import defaultdict
from datetime import date, datetime
from typing import Optional
import calendar
import io
import logging
import threading
import time
import pandas as pd

router = APIRouter(dependencies=[Depends(get_current_user)], prefix="/forecast", tags=["Forecast"])

MAX_HISTORY_MONTHS = 60       # only the last 5 years feed the model
log = logging.getLogger("uvicorn.error")


# ── Month helpers ──────────────────────────────────────────────────────────
def _month_start(d) -> date:
    return date(d.year, d.month, 1)


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def _label(d: date) -> str:
    return d.strftime("%b %Y")            # "Jan 2027"


def _future_labels(start: date, horizon: int) -> list[str]:
    return [_label(_add_months(start, i)) for i in range(horizon)]


# ── Build the monthly sales series ─────────────────────────────────────────
def _monthly_series(db: Session, product_ids: Optional[list[int]] = None) -> dict:
    """
    Monthly units sold, oldest first, from orders (cancelled ones excluded)
    plus imported sales history.

    * Months with no sales are filled in as 0 instead of being skipped.
    * The current month is left out because it isn't finished yet; if it is
      the only month with sales, it is projected to a full month instead.

    Returns {"months": [date], "values": [float], "next_month": date, "partial": bool}
    """
    totals: dict[date, float] = defaultdict(float)

    oq = db.query(Order.created_at, Order.quantity).filter(
        or_(Order.status.is_(None), func.lower(Order.status) != "cancelled")
    )
    hq = db.query(SalesHistory.month, SalesHistory.quantity)
    if product_ids is not None:
        oq = oq.filter(Order.product_id.in_(product_ids))
        hq = hq.filter(SalesHistory.product_id.in_(product_ids))

    for created_at, qty in oq.all():
        if created_at is not None and qty:
            totals[_month_start(created_at)] += qty
    for month, qty in hq.all():
        totals[_month_start(month)] += qty or 0

    today      = datetime.utcnow().date()
    this_month = _month_start(today)
    totals     = {m: v for m, v in totals.items() if m <= this_month}   # ignore bad future dates

    if not totals:
        return {"months": [], "values": [], "next_month": this_month, "partial": False}

    first = min(totals)
    if first < this_month:
        last  = _add_months(this_month, -1)
        first = max(first, _add_months(last, -(MAX_HISTORY_MONTHS - 1)))
        months, m = [], first
        while m <= last:
            months.append(m)
            m = _add_months(m, 1)
        return {
            "months":     months,
            "values":     [totals.get(m, 0.0) for m in months],
            "next_month": this_month,
            "partial":    False,
        }

    # only this month has sales so far -> project it to a full month
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    projected     = totals[this_month] * days_in_month / today.day
    return {
        "months":     [this_month],
        "values":     [round(projected, 2)],
        "next_month": _add_months(this_month, 1),
        "partial":    True,
    }


def _history_payload(series: dict) -> dict:
    history = [
        {"month": _label(m), "actual": round(v, 2)}
        for m, v in zip(series["months"], series["values"])
    ]
    if series["partial"] and history:
        history[-1]["month"] += " (so far)"
    return {
        "history":     history,
        "months_used": [m.strftime("%Y-%m") for m in series["months"]],
    }


# ── Result cache ───────────────────────────────────────────────────────────
# Fitting ARIMA is slow on a small server, so a result is reused until the
# underlying sales data changes (or a new month starts).
_cache: dict = {}
_cache_lock = threading.Lock()
_CACHE_MAX = 500


def _data_version(db: Session, product_ids: Optional[list[int]]) -> tuple:
    oq = db.query(func.count(Order.id), func.coalesce(func.sum(Order.quantity), 0), func.max(Order.updated_at))
    hq = db.query(func.count(SalesHistory.id), func.coalesce(func.sum(SalesHistory.quantity), 0), func.max(SalesHistory.updated_at))
    if product_ids is not None:
        oq = oq.filter(Order.product_id.in_(product_ids))
        hq = hq.filter(SalesHistory.product_id.in_(product_ids))
    return (tuple(map(str, oq.one())), tuple(map(str, hq.one())), str(datetime.utcnow().date()))


def _cached_forecast(db: Session, product_ids: Optional[list[int]], horizon: int):
    """(series, model result) for these products, reusing a cached fit when the data hasn't changed."""
    key     = (tuple(product_ids) if product_ids is not None else "all", horizon)
    version = _data_version(db, product_ids)
    hit = _cache.get(key)
    if hit and hit[0] == version:
        return hit[1], hit[2]

    with _cache_lock:                      # one fit at a time; others wait for it
        hit = _cache.get(key)
        if hit and hit[0] == version:
            return hit[1], hit[2]
        series = _monthly_series(db, product_ids)
        result = _run_model(series, horizon) if series["values"] else None
        if len(_cache) >= _CACHE_MAX:
            _cache.clear()
        _cache[key] = (version, series, result)
        return series, result


def warm_forecast_cache():
    """Pre-compute the global forecast, then every product's, after startup."""
    try:
        db = SessionLocal()
        try:
            started = time.time()
            _cached_forecast(db, None, 3)
            log.info("forecast cache: global ready in %.1fs", time.time() - started)
            for (pid,) in db.query(Product.id).filter(Product.is_active == True).all():
                _cached_forecast(db, [pid], 3)
            log.info("forecast cache: all products ready in %.1fs", time.time() - started)
        finally:
            db.close()
    except Exception:
        log.exception("forecast cache warm-up failed")


def _run_model(series: dict, horizon: int) -> dict:
    labels = _future_labels(series["next_month"], horizon)
    result = demand_forecast(series["values"], horizon=horizon, labels=labels)
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    if series["partial"]:
        note = "Based on this month's sales so far, projected to a full month."
        result["model_note"] = f"{note} {result['model_note']}" if result.get("model_note") else note
    return result


def _lead_time(product: Product) -> int:
    supplier = getattr(product, "supplier", None)
    return (supplier.lead_time_days if supplier and supplier.lead_time_days else 7)


def _stock_metrics(product: Product, avg_monthly_demand: float) -> dict:
    daily = avg_monthly_demand / 30
    return {
        "reorder_point":      int(daily * _lead_time(product) * 1.2),
        "days_of_stock_left": int(product.stock / daily) if daily > 0 else None,
    }


# ── Cold start: category average ───────────────────────────────────────────
def _get_category_monthly_avg(db: Session, category: str) -> int:
    """
    Average monthly sales per product in a category, used for products with no
    sales of their own yet.
    """
    cat_ids = [p.id for p in db.query(Product.id).filter(Product.category == category).all()]
    if not cat_ids:
        return 10   # safe baseline for a brand-new category

    series = _monthly_series(db, cat_ids)
    if not series["values"]:
        return 10

    avg_cat_monthly = sum(series["values"]) / len(series["values"])
    return max(5, int(round(avg_cat_monthly / len(cat_ids))))


# ── Global forecast (all products combined) ────────────────────────────────
@router.get("/")
def get_forecast(
    db:      Session = Depends(get_db),
    horizon: int = Query(3, ge=1, le=12, description="Months to forecast"),
):
    series, result = _cached_forecast(db, None, horizon)

    if result is None:
        return {
            "model":             "N/A",
            "historical_points": 0,
            "forecast_horizon":  horizon,
            "forecast":          [],
            "history":           [],
            "recommended_stock": 0,
            "months_used":       [],
            "message":           "No sales data yet. Add orders, or upload past sales under 'Sales history' below.",
        }

    predicted = [f["predicted_demand"] for f in result["forecast"]]
    recommended = int(sum(predicted) / len(predicted) * 1.2) if predicted else 0   # +20% safety buffer

    return {
        **result,
        **_history_payload(series),
        "recommended_stock": recommended,
    }


# ── Sales history import ───────────────────────────────────────────────────
HISTORY_ALIASES: dict[str, list[str]] = {
    "date":     ["date", "month", "period", "order_date", "sale_date", "sales_date", "sold_on",
                 "invoice_date", "day", "sales_month"],
    "sku":      ["sku", "sku_code", "product_code", "item_code", "code", "product_sku"],
    "quantity": ["quantity", "qty", "units", "units_sold", "quantity_sold", "qty_sold", "sold",
                 "sales", "sales_qty", "demand"],
}

# day-first before month-first: 03/04/2026 is 3 April. US-style dates still
# work when the day is over 12 (e.g. 04/25/2026).
_DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
    "%Y-%m", "%Y/%m", "%m-%Y", "%m/%Y",
    "%b %Y", "%B %Y", "%b-%Y", "%B-%Y", "%b-%y", "%b %y",
    "%d-%b-%Y", "%d %b %Y", "%d-%b-%y", "%d %B %Y", "%d-%B-%Y",
    "%m/%d/%Y", "%m-%d-%Y",
]


def _parse_month(raw: str) -> date:
    value = raw.strip()
    if not value:
        raise ValueError("date is empty")
    try:
        return _month_start(datetime.fromisoformat(value))
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return _month_start(datetime.strptime(value, fmt))
        except ValueError:
            continue
    raise ValueError(f"date '{raw}' not recognised (use YYYY-MM-DD, DD/MM/YYYY or YYYY-MM)")


@router.post("/sales-history", dependencies=[Depends(require_roles("admin", "manager"))])
def upload_sales_history(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Import past sales from a CSV with columns date, sku, quantity.
    Daily rows are added up per month. Uploading a month again replaces it,
    so re-uploading the same file is safe. Stock levels are not changed.
    """
    filename = (file.filename or "").lower()
    if filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="That's an Excel file. In Excel use File → Save As → 'CSV UTF-8', then upload the .csv.")

    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File is larger than 5 MB. Split it into smaller files.")
    if not raw.strip():
        raise HTTPException(status_code=400, detail="The file is empty.")

    try:
        df = pd.read_csv(io.StringIO(_decode_csv(raw)), dtype=str, keep_default_na=False)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the CSV. Check that it is comma-separated.")

    if df.empty:
        raise HTTPException(status_code=400, detail="The file has headers but no rows.")

    normalised = {_normalise_header(c): c for c in df.columns}
    mapping = {}
    for field, aliases in HISTORY_ALIASES.items():
        for alias in aliases:
            if alias in normalised:
                mapping[field] = normalised[alias]
                break
    missing = [f for f in HISTORY_ALIASES if f not in mapping]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing column(s): {', '.join(missing)}. Required: date, sku, quantity. "
                   f"Found: {', '.join(map(str, df.columns))}.",
        )

    products = {
        p.sku.strip().lower(): p.id
        for p in db.query(Product.id, Product.sku).filter(Product.is_active == True).all()
        if p.sku
    }
    this_month = _month_start(datetime.utcnow())

    errors: list[str] = []
    totals: dict[tuple[int, date], int] = defaultdict(int)
    for i, row in enumerate(df.to_dict("records"), start=2):     # row 1 is the header
        try:
            sku = str(row[mapping["sku"]]).strip()
            if not sku:
                raise ValueError("sku is empty")
            product_id = products.get(sku.lower())
            if product_id is None:
                raise ValueError(f"no product with SKU '{sku}'")
            month = _parse_month(str(row[mapping["date"]]))
            if month >= this_month:
                raise ValueError(f"{_label(month)} isn't over yet. Only past months can be imported; record current sales as orders")
            if month.year < 2000:
                raise ValueError(f"date '{row[mapping['date']]}' is too old")
            qty = _number(str(row[mapping["quantity"]]).strip(), "quantity", integer=True, required=True)
            totals[(product_id, month)] += qty
        except ValueError as e:
            errors.append(f"Row {i}: {e}")

    added = updated = 0
    if totals:
        product_ids = {pid for pid, _ in totals}
        months      = {m for _, m in totals}
        existing = {
            (h.product_id, h.month): h
            for h in db.query(SalesHistory).filter(
                SalesHistory.product_id.in_(product_ids), SalesHistory.month.in_(months)
            ).all()
        }
        for (pid, month), qty in totals.items():
            row = existing.get((pid, month))
            if row:
                row.quantity   = qty
                row.updated_at = datetime.utcnow()
                updated += 1
            else:
                db.add(SalesHistory(product_id=pid, month=month, quantity=qty))
                added += 1
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="Another upload changed the same months at the same time. Please try again.")

    return {
        "message":         f"Saved {added + updated} product-month total(s) ({added} new, {updated} replaced).",
        "rows_read":       len(df),
        "months_added":    added,
        "months_replaced": updated,
        "products":        len({pid for pid, _ in totals}),
        "skipped":         len(errors),
        "errors":          errors,
    }


@router.get("/sales-history/summary")
def sales_history_summary(db: Session = Depends(get_db)):
    rows, products, first, last = db.query(
        func.count(SalesHistory.id),
        func.count(func.distinct(SalesHistory.product_id)),
        func.min(SalesHistory.month),
        func.max(SalesHistory.month),
    ).one()
    return {
        "rows":        rows,
        "products":    products,
        "first_month": _label(first) if first else None,
        "last_month":  _label(last) if last else None,
    }


@router.delete("/sales-history", dependencies=[Depends(require_roles("admin", "manager"))])
def clear_sales_history(
    sku: Optional[str] = Query(None, description="Only clear this product's history"),
    db:  Session = Depends(get_db),
):
    q = db.query(SalesHistory)
    if sku:
        product = db.query(Product).filter(func.lower(Product.sku) == sku.strip().lower()).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"No product with SKU '{sku}'")
        q = q.filter(SalesHistory.product_id == product.id)
    deleted = q.delete(synchronize_session=False)
    db.commit()
    return {"message": f"Deleted {deleted} sales-history row(s).", "deleted": deleted}


# ── Per-product forecast ───────────────────────────────────────────────────
@router.get("/{product_id}")
def get_product_forecast(
    product_id: int,
    db:         Session = Depends(get_db),
    horizon:    int = Query(3, ge=1, le=12),
):
    product = db.query(Product).filter(
        Product.id == product_id,
        Product.is_active == True
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    series, result = _cached_forecast(db, [product_id], horizon)

    # ── No sales at all: use the category average ──
    if result is None:
        fallback_avg = _get_category_monthly_avg(db, product.category)
        labels = _future_labels(series["next_month"], horizon)
        return {
            "product_id":        product_id,
            "product_name":      product.name,
            "current_stock":     product.stock,
            **_stock_metrics(product, fallback_avg),
            "model":             "Category Average (Cold Start Fallback)",
            "historical_points": 0,
            "forecast_horizon":  horizon,
            "forecast":          [{"month": l, "predicted_demand": fallback_avg} for l in labels],
            "history":           [],
            "message":           f"No order history. Using category '{product.category}' average.",
            "months_used":       [],
        }

    predicted = [f["predicted_demand"] for f in result["forecast"]]
    avg_monthly_demand = sum(predicted) / len(predicted) if predicted else 0

    return {
        "product_id":    product_id,
        "product_name":  product.name,
        "current_stock": product.stock,
        **_stock_metrics(product, avg_monthly_demand),
        **result,
        **_history_payload(series),
    }
