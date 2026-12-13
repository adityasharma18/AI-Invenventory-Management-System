"""
Monthly demand forecasting.

Picks the strongest model the data can support:
  * 1-2 months   -> Moving Average
  * 3-5 months   -> Exponential Smoothing
  * 6+ months    -> ARIMA, with the order chosen automatically by AIC
                    (seasonal ARIMA is also tried once there are 24+ months)

If ARIMA can't run (statsmodels missing/blocked, the fit fails, or every
candidate gives a nonsense forecast) it falls back to Exponential Smoothing,
so the endpoint always returns a forecast instead of an error.
"""
import math
import warnings

import numpy as np

ARIMA_MIN_POINTS     = 6
SMOOTHING_MIN_POINTS = 3
SEASONAL_MIN_POINTS  = 24
Z95                  = 1.96
# a candidate forecasting more than this multiple of the biggest month ever seen is rejected
MAX_GROWTH_FACTOR    = 3.0


def _point(label, value, lower, upper):
    return {
        "month":            label,
        "predicted_demand": round(max(0.0, float(value)), 2),
        "lower_bound":      round(max(0.0, float(lower)), 2),
        "upper_bound":      round(max(0.0, float(upper)), 2),
    }


# ── Moving average (1-2 points) ────────────────────────────────────────────
def _moving_average(y: np.ndarray, labels: list[str]) -> tuple[list, str]:
    avg = float(y.mean())
    # with so little data the spread is a guess: at least ±20% of the average
    spread = Z95 * max(float(y.std()), 0.2 * avg)
    return [_point(l, avg, avg - spread, avg + spread) for l in labels], "Moving Average"


# ── Simple exponential smoothing (no statsmodels needed) ──────────────────
def _exp_smoothing(y: np.ndarray, labels: list[str]) -> tuple[list, str]:
    best_alpha, best_sse, best_level = 0.5, math.inf, float(y[0])
    for alpha in np.arange(0.1, 1.0, 0.1):
        level, sse = float(y[0]), 0.0
        for v in y[1:]:
            sse  += (v - level) ** 2
            level = alpha * v + (1 - alpha) * level
        if sse < best_sse:
            best_alpha, best_sse, best_level = float(alpha), sse, level

    sigma = math.sqrt(best_sse / max(1, len(y) - 1))
    points = []
    for h, label in enumerate(labels, start=1):
        spread = Z95 * sigma * math.sqrt(1 + (h - 1) * best_alpha ** 2)
        points.append(_point(label, best_level, best_level - spread, best_level + spread))
    return points, f"Exponential Smoothing (α={best_alpha:.1f})"


# ── ARIMA with automatic order selection ──────────────────────────────────
def _choose_d(y: np.ndarray) -> int:
    """1 if the series has a trend (KPSS says non-stationary), else 0."""
    from statsmodels.tsa.stattools import kpss
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            _, p_value, *_ = kpss(y, regression="c", nlags="auto")
        return 1 if p_value < 0.05 else 0
    except Exception:
        return 1


def _arima_candidates(n: int, d: int):
    if d == 0:
        orders = [((1, 0, 0), "c"), ((0, 0, 1), "c"), ((1, 0, 1), "c"), ((2, 0, 0), "c")]
    else:
        orders = [((0, 1, 1), "n"), ((1, 1, 0), "n"), ((1, 1, 1), "n"),
                  ((0, 1, 1), "t"), ((1, 1, 0), "t")]
        if n >= 12:
            orders.append(((2, 1, 2), "n"))
    for order, trend in orders:
        p, _, q = order
        # keep a few spare observations per estimated parameter
        if n >= p + q + d + (trend != "n") + 4:
            yield order, (0, 0, 0, 0), trend
    if n >= SEASONAL_MIN_POINTS:
        yield (1, d, 0), (1, 0, 0, 12), ("c" if d == 0 else "n")
        yield (0, d, 1), (0, 0, 1, 12), ("c" if d == 0 else "n")


