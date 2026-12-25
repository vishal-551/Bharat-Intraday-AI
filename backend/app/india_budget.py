"""INR budget allocation and sizing with an explicit Risk Guardian gate.

NSE derivative lot sizes are time-sensitive. The caller must supply the
current lot size and its as-of date from NSE's official permitted-lot-size
report; stale or unverified metadata is blocked rather than guessed.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import math
from typing import Any

NSE_LOT_SIZE_SOURCE = "https://www.nseindia.com/static/products-services/equity-derivatives-contract-information"
MAX_LOT_METADATA_AGE_DAYS = 3


def _positive(value: Any, name: str, allow_zero: bool = False) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(result) or (result < 0 if allow_zero else result <= 0):
        raise ValueError(f"{name} must be {'non-negative' if allow_zero else 'positive'}")
    return result


def validate_nse_lot_metadata(*, lot_size: Any, as_of: str | date | None,
                              source: str | None, today: date | None = None) -> dict:
    """Validate supplied lot metadata against NSE source provenance and freshness."""
    errors = []
    try:
        lot = int(lot_size)
        if isinstance(lot_size, bool) or lot <= 0 or float(lot_size) != lot:
            raise ValueError
    except (TypeError, ValueError):
        lot = None
        errors.append("A positive whole-number lot size from the current NSE report is required.")

    try:
        effective_date = as_of if isinstance(as_of, date) else date.fromisoformat(str(as_of))
    except (TypeError, ValueError):
        effective_date = None
        errors.append("NSE lot-size as_of date must be supplied in YYYY-MM-DD format.")

    if source != "NSE_PERMITTED_LOT_SIZE_REPORT":
        errors.append("Lot-size source must be the official NSE permitted-lot-size report.")
    if effective_date:
        current = today or datetime.now(timezone.utc).date()
        age = (current - effective_date).days
        if age < 0:
            errors.append("NSE lot-size as_of date cannot be in the future.")
        elif age > MAX_LOT_METADATA_AGE_DAYS:
            errors.append("NSE lot-size metadata is stale; refresh from the current NSE report.")
    return {
        "valid": not errors,
        "lot_size": lot,
        "as_of": effective_date.isoformat() if effective_date else None,
        "source": source,
        "source_url": NSE_LOT_SIZE_SOURCE,
        "errors": errors,
    }


def calculate_india_budget(
    *,
    capital: Any,
    risk_percent: Any,
    cash_buffer_percent: Any,
    max_position_exposure_percent: Any,
    entry: Any,
    stop: Any,
    product_type: str = "CASH",
    lot_size: Any = None,
    lot_size_as_of: str | date | None = None,
    lot_size_source: str | None = None,
    existing_gross_exposure: Any = 0,
    today: date | None = None,
) -> dict:
    """Calculate a conservative whole-share/whole-lot budget; no margin assumptions."""
    cap = _positive(capital, "capital")
    risk_pct = _positive(risk_percent, "risk_percent")
    buffer_pct = _positive(cash_buffer_percent, "cash_buffer_percent", allow_zero=True)
    exposure_pct = _positive(max_position_exposure_percent, "max_position_exposure_percent")
    price = _positive(entry, "entry")
    stop_price = _positive(stop, "stop")
    existing = _positive(existing_gross_exposure, "existing_gross_exposure", allow_zero=True)
    product = str(product_type).upper()
    if risk_pct > 10 or buffer_pct >= 100 or exposure_pct > 500:
        raise ValueError("risk_percent must be <=10, cash_buffer_percent <100 and max_position_exposure_percent <=500")
    if product not in {"CASH", "FUTURES", "OPTIONS"}:
        raise ValueError("product_type must be CASH, FUTURES or OPTIONS")
    if stop_price == price:
        raise ValueError("entry and stop must differ")

    lot_meta = None
    lot = 1
    blockers = []
    if product in {"FUTURES", "OPTIONS"}:
        lot_meta = validate_nse_lot_metadata(
            lot_size=lot_size, as_of=lot_size_as_of, source=lot_size_source, today=today
        )
        if not lot_meta["valid"]:
            blockers.extend(lot_meta["errors"])
        else:
            lot = lot_meta["lot_size"]

    risk_budget = cap * risk_pct / 100
    cash_reserve = cap * buffer_pct / 100
    deployable_capital = max(0.0, cap - cash_reserve)
    max_position_value = cap * exposure_pct / 100
    remaining_exposure_capacity = max(0.0, max_position_value - existing)
    per_unit_risk = abs(price - stop_price)
    risk_qty = math.floor(risk_budget / per_unit_risk)
    capital_qty = math.floor(deployable_capital / price)
    exposure_qty = math.floor(remaining_exposure_capacity / price)
    raw_qty = min(risk_qty, capital_qty, exposure_qty)
    quantity = (raw_qty // lot) * lot if product in {"FUTURES", "OPTIONS"} and lot_meta and lot_meta["valid"] else (raw_qty if product == "CASH" else 0)

    estimated_risk = quantity * per_unit_risk
    position_value = quantity * price
    risk_limited = risk_qty <= min(capital_qty, exposure_qty)
    capital_limited = capital_qty <= min(risk_qty, exposure_qty)
    exposure_limited = exposure_qty <= min(risk_qty, capital_qty)
    binding = []
    if risk_limited: binding.append("risk_budget")
    if capital_limited: binding.append("deployable_capital_after_cash_buffer")
    if exposure_limited: binding.append("max_position_exposure")

    if product in {"FUTURES", "OPTIONS"} and (not lot_meta or not lot_meta["valid"]):
        blockers.append("Derivative quantity cannot be calculated until current NSE lot metadata is verified.")
    if quantity <= 0:
        blockers.append("Available budget and risk limits do not fund one whole share/lot.")

    return {
        "status": "BLOCK" if blockers else "CALCULATED",
        "currency": "INR",
        "product_type": product,
        "capital": round(cap, 2),
        "risk_budget_inr": round(risk_budget, 2),
        "cash_buffer_percent": round(buffer_pct, 2),
        "cash_reserve_inr": round(cash_reserve, 2),
        "deployable_capital_inr": round(deployable_capital, 2),
        "max_position_exposure_percent": round(exposure_pct, 2),
        "max_position_value_inr": round(max_position_value, 2),
        "remaining_exposure_capacity_inr": round(remaining_exposure_capacity, 2),
        "entry": price,
        "stop": stop_price,
        "risk_per_unit_inr": round(per_unit_risk, 4),
        "risk_limited_quantity": risk_qty,
        "capital_limited_quantity": capital_qty,
        "exposure_limited_quantity": exposure_qty,
        "suggested_quantity": quantity,
        "suggested_lots": quantity // lot if product in {"FUTURES", "OPTIONS"} and lot_meta and lot_meta["valid"] else None,
        "lot_size": lot if product in {"FUTURES", "OPTIONS"} and lot_meta and lot_meta["valid"] else None,
        "lot_metadata": lot_meta,
        "estimated_stop_risk_inr": round(estimated_risk, 2),
        "position_value_inr": round(position_value, 2),
        "binding_limits": binding,
        "blockers": list(dict.fromkeys(blockers)),
        "methodology": "Quantity is the minimum of stop-risk, post-buffer deployable capital and remaining exposure capacity, floored to whole shares or current verified NSE lots. Derivative margin is not estimated; full notional exposure is reserved conservatively.",
        "mode": "RESEARCH_ONLY_NO_ORDER_EXECUTION",
    }
