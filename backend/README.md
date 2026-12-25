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
