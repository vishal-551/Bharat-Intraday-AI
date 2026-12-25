"""India-specific pre-trade risk gate.

Inspired by the modular proposal -> budget -> risk-gate workflow in
Jakeschincariol/trader-skill (MIT). This implementation is independently
written for Indian cash, futures and options research. It never routes orders.
"""
from __future__ import annotations

import math
import re
from typing import Any

SYMBOL_RE = re.compile(r"^[A-Z0-9&.-]{1,32}$")
PRODUCTS = {"CASH", "FUTURES", "OPTIONS"}
SIDES = {"LONG", "SHORT"}


def evaluate_india_trade_proposal(
    proposal: dict[str, Any],
    account: dict[str, Any],
    policy: dict[str, Any] | None = None,
    market_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return an explainable PASS/BLOCK verdict for one hypothetical India trade.

    All monetary values are INR. The caller must supply a verified price,
    current account risk and derivative lot size from a current authoritative
    source. Missing freshness is a hard block, not silently assumed fresh.
    """
    cfg = {
        "max_trade_risk_pct": 1.0,
        "max_daily_loss_pct": 2.0,
        "max_gross_exposure_pct": 100.0,
        "allow_intraday_short": False,
    }
    cfg.update(policy or {})
    ctx = market_context or {}
    reasons: list[str] = []
    warnings: list[str] = []

    symbol = str(proposal.get("symbol", "")).strip().upper()
    product = str(proposal.get("product_type", "CASH")).strip().upper()
    side = str(proposal.get("side", "LONG")).strip().upper()
    quantity = proposal.get("quantity")
    entry = proposal.get("entry")
    stop = proposal.get("stop")
    capital = account.get("capital")
    daily_loss = account.get("realized_daily_loss", 0)
    open_risk = account.get("open_stop_risk", 0)
    gross_exposure = account.get("gross_exposure", 0)

    def number(value: Any, label: str, *, allow_zero: bool = False) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError):
            reasons.append(f"{label} must be a valid number")
            return None
        if not math.isfinite(result) or (result < 0 if allow_zero else result <= 0):
            reasons.append(f"{label} must be {'non-negative' if allow_zero else 'positive'}")
            return None
        return result

    if not SYMBOL_RE.fullmatch(symbol):
        reasons.append("symbol must be a valid NSE/BSE-style symbol (uppercase letters, digits, &, dot or hyphen)")
    if product not in PRODUCTS:
        reasons.append("product_type must be CASH, FUTURES or OPTIONS")
    if side not in SIDES:
        reasons.append("side must be LONG or SHORT")

    cap = number(capital, "account capital")
    entry_value = number(entry, "entry price")
    stop_value = number(stop, "stop price")
    daily_loss_value = number(daily_loss, "realized daily loss", allow_zero=True)
    open_risk_value = number(open_risk, "open stop risk", allow_zero=True)
    exposure_value = number(gross_exposure, "gross exposure", allow_zero=True)

    qty = None
    if isinstance(quantity, bool):
        reasons.append("quantity must be a positive whole number")
    else:
        try:
            qty_num = float(quantity)
            if not math.isfinite(qty_num) or qty_num <= 0 or not qty_num.is_integer():
                raise ValueError
            qty = int(qty_num)
        except (TypeError, ValueError):
            reasons.append("quantity must be a positive whole number")

    lot_size = proposal.get("lot_size")
    if product in {"FUTURES", "OPTIONS"}:
        try:
            lot = int(lot_size)
            if lot <= 0 or float(lot_size) != lot:
                raise ValueError
            if qty is not None and qty % lot:
                reasons.append(f"quantity must be a multiple of the supplied current exchange lot size ({lot})")
        except (TypeError, ValueError):
            reasons.append("derivative proposal requires a current exchange lot_size; do not assume an old lot size")
    elif lot_size is not None:
        warnings.append("lot_size is ignored for cash-equity quantity")

    if side == "LONG" and entry_value is not None and stop_value is not None and stop_value >= entry_value:
        reasons.append("LONG stop must be below entry")
    if side == "SHORT" and entry_value is not None and stop_value is not None and stop_value <= entry_value:
        reasons.append("SHORT stop must be above entry")
    if product == "CASH" and side == "SHORT" and not cfg.get("allow_intraday_short"):
        reasons.append("cash-equity short exposure is disabled; enable only for an intraday-only, broker-supported workflow")

    if ctx.get("data_fresh") is not True:
        reasons.append("market data freshness is not confirmed; refresh and verify the exchange timestamp")
    if ctx.get("source_verified") is not True:
        reasons.append("market data source is not marked verified; independently confirm the quote")
    if ctx.get("market_session") == "CLOSED":
        warnings.append("Indian market session is marked closed; this is an offline research check only")

    risk_amount = None
    exposure = None
    risk_pct = None
    if qty is not None and entry_value is not None and stop_value is not None:
        risk_amount = abs(entry_value - stop_value) * qty
        exposure = entry_value * qty
        if cap and cap > 0:
            risk_pct = risk_amount / cap * 100

    if cap is not None and risk_amount is not None and risk_pct is not None:
        max_trade = cap * float(cfg["max_trade_risk_pct"]) / 100
        max_daily = cap * float(cfg["max_daily_loss_pct"]) / 100
        if risk_amount > max_trade + 1e-9:
            reasons.append(f"estimated stop risk ₹{risk_amount:.2f} exceeds per-trade limit ₹{max_trade:.2f}")
        if daily_loss_value is not None and open_risk_value is not None and daily_loss_value + open_risk_value + risk_amount > max_daily + 1e-9:
            reasons.append("realized daily loss + open stop risk + proposed stop risk would exceed the daily loss budget")
        if exposure is not None and exposure_value is not None:
            max_exposure = cap * float(cfg["max_gross_exposure_pct"]) / 100
            if exposure_value + exposure > max_exposure + 1e-9:
                reasons.append("existing gross exposure plus this proposal would exceed the account exposure cap")

    if not reasons and risk_amount is not None and risk_pct is not None:
        verdict = "PASS"
    else:
        verdict = "BLOCK"

    return {
        "verdict": verdict,
        "symbol": symbol,
        "product_type": product,
        "side": side,
        "quantity": qty,
        "currency": "INR",
        "estimated_stop_risk_inr": round(risk_amount, 2) if risk_amount is not None else None,
        "risk_pct_of_capital": round(risk_pct, 3) if risk_pct is not None else None,
        "gross_exposure_inr": round(exposure, 2) if exposure is not None else None,
        "reasons": reasons,
        "warnings": warnings,
        "policy": {
            "max_trade_risk_pct": cfg["max_trade_risk_pct"],
            "max_daily_loss_pct": cfg["max_daily_loss_pct"],
            "max_gross_exposure_pct": cfg["max_gross_exposure_pct"],
            "allow_intraday_short": bool(cfg["allow_intraday_short"]),
        },
        "methodology": "Deterministic INR stop-distance and exposure checks. Derivative lot size must be supplied from a current exchange contract specification.",
        "mode": "RESEARCH_ONLY_NO_ORDER_EXECUTION",
        "disclaimer": "PASS means only that supplied inputs satisfy these configured checks. It is not a recommendation, guarantee, broker validation or order approval.",
    }
