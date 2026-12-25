def position_size(capital: float, risk_percent: float, entry: float, stop: float):
    if min(capital, risk_percent, entry, stop) <= 0 or entry == stop:
        raise ValueError("capital, risk_percent, entry and stop must be positive; entry and stop must differ")
    risk_budget = capital * risk_percent / 100
    per_unit_risk = abs(entry - stop)
    qty = int(risk_budget // per_unit_risk)
    return {"risk_budget":round(risk_budget,2),"risk_per_unit":round(per_unit_risk,2),
            "suggested_quantity":qty,"max_position_value":round(qty*entry,2),
            "note":"Illustrative sizing only; exclude fees, slippage, lot sizes, liquidity and gaps."}


def aggregate_portfolio_risk(positions):
    """Aggregate hypothetical open-position stop risk and gross exposure."""
    if not positions:
        raise ValueError("at least one position is required")
    rows = []
    total_risk = 0.0
    gross_exposure = 0.0
    for item in positions:
        symbol = str(item.get("symbol", "")).strip().upper()
        quantity = int(item.get("quantity", 0))
        entry = float(item.get("entry", 0))
        stop = float(item.get("stop", 0))
        direction = item.get("direction", "long")
        if not symbol or quantity <= 0 or entry <= 0 or stop <= 0:
            raise ValueError("each position needs symbol, positive quantity, entry and stop")
        if direction == "long" and stop >= entry:
            raise ValueError("long position stop must be below entry")
        if direction == "short" and stop <= entry:
            raise ValueError("short position stop must be above entry")
        if direction not in ("long", "short"):
            raise ValueError("direction must be long or short")
        unit_risk = abs(entry - stop)
        position_risk = unit_risk * quantity
        exposure = entry * quantity
        rows.append({"symbol": symbol, "direction": direction, "quantity": quantity,
                     "risk_per_unit": round(unit_risk, 4),
                     "estimated_stop_risk": round(position_risk, 2),
                     "gross_exposure": round(exposure, 2)})
        total_risk += position_risk
        gross_exposure += exposure
    return {"positions": rows, "position_count": len(rows),
            "total_estimated_stop_risk": round(total_risk, 2),
            "total_gross_exposure": round(gross_exposure, 2),
            "note": "Hypothetical stop-distance aggregation; excludes costs, slippage, gaps, correlation and execution uncertainty."}
