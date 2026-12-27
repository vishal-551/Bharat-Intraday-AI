"""Disabled-by-default interface for a licensed Indian market-data WebSocket.

No vendor protocol is implemented here. Activate only after written permission
covers multi-user public display, server-side storage, derived analytics and
paper/backtest simulation, and after the vendor supplies its current protocol.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol


REQUIRED_APPROVALS = (
    "public_display",
    "multi_user_redistribution",
    "server_storage",
    "derived_analytics",
    "paper_simulation",
)


@dataclass(frozen=True)
class VendorApproval:
    vendor: str
    approved_scopes: frozenset[str]
    agreement_reference: str


class LicensedWebSocketClient(Protocol):
    async def connect(self) -> None: ...
    async def subscribe(self, instruments: list[str]) -> None: ...
    async def receive(self) -> dict[str, Any]: ...
    async def close(self) -> None: ...


class LicensedMarketDataAdapter:
    """Fail-closed adapter shell; deliberately cannot connect without approvals."""

    def __init__(self, approval: VendorApproval | None = None):
        self.approval = approval
        self.enabled = os.getenv("LICENSED_MARKET_DATA_ENABLED", "false").lower() == "true"

    def activation_status(self) -> dict[str, Any]:
        missing = list(REQUIRED_APPROVALS)
        if self.approval:
            missing = [scope for scope in REQUIRED_APPROVALS if scope not in self.approval.approved_scopes]
        ready = bool(
            self.enabled
            and self.approval
            and self.approval.vendor.strip()
            and self.approval.agreement_reference.strip()
            and not missing
        )
        return {
            "provider": self.approval.vendor if self.approval else None,
            "enabled_by_environment": self.enabled,
            "activated": False,
            "ready_for_vendor_protocol_implementation": ready,
            "required_approvals": list(REQUIRED_APPROVALS),
            "missing_approvals": missing,
            "reason": "Vendor protocol and credentials are intentionally not configured; no market feed is connected.",
            "product_mode": "INFORMATION_ONLY",
        }

    async def connect(self, client: LicensedWebSocketClient) -> None:
        # No connect even when environment is set: protocol implementation and
        # security review must be completed against vendor-issued documentation.
        raise RuntimeError("Licensed feed is disabled pending written approvals and vendor protocol review.")


# Vendor-neutral normalized tick contract used by conformance tests. This is
# our internal canonical schema, NOT a claim about TrueData/NSE wire payloads.
REQUIRED_TICK_FIELDS = frozenset({
    "provider", "instrument_id", "exchange", "event_time", "received_time",
    "sequence", "last_price", "last_quantity", "cumulative_volume",
})


def validate_normalized_tick(tick: dict[str, Any]) -> list[str]:
    """Return schema/quality errors for an already-normalized internal tick."""
    errors: list[str] = []
    missing = sorted(REQUIRED_TICK_FIELDS.difference(tick))
    if missing:
        errors.append("missing_fields:" + ",".join(missing))
        return errors
    for field in ("provider", "instrument_id", "exchange", "event_time", "received_time"):
        if not isinstance(tick[field], str) or not tick[field].strip():
            errors.append("invalid_text:" + field)
    if isinstance(tick["sequence"], bool) or not isinstance(tick["sequence"], int) or tick["sequence"] < 0:
        errors.append("invalid_sequence")
    for field in ("last_price", "last_quantity", "cumulative_volume"):
        value = tick[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            errors.append("invalid_nonnegative_number:" + field)
    return errors
