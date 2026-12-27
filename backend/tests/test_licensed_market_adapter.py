import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio
import pytest
from app.licensed_market_adapter import LicensedMarketDataAdapter, VendorApproval, REQUIRED_APPROVALS


def test_licensed_feed_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("LICENSED_MARKET_DATA_ENABLED", raising=False)
    adapter = LicensedMarketDataAdapter()
    status = adapter.activation_status()
    assert status["activated"] is False
    assert status["ready_for_vendor_protocol_implementation"] is False
    assert set(status["missing_approvals"]) == set(REQUIRED_APPROVALS)
    assert status["product_mode"] == "INFORMATION_ONLY"


def test_environment_flag_alone_never_activates_feed(monkeypatch):
    monkeypatch.setenv("LICENSED_MARKET_DATA_ENABLED", "true")
    adapter = LicensedMarketDataAdapter()
    assert adapter.activation_status()["activated"] is False


def test_missing_vendor_scope_keeps_adapter_not_ready(monkeypatch):
    monkeypatch.setenv("LICENSED_MARKET_DATA_ENABLED", "true")
    approval = VendorApproval(
        vendor="Test Vendor",
        approved_scopes=frozenset({"public_display"}),
        agreement_reference="TEST-AGREEMENT-001",
    )
    status = LicensedMarketDataAdapter(approval).activation_status()
    assert status["ready_for_vendor_protocol_implementation"] is False
    assert "paper_simulation" in status["missing_approvals"]


def test_adapter_connect_fails_closed_even_with_environment_flag(monkeypatch):
    monkeypatch.setenv("LICENSED_MARKET_DATA_ENABLED", "true")
    adapter = LicensedMarketDataAdapter()
    with pytest.raises(RuntimeError, match="pending written approvals"):
        asyncio.run(adapter.connect(object()))


def test_normalized_tick_contract_accepts_valid_internal_tick():
    from app.licensed_market_adapter import validate_normalized_tick

    tick = {
        "provider": "approved-vendor", "instrument_id": "NSE:TEST",
        "exchange": "NSE", "event_time": "2026-12-28T09:15:00+05:30",
        "received_time": "2026-12-28T09:15:00.010+05:30",
        "sequence": 1, "last_price": 100.25,
        "last_quantity": 10, "cumulative_volume": 1000,
    }
    assert validate_normalized_tick(tick) == []


def test_normalized_tick_contract_rejects_missing_and_invalid_fields():
    from app.licensed_market_adapter import validate_normalized_tick

    assert validate_normalized_tick({}) == ["missing_fields:cumulative_volume,event_time,exchange,instrument_id,last_price,last_quantity,provider,received_time,sequence"]
    tick = {
        "provider": " ", "instrument_id": "NSE:TEST", "exchange": "NSE",
        "event_time": "now", "received_time": "now", "sequence": -1,
        "last_price": -1, "last_quantity": 1.2, "cumulative_volume": True,
    }
    errors = validate_normalized_tick(tick)
    assert "invalid_text:provider" in errors
    assert "invalid_sequence" in errors
    assert "invalid_nonnegative_number:last_price" in errors
    assert "invalid_nonnegative_number:cumulative_volume" in errors
