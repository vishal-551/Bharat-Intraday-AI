# Licensed Indian market-data vendor onboarding checklist

**Product mode:** INFORMATION_ONLY. No broker execution. The adapter remains disabled until every approval below is received in writing.

## Vendor candidates
- TrueData: request current API/WebSocket documentation, permitted exchange segments, instrument master, rate limits, data latency, outage policy, and complete contractual usage matrix.
- NSE Data & Analytics / authorized NSE distributor: request direct feed or approved redistribution package and exact display/storage rights.
- Do not use personal broker API credentials (including Upstox) as a shared website feed unless the broker grants explicit multi-user redistribution rights.

## Mandatory written approvals
- [ ] Public display on Bharat Trade website to unauthenticated and authenticated visitors, as applicable.
- [ ] Multi-user display / redistribution and permitted user count.
- [ ] Backend ingestion and server-side storage, including retention and deletion windows.
- [ ] Derived analytics: OHLC aggregation, indicators, alerts, AI summaries and chart overlays.
- [ ] Paper-trading and historical backtest/simulation use, including derived data.
- [ ] Historical data entitlement, depth/quote entitlement, exchange segments and instrument coverage.
- [ ] Geographic/user restrictions, attribution, delayed-data labels and display requirements.
- [ ] Commercial terms, fees, audit rights, reporting, termination and post-termination data handling.
- [ ] Security terms: credential handling, IP allowlisting, TLS, rotation, incident notification and subprocessor rules.

## Technical onboarding after approval
- [ ] Obtain vendor-issued current protocol specification and test/sandbox credentials.
- [ ] Confirm symbol/instrument identifiers, exchange timestamps, timezone, sequence numbers, heartbeat, reconnect and replay semantics.
- [ ] Confirm WebSocket connection limits, subscription limits, throughput and throttling.
- [ ] Validate price/volume fields, corporate actions, market status, stale-feed and gap detection.
- [ ] Implement backend-only credentials, encrypted secrets, strict outbound host allowlist and no browser-side vendor access.
- [ ] Add entitlement checks, per-user access control, audit logs, data retention enforcement and usage monitoring.
- [ ] Keep the unofficial Yahoo adapter visibly labelled as fallback until vendor feed passes conformance tests.
- [ ] Run replay, disconnect/reconnect, duplicate/out-of-order tick, clock-skew and failover tests.
- [ ] Obtain compliance sign-off before setting LICENSED_MARKET_DATA_ENABLED=true.

## Explicit non-goals
- No broker order placement, execution or guaranteed BUY/SELL signals.
- No activation based only on credentials or a successful WebSocket connection.
- No use of a provider whose terms prohibit the required paper simulation/backtesting scope.
