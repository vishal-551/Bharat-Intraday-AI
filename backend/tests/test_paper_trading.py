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
    assert state["cash"] == 99705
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
