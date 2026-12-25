"""Render Cron entry point: refresh and persist the official NSE permitted-lot CSV."""
from app.nse_lot_sizes import refresh_nse_lot_sizes

if __name__ == "__main__":
    result = refresh_nse_lot_sizes(force_refresh=True)
    print(result)
    if result.get("status") != "refreshed":
        raise SystemExit(1)
