# Backend configuration

## Market data providers

The provider manager is configured with `MARKET_DATA_PROVIDER=truedata` as the intended primary provider and Yahoo Finance as the current fallback.

**Important:** TrueData API access is not the same as a standard Velocity subscription. TrueData states that API access requires a separate application, compliance review and approval; detailed API documentation and trial credentials are issued after onboarding. This repository therefore does not guess undocumented endpoints or claim a working TrueData connection.

TrueData's published terms also restrict redistribution and prohibit using its market data for gaming, virtual trading or simulation. The current application includes a historical backtest/simulation module, so TrueData data must not be fed into that module. Any future TrueData adapter must be scoped to permitted charting/analysis uses and reviewed against the actual licence and exchange permissions.

Until the vendor supplies the API documentation and confirms permitted use:
- Yahoo Finance remains the only active provider.
- Responses identify it as an unofficial fallback.
- TrueData configuration status is visible without exposing credentials.
- Do not set credentials in frontend code or commit them to GitHub.

Backend-only environment variables:
- `MARKET_DATA_PROVIDER` (default intended primary: `truedata`)
- `TRUEDATA_USERNAME` (not yet consumed by a live adapter)
- `TRUEDATA_PASSWORD` (not yet consumed by a live adapter)

Keep credentials in Render environment secrets only. Never send credentials in chat.


## Admin dashboard

The frontend's Admin Dashboard uses HTTP Basic authentication against backend-only Render secrets:
- `ADMIN_USERNAME`
- `ADMIN_PASSWORD`

Protected endpoints:
- `GET /api/admin/status` — provider, AI-key presence and memory status (never secret values).
- `POST /api/admin/market-data/refresh` — request a fresh market snapshot.
- `POST /api/admin/learning/ingest` — manually archive the latest RSS research items.
- `GET /api/admin/activity?limit=30` — recent administrative operation audit records (limit is clamped to 1–100).

Successful and failed market refresh and learning-ingestion operations are recorded as `admin_audit` entries in the configured memory store. Audit details exclude credentials and API-key values. If MongoDB is unavailable, the existing SQLite fallback is used and may not persist on an ephemeral host.

Use the dashboard only over HTTPS. Set the admin username and a unique strong password as Render secrets; do not commit them or enter them in frontend source. This is an operations console for an information-only research product, not a trading terminal.


Additional protected operations endpoint:
- `GET /api/admin/agent-health` — reports backend, market data, AI configuration and persistent-memory health. It deliberately distinguishes key presence from verified API connectivity and flags stale market data and non-persistent SQLite fallback.
