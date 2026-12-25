# Bharat Intraday AI

Manual-built, paper-first Indian intraday research and decision-support system.

## Current capabilities
- React + Vite frontend; FastAPI backend.
- Free Yahoo Finance market-data adapter for NIFTY 50, BANKNIFTY and selected NSE equities.
- 5-minute historical candles, cached to reduce provider requests.
- Explicit data labels: `FREE_YAHOO_UNVERIFIED` or `DATA_UNAVAILABLE`; no synthetic prices are presented as live market data.
- Hindi browser voice-command prototype.
- Public RSS market-news research with source links, publication timestamps and transparent keyword-tone labels.
- Curated trading-book catalogue with original learning notes and publisher/source links.
- Trading psychology reference covering common behavioural biases and AI self-check questions.
- Official free SEBI/NISM/NSE educational-resource links.
- Paper trade journal and risk sizing.
- Live broker order execution is disabled.

## Knowledge library and copyright
The Knowledge Library contains book metadata, links and original short learning notes; it does not reproduce copyrighted books or chapters. The psychology guide is an educational checklist, not a diagnosis or prediction engine. Public resources are linked to their original providers. Users can add their own notes or legally licensed material for private study, subject to applicable terms.\n\n## Research limitation
The research centre discovers headlines through public Google News RSS feeds. It is not a complete Google Search crawl, does not train the model, and does not verify publisher claims. Keyword sentiment is a simple heuristic, not a predictive model. Open original links and independently verify information.

## Important free-data limitation
The Yahoo Finance interface used by yfinance is an unofficial third-party source. It may be delayed, rate-limited, incomplete, unavailable, or change without notice. It is not an exchange-authorized feed and must not be treated as executable live prices. Verify every quote with your broker. Free data is suitable for learning, research and paper testing—not unattended live trading.

## Run
Backend:
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Frontend:
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Free data configuration
1. Copy `backend/.env.example` to `backend/.env` if you need local settings.
2. No Dhan credentials or paid Data API subscription are required.
3. The default watchlist maps NIFTY 50 to `^NSEI`, BANKNIFTY to `^NSEBANK`, and equities to Yahoo Finance NSE symbols.
4. Open Admin Settings and refresh the free data. Check the candle timestamps and provider status.

## Safety
Paper mode is enforced. The app does not place broker orders. Do not use signals without independent price verification, backtesting and paper-forward validation. No AI can guarantee market direction or profits.

## Roadmap
1. Historical candle warm-up and data-quality diagnostics.
2. Persistent trade/settings/audit database.
3. Source-aware SEBI/NSE/BSE/RBI/company/news research with citations and timestamps.
4. Backtests, walk-forward validation and paper-forward performance reports.
5. Improved Hindi/English voice assistant and admin controls.
6. Secure broker execution only after compliance, validation and explicit per-order approval.
