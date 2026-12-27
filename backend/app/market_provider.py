"""Provider selection and compliance-aware fallback routing.

TrueData's API credentials/docs are issued after application and review. Its published
terms prohibit use of its market data for gaming/virtual trading/simulation. Therefore
this application deliberately does not route TrueData data into the backtest engine.
Until a compliant TrueData integration is approved and documented, Yahoo remains the
only active adapter and is clearly labelled as unofficial.
"""
from __future__ import annotations

import os
from .free_feed import FreeMarketFeed


class MarketProviderManager:
    def __init__(self):
        self.primary_name = os.getenv("MARKET_DATA_PROVIDER", "truedata").strip().lower()
        self.yahoo = FreeMarketFeed()

    def status(self):
        fallback = self.yahoo.status()
        primary_configured = bool(
            os.getenv("TRUEDATA_USERNAME", "").strip()
            and os.getenv("TRUEDATA_PASSWORD", "").strip()
        )
        primary = {
            "name": "TrueData",
            "selected": self.primary_name == "truedata",
            "configured": primary_configured,
            "integration_state": "awaiting_vendor_api_documentation_and_compliance_review",
            "note": (
                "Credentials alone are not enough: TrueData issues API documentation and "
                "trial credentials after application/review. Its published terms prohibit "
                "using its market data for gaming, virtual trading or simulation."
            ),
        }
        return {
            **fallback,
            "provider": "Yahoo Finance (unofficial fallback)",
            "active_provider": "yahoo_free",
            "primary_provider": self.primary_name,
            "primary_provider_status": primary,
            "fallback_active": True,
            "state": "fallback_data_available" if fallback["connected"] else "fallback_ready_no_data",
            "data_quality": "Yahoo Finance is unofficial and may be delayed, rate-limited or unavailable; not exchange-grade.",
            "routing_policy": "TrueData is not activated until vendor-issued API documentation and compliance review are complete. TrueData data is not routed to backtesting/simulation.",
        }

    def history(self, symbol: str, interval: str = "5m", period: str | None = None):
        # Keep the existing public interface stable for all API routes.
        return self.yahoo.history(symbol, interval, period=period) if period is not None else self.yahoo.history(symbol, interval)

    def data_agent_report(self):
        """Expose feed health through the provider facade used by API routes."""
        report = self.status()
        connected = bool(report.get("connected"))
        fresh = bool(report.get("fresh"))
        stale_count = int(report.get("stale_series_count") or 0)
        fallback_active = bool(report.get("cache_fallback_active"))
        report.update({
            "agent": "Bharat Trade Market Data Agent",
            "agent_state": "SOURCE_UNVERIFIED" if connected else "NO_DATA",
            "live_exchange_verified": False,
            "real_time_guaranteed": False,
            "checks": {
                "provider_connected": connected,
                "recent_candles_available": fresh,
                "stale_series_detected": stale_count > 0,
                "fallback_cache_in_use": fallback_active,
                "exchange_source_verified": False,
            },
            "operator_message": (
                "Unofficial provider data only. Do not assume real-time exchange accuracy."
                if connected else
                "No market data currently available. Trading research must wait."
            ),
        })
        return report

    def snapshot(self):
        return self.yahoo.snapshot()


feed = MarketProviderManager()
