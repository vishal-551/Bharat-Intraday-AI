# Bharat Intraday AI

A manually built Indian-market **information and research assistant**. It does not connect to a broker, place orders, or manage a portfolio.

## Features
- Market snapshot for NIFTY 50, BANKNIFTY and selected NSE stocks using unofficial free Yahoo Finance candles.
- Technical observations: EMA 9/20, session-reset VWAP, RSI 14, ATR 14, 20-bar range position, basic candle-pattern heuristics and relative volume across 5m/15m/1h. No BUY/SELL output.
- Public Google News RSS discovery with source links, publisher-feed labels, timestamps and keyword-tone caveat.
- Optional OpenAI Responses API question-answering layer that receives market snapshot, recent RSS discovery and the curated knowledge notes as context.
- Trading book catalogue with original study notes and publisher links; psychology bias guide; SEBI/NISM/NSE learning links.
- Hindi/English text interface and browser speech dictation.
- Clear source timestamps and provider limitations.

## Start locally
Backend (Python 3.11+ recommended):
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```
Frontend:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173.

## Optional AI setup
1. Create your own OpenAI API key in your OpenAI Platform account.
2. Put it only in `backend/.env` as `OPENAI_API_KEY=...`; optionally set `OPENAI_MODEL=gpt-6-luna`.
3. Restart FastAPI. OpenAI requests are sent from the backend using the Responses API.
4. API usage is billed separately according to your OpenAI API account and model pricing. ChatGPT subscription does not include API credits by default.
5. Never put the key in React/Vite files, GitHub, browser storage, screenshots or this chat. Do not commit `.env`.

Without a key, market, research and library screens continue to work; the AI Assistant explicitly reports that the provider is not configured and does not pretend to generate an AI answer.

## Data and research limitations
- Yahoo Finance through yfinance is unofficial third-party data. Availability, timing, completeness and symbol coverage are not guaranteed. Not exchange-grade, not guaranteed real-time, and not suitable as an executable quote.
- Google News RSS is discovery only. It is not a full web crawl or publisher fact-check. Open original links and verify the full article.
- Keyword headline tone is a basic heuristic, not a validated sentiment model.
- Technical indicators are descriptive calculations on the returned 5-minute candles. They do not predict price or guarantee outcomes.
- Knowledge Library stores metadata and original short notes, not full copyrighted book chapters.

## Safety and scope
**Information only.** No broker credentials, broker order APIs, auto-trading, trade execution, paper order interface, position sizing or personalised BUY/SELL instructions are included. User independently verifies information and makes all decisions. Educational material is not personalised financial advice.

## Validation
GitHub Actions runs Python bytecode compilation and a Vite production build on pushes and pull requests to `main`.

## Deployment
Deploy backend and frontend separately. Configure `VITE_API_URL` in the frontend build environment to the deployed backend base URL (without trailing slash). Set `CORS_ORIGINS` in the backend environment to the exact deployed frontend origin(s), comma-separated, before production deployment. Add `backend/.env` values through the hosting provider's secret/environment-variable settings, never in source control. Use HTTPS and restrict CORS to your real frontend domain.


## Deploy the backend and connect the public preview

GitHub Pages hosts only the static React frontend. Market candles, research feeds and the AI endpoint require the FastAPI backend.

1. In Render, choose **New → Blueprint**, connect this repository, and deploy the included `render.yaml`.
2. In the Render Blueprint setup, enter values for the prompted `MONGODB_URI`, `OPENAI_API_KEY`, `ADMIN_USERNAME` and `ADMIN_PASSWORD` secrets. OpenAI is optional; MongoDB is needed for durable hosted memory; admin credentials are required for the Admin Dashboard. Never put secret values in GitHub or this chat.
3. After Render reports the service as Live, open its URL and verify `/api/health` returns JSON with `"status":"ok"`.
4. In GitHub, open **Settings → Secrets and variables → Actions → Variables** and create a repository variable named `VITE_API_URL` with the Render service base URL only (for example, `https://bharat-intraday-ai-api.onrender.com`; no trailing slash and no `/api` suffix).
5. Open **Actions → Deploy Bharat Intraday AI preview → Run workflow** (or push a frontend change) to rebuild Pages with the backend URL.
6. Hard-refresh the Pages site. Open Technical Analysis and select a symbol/timeframe.

The Render free instance may sleep when idle and take time to wake. Yahoo Finance is an unofficial free source and can return delayed, incomplete or unavailable data. An OpenAI API key is optional and must be added only as a Render secret named `OPENAI_API_KEY`; API usage is billed separately.

If `VITE_API_URL` is not configured, the frontend intentionally displays a backend setup message rather than pretending that live market data is connected.

## Long-term learning and daily news archive

- The learning API can store research journal entries, later outcome reviews, and source-linked RSS news records.
- Configure a **MongoDB Atlas** database and set the same `MONGODB_URI` secret on both the web service and the daily cron service. Set `MONGODB_DATABASE=bharat_intraday_ai`.
- The Render Blueprint includes a daily Cron job scheduled for **09:00 India Standard Time** (03:30 UTC). It ingests up to 50 public RSS items, deduplicates records, and stores a daily run summary.
- API endpoints: `GET /api/learning/status`, `GET /api/learning/memory`, `POST /api/learning/journal`, and `POST /api/learning/ingest`.
- Without MongoDB, local SQLite is used as a development fallback. Do not rely on SQLite for hosted long-term retention because free/ephemeral hosting filesystems can reset.
- This is evidence archiving and retrieval, not autonomous retraining of the AI model. News is collected from public RSS discovery feeds; it is not a complete market-news crawl or verified fact database. Journal-based pattern analysis and model-assisted learning reviews are future capabilities.

### Expanded research and behavioural learning

The daily RSS collector now covers six discovery streams: Indian indices/markets, RBI and macroeconomy, FII/DII flow coverage, listed-company earnings and corporate announcements, SEBI/regulation, and global macro markets. These are search feeds, not direct exchange disclosures; open and verify the original publisher or exchange filing before relying on a claim.

`GET /api/learning/insights` summarises journal-entry counts, reviewed outcomes, symbols and self-reported emotion tags. These are descriptive journal statistics only. They are not psychological diagnoses, causal conclusions, or evidence that a strategy has an edge. The assistant receives a compact summary of these insights alongside recent saved records.
