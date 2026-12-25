import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.india_risk import evaluate_india_trade_proposal


def base_inputs():
    return (
        {"symbol": "RELIANCE", "product_type": "CASH", "side": "LONG",
         "quantity": 100, "entry": 250, "stop": 245},
        {"capital": 100000, "realized_daily_loss": 0,
         "open_stop_risk": 0, "gross_exposure": 0},
        {},
        {"data_fresh": True, "source_verified": True, "market_session": "OPEN"},
    )


def test_india_cash_proposal_passes_when_all_supplied_limits_are_met():
    proposal, account, policy, context = base_inputs()
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "PASS"
    assert result["currency"] == "INR"
    assert result["estimated_stop_risk_inr"] == 500
    assert result["risk_pct_of_capital"] == 0.5
    assert result["mode"] == "RESEARCH_ONLY_NO_ORDER_EXECUTION"


def test_stale_or_unverified_market_data_blocks_proposal():
    proposal, account, policy, context = base_inputs()
    context["data_fresh"] = False
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    assert any("freshness" in reason for reason in result["reasons"])


def test_trade_risk_above_configured_cap_is_blocked():
    proposal, account, policy, context = base_inputs()
    proposal["quantity"] = 300
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    assert any("per-trade limit" in reason for reason in result["reasons"])


def test_daily_loss_and_open_risk_are_aggregated_before_approval():
    proposal, account, policy, context = base_inputs()
    account["realized_daily_loss"] = 1500
    account["open_stop_risk"] = 600
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    assert any("daily loss" in reason for reason in result["reasons"])


def test_derivative_quantity_requires_current_exchange_lot_multiple():
    proposal, account, policy, context = base_inputs()
    proposal.update({"symbol": "NIFTY", "product_type": "FUTURES",
                     "quantity": 51, "lot_size": 50})
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    assert any("multiple" in reason for reason in result["reasons"])


def test_derivative_without_lot_size_is_blocked_not_guessed():
    proposal, account, policy, context = base_inputs()
    proposal.update({"symbol": "BANKNIFTY", "product_type": "OPTIONS",
                     "quantity": 30})
    proposal.pop("lot_size", None)
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    assert any("current exchange lot_size" in reason for reason in result["reasons"])


def test_cash_short_is_blocked_unless_intraday_short_policy_is_enabled():
    proposal, account, policy, context = base_inputs()
    proposal.update({"side": "SHORT", "stop": 255})
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    policy["allow_intraday_short"] = True
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "PASS"


def test_exposure_cap_and_invalid_stop_direction_are_blocked():
    proposal, account, policy, context = base_inputs()
    account["gross_exposure"] = 95000
    result = evaluate_india_trade_proposal(proposal, account, policy, context)
    assert result["verdict"] == "BLOCK"
    assert any("exposure cap" in reason for reason in result["reasons"])
    proposal["stop"] = 255
    result = evaluate_india_trade_proposal(proposal, account, {}, context)
    assert result["verdict"] == "BLOCK"
    assert any("LONG stop" in reason for reason in result["reasons"])
