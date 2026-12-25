# Bharat Intraday AI

Paper-first Indian intraday research and decision-support system. Built manually without Lovable.

## Current capabilities
- React + Vite frontend; FastAPI backend.
- Hindi browser voice-command prototype.
- DhanHQ v2 read-only WebSocket adapter for live quotes (quote packets), reconnect backoff, tick cache and in-memory 1-minute candle aggregation.
- Synthetic demo fallback is explicitly labelled `DEMO_NOT_LIVE`.
- Paper trade journal and risk sizing.
- Live broker order execution is disabled.

## Run
Backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload`
Frontend: `cd frontend && npm install && npm run dev`
Open `http://localhost:5173`.

## DhanHQ setup
1. Copy `backend/.env.example` to `backend/.env`.
2. Generate API credentials in DhanHQ and add your Dhan Client ID and current access token to `DHAN_CLIENT_ID` and `DHAN_ACCESS_TOKEN`. Official authentication guide: https://docs.dhanhq.co/api/v2/authentication. Never send the token in chat or commit it to GitHub.
3. Confirm Data API access/subscription in your Dhan account. Dhan support currently describes a ₹499/month + applicable taxes Data API subscription: https://dhan.co/support/platforms/dhanhq-api/how-does-the-dhanhq-data-api-subscription-work/.
4. Populate `DHAN_INSTRUMENTS_JSON` with verified symbol, exchange segment and security ID values from Dhan's current scrip master. Equities use `NSE_EQ`; indices use `IDX_I`. Do not guess index IDs.
5. Start backend and click Admin Settings → Connect Dhan feed, or set `DHAN_AUTO_CONNECT=true`.
6. Confirm `GET /api/dhan/status` reports `fresh=true` and `GET /api/dhan/ticks` returns `LIVE_DHAN`.

The adapter subscribes in quote mode (request code 17), reconnects with exponential backoff, and builds 1-minute bars from incoming ticks. If disconnected or stale, the app falls back to clearly labelled synthetic demo data. No order placement API is implemented; paper mode remains enforced. Keep real credentials only in an untracked local `.env` file.

## Roadmap
1. Verified instrument-master loader and historical candle warm-up.
2. Persistent trade/settings/audit database.
3. Source-aware SEBI/NSE/BSE/RBI/company/news research with citations and timestamps.
4. Backtests, walk-forward validation and paper-forward performance reports.
5. Improved Hindi/English voice assistant and admin controls.
6. Secure broker execution only after compliance, validation and explicit per-order approval.

Google Search is a discovery tool, not a complete training dataset. No AI can guarantee perfect predictions or profits.
