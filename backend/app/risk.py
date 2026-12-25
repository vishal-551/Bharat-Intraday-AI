def position_size(capital: float, risk_percent: float, entry: float, stop: float):
    if min(capital, risk_percent, entry, stop) <= 0 or entry == stop:
        raise ValueError("capital, risk_percent, entry and stop must be positive; entry and stop must differ")
    risk_budget = capital * risk_percent / 100
    per_unit_risk = abs(entry - stop)
    qty = int(risk_budget // per_unit_risk)
    return {"risk_budget":round(risk_budget,2),"risk_per_unit":round(per_unit_risk,2),
            "suggested_quantity":qty,"max_position_value":round(qty*entry,2),
            "note":"Illustrative sizing only; exclude fees, slippage, lot sizes, liquidity and gaps."}
