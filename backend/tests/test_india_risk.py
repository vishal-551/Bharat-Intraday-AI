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


from datetime import date, timedelta
from app.india_budget import calculate_india_budget, validate_nse_lot_metadata


def test_cash_budget_reserves_cash_buffer_and_applies_three_quantity_caps():
    result = calculate_india_budget(
        capital=100000, risk_percent=1, cash_buffer_percent=20,
        max_position_exposure_percent=25, entry=250, stop=245,
        product_type="CASH",
    )
    assert result["status"] == "CALCULATED"
    assert result["risk_budget_inr"] == 1000
    assert result["cash_reserve_inr"] == 20000
    assert result["deployable_capital_inr"] == 80000
    assert result["suggested_quantity"] == 100
    assert result["position_value_inr"] == 25000
    assert result["estimated_stop_risk_inr"] == 500
    assert "max_position_exposure" in result["binding_limits"]


def test_cash_buffer_can_be_the_binding_limit():
    result = calculate_india_budget(
        capital=100000, risk_percent=10, cash_buffer_percent=50,
        max_position_exposure_percent=100, entry=100, stop=99,
    )
    assert result["suggested_quantity"] == 500
    assert "deployable_capital_after_cash_buffer" in result["binding_limits"]


def test_max_position_exposure_accounts_for_existing_exposure():
    result = calculate_india_budget(
        capital=100000, risk_percent=10, cash_buffer_percent=0,
        max_position_exposure_percent=25, entry=100, stop=99,
        existing_gross_exposure=20000,
    )
    assert result["remaining_exposure_capacity_inr"] == 5000
    assert result["suggested_quantity"] == 50


def test_derivative_budget_requires_fresh_official_nse_lot_metadata_and_rounds_to_lots():
    today = date.today()
    result = calculate_india_budget(
        capital=10000000, risk_percent=1, cash_buffer_percent=20,
        max_position_exposure_percent=50, entry=25000, stop=24900,
        product_type="FUTURES", lot_size=50,
        lot_size_as_of=today.isoformat(),
        lot_size_source="NSE_PERMITTED_LOT_SIZE_REPORT", today=today,
    )
    assert result["status"] == "CALCULATED"
    assert result["suggested_quantity"] == 200
    assert result["suggested_lots"] == 4
    assert result["lot_metadata"]["valid"] is True


def test_stale_or_unverified_nse_lot_metadata_blocks_derivative_budget():
    today = date.today()
    result = calculate_india_budget(
        capital=1000000, risk_percent=1, cash_buffer_percent=20,
        max_position_exposure_percent=50, entry=25000, stop=24900,
        product_type="OPTIONS", lot_size=50,
        lot_size_as_of=(today - timedelta(days=8)).isoformat(),
        lot_size_source="UNVERIFIED_BLOG", today=today,
    )
    assert result["status"] == "BLOCK"
    assert result["suggested_quantity"] == 0
    assert result["lot_metadata"]["valid"] is False


def test_derivative_quantity_is_floored_to_whole_lots():
    today = date.today()
    result = calculate_india_budget(
        capital=200000, risk_percent=1, cash_buffer_percent=10,
        max_position_exposure_percent=50, entry=1000, stop=990,
        product_type="FUTURES", lot_size=75,
        lot_size_as_of=today.isoformat(),
        lot_size_source="NSE_PERMITTED_LOT_SIZE_REPORT", today=today,
    )
    assert result["suggested_quantity"] == 75
    assert result["suggested_lots"] == 1


def test_lot_metadata_rejects_future_dates():
    today = date.today()
    result = validate_nse_lot_metadata(
        lot_size=50, as_of=(today + timedelta(days=1)).isoformat(),
        source="NSE_PERMITTED_LOT_SIZE_REPORT", today=today,
    )
    assert result["valid"] is False
    assert any("future" in error for error in result["errors"])


def test_budget_rejects_invalid_buffer_and_risk_values():
    import pytest
    with pytest.raises(ValueError):
        calculate_india_budget(
            capital=100000, risk_percent=1, cash_buffer_percent=100,
            max_position_exposure_percent=25, entry=250, stop=245,
        )
