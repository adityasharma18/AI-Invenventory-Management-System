from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from sqlalchemy.orm import Session
from ..database import get_db
from .auth import get_current_user, require_roles
from ..models import Product, StockHistory
from ..schemas import ProductCreate, ProductResponse
from datetime import datetime
from typing import Optional
import pandas as pd
import io
import math
import re
from sqlalchemy.exc import IntegrityError

router = APIRouter(dependencies=[Depends(get_current_user)],
    prefix="/products",
    tags=["Products"]
)


# ── Create product ─────────────────────────────────────────────────────────
@router.post("/", response_model=ProductResponse, dependencies=[Depends(require_roles("admin", "manager"))])
def create_product(product: ProductCreate, db: Session = Depends(get_db)):

    # duplicate SKU check
    existing = db.query(Product).filter(Product.sku == product.sku).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"SKU '{product.sku}' already exists")

    db_product = Product(
        **product.dict(),
        created_at = datetime.utcnow(),
        updated_at = datetime.utcnow(),
        is_active  = True,
    )

    db.add(db_product)
    db.commit()
    db.refresh(db_product)

    return db_product


# ── Get all products ───────────────────────────────────────────────────────
@router.get("/", response_model=list[ProductResponse])
def get_products(
    db:       Session = Depends(get_db),
    category: Optional[str] = Query(None, description="Filter by category"),
    search:   Optional[str] = Query(None, description="Search by name or SKU"),
    low_stock: bool         = Query(False, description="Only show low stock items"),
    skip:     int           = Query(0,  ge=0),
    limit:    int           = Query(100, ge=1, le=500),
):
    query = db.query(Product).filter(Product.is_active == True)

    if category:
        query = query.filter(Product.category == category)

    if search:
        query = query.filter(
            Product.name.ilike(f"%{search}%") |
            Product.sku.ilike(f"%{search}%")
        )

    if low_stock:
        query = query.filter(Product.stock <= Product.reorder_point)

    return query.offset(skip).limit(limit).all()


