# Bharat Intraday AI

Paper-first Indian intraday research and decision-support system. Built manually without Lovable.

## Current status
- React + Vite frontend; FastAPI backend.
- Synthetic demo prices only (`DEMO_NOT_LIVE`); not a live market feed.
- Hindi browser voice-command prototype and spoken responses.
- Technical indicator prototype, risk sizing and paper-trade journal.
- Live broker execution is disabled.

## Run
Backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload`
Frontend: `cd frontend && npm install && npm run dev`
Open `http://localhost:5173`.

## Roadmap
1. Authorized live market-data WebSocket adapter.
2. Durable trade/settings/audit database.
3. Curated SEBI/NSE/BSE/RBI/company/news retrieval with citations and timestamps.
4. Deterministic strategy engine, walk-forward backtests and paper-forward validation.
5. Voice assistant in Hindi/English with confirmations.
6. Behavioural risk controls for FOMO, revenge trading and overtrading.
7. Secure admin, encrypted backend secrets, monitoring and kill switch.
8. Broker execution only after compliance and validation, with explicit per-order approval.

Google Search is a discovery tool, not a complete training dataset. No AI can guarantee perfect predictions or profits. Never commit API keys or broker secrets.