def _arima(y: np.ndarray, labels: list[str]) -> tuple[list, str]:
    from statsmodels.tsa.arima.model import ARIMA   # lazy: API still starts if it can't load

    d       = _choose_d(y)
    ceiling = MAX_GROWTH_FACTOR * max(float(y.max()), 1.0)
    best    = None

    for order, seasonal, trend in _arima_candidates(len(y), d):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = ARIMA(y, order=order, seasonal_order=seasonal, trend=trend).fit()
                fc  = fit.get_forecast(steps=len(labels))
                mean, ci = np.asarray(fc.predicted_mean), np.asarray(fc.conf_int(alpha=0.05))
        except Exception:
            continue
        if not math.isfinite(fit.aic) or not np.all(np.isfinite(mean)) or not np.all(np.isfinite(ci)):
            continue
        if mean.max() > ceiling:          # runaway extrapolation
            continue
        if best is None or fit.aic < best[0]:
            best = (fit.aic, order, seasonal, trend, mean, ci)

    if best is None:
        raise RuntimeError("no ARIMA candidate produced a usable forecast")

    _, order, seasonal, trend, mean, ci = best
    name = f"ARIMA{order}".replace(" ", "")
    if seasonal != (0, 0, 0, 0):
        name = "Seasonal " + f"ARIMA{order}{seasonal[:3]}[12]".replace(" ", "")
    if trend == "t":
        name += " with drift"
    points = [_point(l, mean[i], ci[i, 0], ci[i, 1]) for i, l in enumerate(labels)]
    return points, name


# ── Public entry point ─────────────────────────────────────────────────────
def demand_forecast(sales_data: list[int | float], horizon: int = 3,
                    labels: list[str] | None = None) -> dict:
    """
    Forecast future monthly demand.

    Args:
        sales_data: monthly sales, oldest first, one value per calendar month
                    (months with no sales must be included as 0)
        horizon:    how many future months to forecast
        labels:     names for the forecast months, e.g. ["Jan 2027", ...]

    Returns:
        dict with model, historical_points, forecast_horizon, forecast[, model_note]
        or {"error", "message"} when there is no data at all.
    """
    y = np.asarray([v for v in (sales_data or []) if v is not None], dtype=float)
    y = y[np.isfinite(y)]
    if len(y) == 0:
        return {"error": "No sales data provided", "message": "Forecast model failed"}

    if labels is None or len(labels) != horizon:
        labels = [f"Month {len(y) + i + 1}" for i in range(horizon)]

    notes = []
    if len(y) >= ARIMA_MIN_POINTS:
        y, capped = _cap_spikes(y)
        if capped:
            notes.append(f"{capped} unusually high month(s) were capped so one-off spikes don't inflate the forecast.")

    if len(y) < SMOOTHING_MIN_POINTS:
        forecast, model = _moving_average(y, labels)
        notes.append(f"Only {len(y)} month(s) of history. Forecast improves with 3+ months; ARIMA needs {ARIMA_MIN_POINTS}+.")
    elif len(y) < ARIMA_MIN_POINTS or np.ptp(y) == 0:
        forecast, model = _exp_smoothing(y, labels)
        if len(y) < ARIMA_MIN_POINTS:
            notes.append(f"{len(y)} months of history. ARIMA starts at {ARIMA_MIN_POINTS} months.")
    else:
        try:
            forecast, model = _arima(y, labels)
        except Exception as e:
            forecast, model = _exp_smoothing(y, labels)
            notes.append(f"ARIMA unavailable ({type(e).__name__}); used Exponential Smoothing instead.")

    result = {
        "model":             model,
        "historical_points": int(len(y)),
        "forecast_horizon":  horizon,
        "forecast":          forecast,
    }
    if notes:
        result["model_note"] = " ".join(notes)
    return result


def _cap_spikes(y: np.ndarray) -> tuple[np.ndarray, int]:
    """Cap months far above the usual level (median + 6 × MAD). Returns (series, how many capped)."""
    median = float(np.median(y))
    mad    = float(np.median(np.abs(y - median)))
    if mad == 0:
        return y, 0
    cap  = median + 6 * 1.4826 * mad
    mask = y > cap
    if not mask.any():
        return y, 0
    return np.where(mask, cap, y), int(mask.sum())
