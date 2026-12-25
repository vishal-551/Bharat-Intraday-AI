import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_position_size_endpoint_calculates_whole_unit_quantity():
    response = client.get(
        "/api/risk/position-size",
        params={"capital": 100000, "risk_percent": 1, "entry": 250, "stop": 245},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["risk_budget"] == 1000
    assert result["risk_per_unit"] == 5
    assert result["suggested_quantity"] == 200
    assert result["max_position_value"] == 50000
    assert "not a trade recommendation" in result["warning"].lower()


def test_position_size_endpoint_rejects_equal_entry_and_stop():
    response = client.get(
        "/api/risk/position-size",
        params={"capital": 100000, "risk_percent": 1, "entry": 250, "stop": 250},
    )
    assert response.status_code == 422


def test_position_size_endpoint_rejects_invalid_risk_percent():
    response = client.get(
        "/api/risk/position-size",
        params={"capital": 100000, "risk_percent": 0, "entry": 250, "stop": 245},
    )
    assert response.status_code == 422


def test_reward_risk_endpoint_calculates_ratio_and_break_even_rate():
    response = client.get(
        "/api/risk/reward",
        params={"entry": 100, "stop": 95, "target": 110, "direction": "long"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["risk_per_unit"] == 5
    assert result["potential_reward_per_unit"] == 10
    assert result["reward_risk_ratio"] == 2
    assert result["break_even_win_rate_pct_before_costs"] == 33.33


def test_reward_risk_endpoint_supports_short_scenario():
    response = client.get(
        "/api/risk/reward",
        params={"entry": 100, "stop": 105, "target": 90, "direction": "short"},
    )
    assert response.status_code == 200
    assert response.json()["reward_risk_ratio"] == 2


def test_reward_risk_endpoint_rejects_inconsistent_long_levels():
    response = client.get(
        "/api/risk/reward",
        params={"entry": 100, "stop": 105, "target": 110, "direction": "long"},
    )
    assert response.status_code == 422


def test_portfolio_risk_aggregates_multiple_positions():
    response = client.post("/api/risk/portfolio", json={"positions": [
        {"symbol": "RELIANCE", "quantity": 10, "entry": 100, "stop": 95, "direction": "long"},
        {"symbol": "HDFCBANK", "quantity": 5, "entry": 200, "stop": 210, "direction": "short"},
    ]})
    assert response.status_code == 200
    result = response.json()
    assert result["position_count"] == 2
    assert result["total_estimated_stop_risk"] == 100
    assert result["total_gross_exposure"] == 2000


def test_portfolio_risk_rejects_invalid_stop_direction():
    response = client.post("/api/risk/portfolio", json={"positions": [
        {"symbol": "RELIANCE", "quantity": 10, "entry": 100, "stop": 105, "direction": "long"}
    ]})
    assert response.status_code == 422


def test_portfolio_risk_rejects_empty_positions():
    response = client.post("/api/risk/portfolio", json={"positions": []})
    assert response.status_code == 422


def test_india_pre_trade_check_endpoint_returns_explainable_pass_in_inr():
    response = client.post("/api/risk/india/pre-trade-check", json={
        "proposal": {"symbol": "RELIANCE", "product_type": "CASH", "side": "LONG",
                     "quantity": 100, "entry": 250, "stop": 245},
        "account": {"capital": 100000},
        "market_context": {"data_fresh": True, "source_verified": True, "market_session": "OPEN"},
    })
    assert response.status_code == 200
    result = response.json()
    assert result["verdict"] == "PASS"
    assert result["currency"] == "INR"
    assert result["estimated_stop_risk_inr"] == 500
    assert result["mode"] == "RESEARCH_ONLY_NO_ORDER_EXECUTION"


def test_india_pre_trade_check_endpoint_blocks_unverified_market_data():
    response = client.post("/api/risk/india/pre-trade-check", json={
        "proposal": {"symbol": "NIFTY", "product_type": "FUTURES", "side": "LONG",
                     "quantity": 50, "lot_size": 50, "entry": 25000, "stop": 24900},
        "account": {"capital": 1000000},
        "market_context": {"data_fresh": True, "source_verified": False},
    })
    assert response.status_code == 200
    assert response.json()["verdict"] == "BLOCK"


def test_india_budget_api_calculates_inr_budget_and_runs_risk_guardian():
    response = client.post("/api/risk/india/budget", json={
        "symbol": "RELIANCE", "product_type": "CASH", "side": "LONG",
        "capital": 100000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 25, "entry": 250, "stop": 245,
        "data_fresh": True, "source_verified": True, "market_session": "OPEN",
    })
    assert response.status_code == 200
    result = response.json()
    assert result["budget"]["currency"] == "INR"
    assert result["budget"]["cash_reserve_inr"] == 20000
    assert result["budget"]["suggested_quantity"] == 100
    assert result["risk_guardian"]["verdict"] == "PASS"
    assert result["overall_status"] == "PASS"


def test_india_budget_api_blocks_unverified_market_data_in_risk_guardian():
    response = client.post("/api/risk/india/budget", json={
        "symbol": "RELIANCE", "product_type": "CASH", "side": "LONG",
        "capital": 100000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 25, "entry": 250, "stop": 245,
        "data_fresh": True, "source_verified": False,
    })
    assert response.status_code == 200
    assert response.json()["risk_guardian"]["verdict"] == "BLOCK"
    assert response.json()["overall_status"] == "BLOCK"


def test_india_budget_api_blocks_derivative_if_nse_lot_metadata_is_missing():
    response = client.post("/api/risk/india/budget", json={
        "symbol": "NIFTY", "product_type": "FUTURES", "side": "LONG",
        "capital": 1000000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 50, "entry": 25000, "stop": 24900,
        "data_fresh": True, "source_verified": True,
    })
    assert response.status_code == 200
    assert response.json()["overall_status"] == "BLOCK"
    assert response.json()["budget"]["suggested_quantity"] == 0


def test_india_budget_api_uses_current_nse_lot_lookup_for_derivatives(monkeypatch):
    import app.main as main_module
    monkeypatch.setattr(main_module, "get_current_nse_lot_size", lambda symbol, expiry: {
        "symbol": symbol, "expiry": expiry, "lot_size": 50,
        "source": "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv",
        "source_name": "NSE Permitted Lot Sizes",
        "retrieved_at": "2026-12-25T08:00:00+00:00",
        "cache_max_age_seconds": 21600,
    })
    response = client.post("/api/risk/india/budget", json={
        "symbol": "NIFTY", "product_type": "FUTURES", "side": "LONG",
        "capital": 10000000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 50, "entry": 25000, "stop": 24900,
        "expiry": "DEC-26", "data_fresh": True, "source_verified": True,
        "market_session": "OPEN",
    })
    assert response.status_code == 200
    result = response.json()
    assert result["nse_lot_lookup"]["lot_size"] == 50
    assert result["budget"]["lot_size"] == 50
    assert result["budget"]["suggested_quantity"] % 50 == 0
    assert result["risk_guardian"]["verdict"] == "PASS"


def test_india_budget_api_blocks_derivatives_without_expiry_or_current_nse_lot(monkeypatch):
    import app.main as main_module
    def unavailable(symbol, expiry):
        raise RuntimeError("Current NSE permitted-lot report could not be verified")
    monkeypatch.setattr(main_module, "get_current_nse_lot_size", unavailable)
    response = client.post("/api/risk/india/budget", json={
        "symbol": "NIFTY", "product_type": "OPTIONS", "side": "LONG",
        "capital": 1000000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 50, "entry": 250, "stop": 245,
        "expiry": "DEC-26", "data_fresh": True, "source_verified": True,
    })
    assert response.status_code == 200
    result = response.json()
    assert result["overall_status"] == "BLOCK"
    assert result["budget"]["suggested_quantity"] == 0
    assert result["risk_guardian"]["verdict"] == "BLOCK"


def test_india_budget_api_blocks_when_automatically_retrieved_nse_report_is_stale(monkeypatch):
    import app.main as main_module
    def stale_lookup(symbol, expiry):
        raise RuntimeError("NSE permitted-lot report is stale; refresh is required")
    monkeypatch.setattr(main_module, "get_current_nse_lot_size", stale_lookup)
    response = client.post("/api/risk/india/budget", json={
        "symbol": "NIFTY", "product_type": "FUTURES", "side": "LONG",
        "capital": 10000000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 50, "entry": 25000, "stop": 24900,
        "expiry": "DEC-26", "data_fresh": True, "source_verified": True,
    })
    assert response.status_code == 200
    result = response.json()
    assert result["overall_status"] == "BLOCK"
    assert result["risk_guardian"]["verdict"] == "BLOCK"
    assert result["budget"]["suggested_quantity"] == 0
    assert "stale" in result["nse_lot_lookup"]["reason"]


def test_nse_lot_status_endpoint_exposes_only_safe_freshness_metadata(monkeypatch):
    import app.nse_lot_sizes as lots
    monkeypatch.setattr(lots, "nse_lot_report_status", lambda: {
        "status": "fresh", "stale_alert": False, "retrieved_at": "2026-12-25T08:00:00+00:00",
        "symbol_count": 200, "contract_lot_count": 450, "warning": None,
    })
    response = client.get("/api/risk/india/nse-lots/status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "fresh"
    assert data["stale_alert"] is False
    assert "api_key" not in data and "mongodb_uri" not in data


def test_admin_nse_lot_refresh_endpoint_requires_admin_authentication():
    response = client.post("/api/admin/nse-lots/refresh")
    assert response.status_code in (401, 403)


def test_budget_guardian_blocks_when_official_nse_snapshot_is_stale(monkeypatch):
    import app.main as main_module
    monkeypatch.setattr(main_module, "get_current_nse_lot_size", lambda symbol, expiry: (_ for _ in ()).throw(
        RuntimeError("NSE permitted-lot report is stale; derivative sizing is blocked")
    ))
    response = client.post("/api/risk/india/budget", json={
        "symbol": "NIFTY", "product_type": "FUTURES", "side": "LONG",
        "capital": 10000000, "risk_percent": 1, "cash_buffer_percent": 20,
        "max_position_exposure_percent": 50, "entry": 25000, "stop": 24900,
        "expiry": "DEC-26", "data_fresh": True, "source_verified": True,
        "market_session": "OPEN",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["overall_status"] == "BLOCK"
    assert data["risk_guardian"]["verdict"] == "BLOCK"
    assert data["budget"]["suggested_quantity"] == 0
    assert "stale" in data["nse_lot_lookup"]["reason"]