# ── Get single product ─────────────────────────────────────────────────────
@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):

    product = db.query(Product).filter(
        Product.id == product_id,
        Product.is_active == True
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return product


# ── Update product ─────────────────────────────────────────────────────────
@router.put("/{product_id}", response_model=ProductResponse, dependencies=[Depends(require_roles("admin", "manager", "staff"))])
def update_product(product_id: int, product: ProductCreate, db: Session = Depends(get_db)):

    db_product = db.query(Product).filter(
        Product.id == product_id,
        Product.is_active == True
    ).first()

    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    old_stock = db_product.stock

    for key, value in product.dict(exclude_unset=True).items():
        setattr(db_product, key, value)

    db_product.updated_at = datetime.utcnow()

    # log stock change if stock was updated
    new_stock = product.dict().get("stock")
    if new_stock is not None and new_stock != old_stock:
        history = StockHistory(
            product_id   = product_id,
            change       = new_stock - old_stock,
            stock_before = old_stock,
            stock_after  = new_stock,
            action       = "adjustment",
            created_at   = datetime.utcnow(),
        )
        db.add(history)

    db.commit()
    db.refresh(db_product)

    return db_product


# ── Soft delete ────────────────────────────────────────────────────────────
@router.delete("/{product_id}", dependencies=[Depends(require_roles("admin", "manager", "staff"))])
def delete_product(product_id: int, db: Session = Depends(get_db)):

    db_product = db.query(Product).filter(
        Product.id == product_id,
        Product.is_active == True
    ).first()

    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    db_product.is_active  = False
    db_product.updated_at = datetime.utcnow()
    db.commit()

    return {"message": f"Product '{db_product.name}' deleted"}


# ── Bulk upload via CSV ────────────────────────────────────────────────────
MAX_UPLOAD_BYTES = 5 * 1024 * 1024   # 5 MB

# accepted header spellings for each field (after normalising: lower-case, words joined by "_")
COLUMN_ALIASES: dict[str, list[str]] = {
    "name":          ["name", "product_name", "product", "item_name", "item", "product_title", "title"],
    "sku":           ["sku", "sku_code", "product_code", "item_code", "code"],
    "stock":         ["stock", "quantity", "qty", "stock_qty", "stock_quantity", "in_stock", "on_hand", "units"],
    "price":         ["price", "selling_price", "sale_price", "unit_price", "mrp", "retail_price"],
    "category":      ["category", "product_category", "type", "group", "department"],
    "cost_price":    ["cost_price", "cost", "purchase_price", "buying_price", "unit_cost"],
    "reorder_point": ["reorder_point", "reorder_level", "min_stock", "minimum_stock", "reorder_threshold"],
    "reorder_qty":   ["reorder_qty", "reorder_quantity", "reorder_amount"],
    "description":   ["description", "desc", "details", "product_description", "notes"],
}
REQUIRED_FIELDS = ["name", "sku", "stock", "price"]

_NUMBER_JUNK = re.compile(r"[₹$€£,\s]|\brs\.?|\binr\b", re.IGNORECASE)


def _normalise_header(h: str) -> str:
    """'Product Name ' → 'product_name', 'Price (₹)' → 'price', strips a UTF-8 BOM."""
    h = str(h).replace("\ufeff", "").strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", h).strip("_")


def _decode_csv(raw: bytes) -> str:
    # utf-8-sig drops the BOM Excel adds; cp1252 covers "CSV (Windows)" exports
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise HTTPException(status_code=400, detail="Could not read the file. Save it as 'CSV UTF-8' and try again.")


def _cell(row: dict, field: str, mapping: dict) -> str:
    col = mapping.get(field)
    return "" if col is None else str(row.get(col, "")).strip()


def _number(raw: str, label: str, *, integer: bool = False, required: bool = False, default=None):
    if raw == "":
        if required:
            raise ValueError(f"{label} is empty")
        return default
    cleaned = _NUMBER_JUNK.sub("", raw)
    try:
        value = float(cleaned)
    except ValueError:
        raise ValueError(f"{label} must be a number (got '{raw}')")
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a number (got '{raw}')")
    if value < 0:
        raise ValueError(f"{label} can't be negative (got '{raw}')")
    if integer:
        if value != int(value):
            raise ValueError(f"{label} must be a whole number (got '{raw}')")
        return int(value)
    return value


@router.post("/bulk-upload", dependencies=[Depends(require_roles("admin", "manager"))])
def bulk_upload_products(file: UploadFile = File(...), db: Session = Depends(get_db)):

    filename = (file.filename or "").lower()
    if filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Excel files aren't supported. In Excel use File → Save As → 'CSV UTF-8', then upload that.")
    if not filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are allowed")

    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is too large (max 5 MB)")
    if not raw.strip():
        raise HTTPException(status_code=400, detail="The file is empty")

    try:
        # dtype=str keeps SKUs like '00123' intact; keep_default_na=False keeps empty cells as ""
        df = pd.read_csv(io.StringIO(_decode_csv(raw)), dtype=str, keep_default_na=False, skipinitialspace=True)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Could not parse the CSV file. Check that it is comma-separated.")

    # ── match the file's headers to our fields ──
    headers = {_normalise_header(c): c for c in df.columns}
    mapping: dict[str, str] = {}
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in headers and headers[alias] not in mapping.values():
                mapping[field] = headers[alias]
                break

    missing = [f for f in REQUIRED_FIELDS if f not in mapping]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required column(s): {', '.join(missing)}. Found columns: {', '.join(map(str, df.columns))}",
        )

    renamed = {field: col for field, col in mapping.items() if _normalise_header(col) != field}
    ignored = [c for c in df.columns if c not in mapping.values()]

    # ── existing SKUs in one query (instead of one per row) ──
    file_skus = {str(s).strip() for s in df[mapping["sku"]] if str(s).strip()}
    existing_skus = {s for (s,) in db.query(Product.sku).filter(Product.sku.in_(file_skus)).all()} if file_skus else set()

    added, skipped, errors = [], [], []
    seen_in_file: dict[str, int] = {}
    now = datetime.utcnow()

    for i, row in enumerate(df.to_dict(orient="records")):
        line = i + 2  # +1 for header, +1 for 1-based rows as shown in Excel

        if all(str(v).strip() == "" for v in row.values()):
            continue  # skip blank lines

        try:
            name = _cell(row, "name", mapping)
            sku  = _cell(row, "sku", mapping)
            if not name:
                raise ValueError("name is empty")
            if not sku:
                raise ValueError("sku is empty")

            if sku in seen_in_file:
                raise ValueError(f"SKU '{sku}' appears more than once in this file (first on row {seen_in_file[sku]})")
            seen_in_file[sku] = line

            if sku in existing_skus:
                skipped.append(sku)
                continue

            product = Product(
                name          = name,
                sku           = sku,
                category      = _cell(row, "category", mapping) or "General",
                description   = _cell(row, "description", mapping) or None,
                stock         = _number(_cell(row, "stock", mapping), "stock", integer=True, required=True),
                price         = _number(_cell(row, "price", mapping), "price", required=True),
                cost_price    = _number(_cell(row, "cost_price", mapping), "cost_price"),
                reorder_point = _number(_cell(row, "reorder_point", mapping), "reorder_point", integer=True, default=10),
                reorder_qty   = _number(_cell(row, "reorder_qty", mapping), "reorder_qty", integer=True, default=50),
                is_active     = True,
                created_at    = now,
                updated_at    = now,
            )
            db.add(product)
            added.append(sku)

        except ValueError as e:
            errors.append({"row": line, "error": str(e)})

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Some SKUs were added by someone else during the upload. Please upload the file again.")

    return {
        "message":         f"{len(added)} product{'s' if len(added) != 1 else ''} added",
        "added":           added,
        "skipped":         skipped,
        "errors":          errors,
        "columns_renamed": renamed,   # e.g. {"name": "product_name"}
        "columns_ignored": ignored,
    }
