import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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


@pytest.mark.asyncio
async def test_adapter_connect_fails_closed_even_with_environment_flag(monkeypatch):
    monkeypatch.setenv("LICENSED_MARKET_DATA_ENABLED", "true")
    adapter = LicensedMarketDataAdapter()
    with pytest.raises(RuntimeError, match="pending written approvals"):
        await adapter.connect(object())
