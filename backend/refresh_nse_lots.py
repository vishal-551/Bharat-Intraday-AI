"""Render Cron entry point: refresh the official NSE permitted-lot report."""
from app.nse_lot_sizes import nse_lot_report_status, refresh_nse_lot_report


if __name__ == "__main__":
    try:
        result = refresh_nse_lot_report()
        print({
            "status": result["status"],
            "retrieved_at": result["retrieved_at"],
            "symbol_count": result["symbol_count"],
            "contract_lot_count": result["contract_lot_count"],
            "sha256": result["sha256"],
        })
    except Exception as exc:
        # The module persists a failure record and retains the last good snapshot.
        print({
            "status": "failed",
            "error_type": type(exc).__name__,
            "lot_report_status": nse_lot_report_status(),
        })
        raise
