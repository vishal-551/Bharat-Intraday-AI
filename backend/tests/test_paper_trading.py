import pytest
from app import paper_trading


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "paper.sqlite3"))
    monkeypatch.setattr(paper_trading, "_mongo", lambda: None)


def test_paper_portfolios_are_isolated_by_user(local_store):
    paper_trading.place_order("alice", "RELIANCE", "BUY", 2, 100)
    alice = paper_trading.get_state("alice")
    bob = paper_trading.get_state("bob")
    assert alice["cash"] == 99800
    assert len(alice["orders"]) == 1
    assert bob["cash"] == paper_trading.INITIAL_CASH
    assert bob["orders"] == []


def test_order_validation_and_ledger_are_durable(local_store):
    paper_trading.place_order("alice", "RELIANCE", "BUY", 3, 100, 95, 110)
    with pytest.raises(ValueError, match="Insufficient virtual cash"):
        paper_trading.place_order("alice", "RELIANCE", "BUY", 2000, 100)
    with pytest.raises(ValueError, match="Sell quantity exceeds"):
        paper_trading.place_order("alice", "RELIANCE", "SELL", 4, 105)
    paper_trading.place_order("alice", "RELIANCE", "SELL", 1, 105)
    state = paper_trading.get_state("alice")
    assert state["cash"] == 99805
    assert len(state["orders"]) == 2
    assert len(state["ledger"]) == 2
    assert state["ledger"][-1]["cash_delta"] == 105


def test_legacy_local_storage_import_is_one_time(local_store):
    result = paper_trading.import_legacy("alice", 99000, [
        {"symbol": "RELIANCE", "side": "BUY", "quantity": 10, "price": 100}
    ])
    assert result["imported"] is True
    assert result["state"]["cash"] == 99000
    second = paper_trading.import_legacy("alice", 50000, [])
    assert second["imported"] is False
    assert second["reason"] == "portfolio_already_in_use"
    assert paper_trading.get_state("alice")["cash"] == 99000


def test_atlas_outage_refuses_ephemeral_paper_store(local_store, monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://redacted.invalid/example")
    with pytest.raises(RuntimeError, match="refusing the temporary SQLite"):
        paper_trading.get_state("alice")



def test_concurrent_orders_preserve_cash_version_and_ledger(local_store):
    from concurrent.futures import ThreadPoolExecutor

    def buy(_):
        return paper_trading.place_order("concurrent", "RELIANCE", "BUY", 1, 10)

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(buy, range(24)))

    state = paper_trading.get_state("concurrent")
    assert len(results) == 24
    assert state["version"] == 24
    assert len(state["orders"]) == 24
    assert len(state["ledger"]) == 24
    assert state["cash"] == paper_trading.INITIAL_CASH - 240
    assert sum(item["cash_delta"] for item in state["ledger"]) == -240
    assert state["ledger"][-1]["balance_after"] == state["cash"]


def test_ledger_balances_reconcile_with_every_order(local_store):
    paper_trading.place_order("ledger-user", "NIFTYBEES", "BUY", 4, 250)
    paper_trading.place_order("ledger-user", "NIFTYBEES", "BUY", 2, 260)
    paper_trading.place_order("ledger-user", "NIFTYBEES", "SELL", 3, 270)

    state = paper_trading.get_state("ledger-user")
    running_cash = paper_trading.INITIAL_CASH
    assert len(state["orders"]) == len(state["ledger"])
    for order, entry in zip(state["orders"], state["ledger"]):
        assert entry["type"] == "ORDER_FILL"
        assert entry["order_id"] == order["id"]
        assert entry["symbol"] == order["symbol"]
        assert entry["side"] == order["side"]
        expected_delta = order["quantity"] * order["price"] * (
            -1 if order["side"] == "BUY" else 1
        )
        assert entry["cash_delta"] == expected_delta
        running_cash += expected_delta
        assert entry["balance_after"] == running_cash
    assert state["cash"] == running_cash


def test_invalid_legacy_import_does_not_partially_mutate_portfolio(local_store):
    with pytest.raises(ValueError, match="Legacy order contains invalid fields"):
        paper_trading.import_legacy("legacy-invalid", 97500, [
            {"symbol": "RELIANCE", "side": "BUY", "quantity": 2, "price": 100},
            {"symbol": "", "side": "HOLD", "quantity": 0, "price": -1},
        ])

    state = paper_trading.get_state("legacy-invalid")
    assert state["cash"] == paper_trading.INITIAL_CASH
    assert state["orders"] == []
    assert state["ledger"] == []
    assert state["version"] == 0


def test_empty_legacy_import_is_still_one_time(local_store):
    first = paper_trading.import_legacy("legacy-empty", 88000, [])
    second = paper_trading.import_legacy("legacy-empty", 50000, [])

    assert first["imported"] is True
    assert second["imported"] is False
    assert paper_trading.get_state("legacy-empty")["cash"] == 88000


def test_paper_portfolio_endpoints_require_auth_and_scope_to_verified_user(local_store):
    from fastapi.testclient import TestClient
    from app.main import app, current_user

    client = TestClient(app)
    try:
        unauthorized = client.get("/api/paper/portfolio")
        assert unauthorized.status_code == 401

        app.dependency_overrides[current_user] = lambda: {"id": "api-user"}
        portfolio = client.get("/api/paper/portfolio")
        assert portfolio.status_code == 200
        assert portfolio.json()["cash"] == paper_trading.INITIAL_CASH

        placed = client.post("/api/paper/orders", json={
            "symbol": "RELIANCE", "side": "BUY", "quantity": 2, "price": 100
        })
        assert placed.status_code == 200
        assert placed.json()["cash"] == 99800

        refreshed = client.get("/api/paper/portfolio")
        assert refreshed.status_code == 200
        assert refreshed.json()["orders"][0]["symbol"] == "RELIANCE"
        assert refreshed.json()["ledger"][0]["order_id"] == refreshed.json()["orders"][0]["id"]
    finally:
        app.dependency_overrides.pop(current_user, None)
        client.close()
