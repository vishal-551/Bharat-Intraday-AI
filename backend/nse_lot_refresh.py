"""Scheduled Render Cron entry point for the official NSE permitted-lot report."""
import json
import logging

from app.nse_lot_sizes import refresh_nse_lot_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

if __name__ == "__main__":
    try:
        result = refresh_nse_lot_report()
        logging.info("NSE lot report refresh succeeded: %s", json.dumps(result, sort_keys=True))
    except Exception as exc:
        # No URLs with credentials, tokens or response bodies are logged.
        logging.error("NSE lot report refresh failed: %s", type(exc).__name__)
        raise
