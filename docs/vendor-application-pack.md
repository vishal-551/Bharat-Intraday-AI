# Bharat Trade — licensed market-data vendor application pack

**Prepared:** 28 December 2026  
**Product mode:** INFORMATION_ONLY — research/analytics only; no broker connectivity, order routing or execution.  
**Applicant:** Bharat Trade (project: Bharat Intraday AI)  
**Website:** https://vishal-551.github.io/Bharat-Intraday-AI/  
**Technical contact:** [Applicant name] · [Business/legal entity] · [GSTIN, if applicable] · [Email] · [Phone]  
**Important:** This is an enquiry and permission request, not a representation that any licence or exchange approval has been granted. Do not send credentials or payment until the scope and permitted uses are confirmed in a signed agreement.

## 1. TrueData — initial API and licensing enquiry

**To:** sales@truedata.in (API application and commercial enquiry)  
**Cc:** support@truedata.in (technical/API support)  
**Subject:** API + exchange licensing enquiry — Bharat Trade public website, analytics, historical storage and paper-simulation scope

Dear TrueData API and Compliance Team,

We are evaluating an authorised Indian market-data feed for Bharat Trade, a browser-based Indian-market research and technical-analysis platform. We would like to request a formal feasibility and licensing review before applying for API credentials or activating any feed.

The product is strictly **INFORMATION_ONLY**. It does not connect to brokers, route orders, execute trades, or promise investment returns. Proposed functions include chart display, watchlists, technical indicators, multi-timeframe analysis, volume/market-structure calculations, historical research, and AI-generated explanations with clear source/time labels.

Please confirm in writing whether TrueData can supply an API/WebSocket licence, together with all required exchange permissions, for each of the following distinct use cases:

1. **Public website display:** real-time, delayed and/or end-of-day data displayed to public visitors and authenticated users on our website. Please specify whether login is mandatory, permitted audience, concurrent users, display limits, attribution and whether each end-user needs an exchange entitlement.
2. **Multi-user access / redistribution:** backend ingestion with controlled distribution to multiple website users. Please identify the exact redistribution/display licence and exchange approval required, including whether derived-only outputs can be shown without exposing raw ticks.
3. **Historical storage:** server-side storage of ticks, OHLC bars and instrument metadata; retention periods; archival; deletion on termination; and whether stored data may be replayed to entitled users.
4. **Derived analytics:** server-side calculation and display of indicators, support/resistance, multi-timeframe summaries, alerts, AI explanations and chart overlays. Please state which derived values are treated as derived data and whether external display needs separate approval.
5. **Paper trading / simulation:** our product currently includes an informational paper portfolio / simulated order ledger for user education and strategy research. We need explicit written confirmation whether any licensed feed may be used as the price input for simulated orders, paper P&L, strategy replay or model portfolios. If this use is prohibited, please state that clearly and identify any approved alternative (for example, delayed/EOD data with a separate exchange licence). We will not enable this feature with TrueData data unless expressly permitted by the relevant exchange and TrueData.
6. **Backtesting:** use of historical licensed data for non-executable historical strategy research, including walk-forward tests and statistical summaries. Please distinguish permitted internal research from public display of backtest outputs or derived performance statistics.

Please also provide:
- Current API application form, agreement and exchange approval workflow.
- Supported exchange/segments (NSE cash, indices, F&O; BSE; MCX), instrument coverage and permitted data levels.
- API/WebSocket protocol documentation, sandbox endpoint, test credentials process, SDK versions and sample payloads.
- Tick/quote/OHLC fields, timestamp/timezone semantics, sequence numbers, heartbeat, reconnect, replay and correction handling.
- Historical endpoints, available depth, lookback limits, rate limits, subscription/connection limits and expected latency.
- Commercial pricing, exchange/user fees, minimum commitments, trial terms and GST invoicing.
- Security requirements: IP allowlisting, TLS, credential rotation, permitted cloud hosting, sub-processors and incident notification.
- Required disclosures, source attribution, delayed-data labels, audit/reporting and retention controls.

We will keep the feed disabled until the written agreement and exchange permissions explicitly cover the approved audience and every intended data use. A vendor login or sandbox credential alone will not be treated as permission to display, redistribute or simulate.

Please route this enquiry to the API licensing/compliance team and advise the correct application process.

Regards,  
[Applicant name]  
Bharat Trade / Bharat Intraday AI  
[Legal entity and registered address]  
[Email] | [Phone]

### TrueData public guidance to reconcile before purchase
TrueData's public API terms state that data is for a single subscriber's personal/proprietary use and prohibit third-party redistribution/display without requisite exchange approval; its API pages also say public/client display requires written approval. Its published compliance page states virtual/paper trading and simulation use are not permitted, and that real-time market data in trading-education platforms is restricted. Therefore this application explicitly requests written clarification and does **not** assume TrueData will approve paper simulation or real-time public display. If these restrictions cannot be contractually varied with exchange approval, do not use TrueData data for those functions.

## 2. NSE Data & Analytics — direct exchange licensing enquiry

**To:** marketdata@nse.co.in  
**Subject:** NSE market-data licence enquiry — public multi-user display, derived analytics, historical storage and simulation permissions for Bharat Trade

Dear NSE Data & Analytics Market Data Licensing Team,

We are evaluating a compliant NSE market-data licence for Bharat Trade, a browser-based Indian-market information and technical-analysis website. We request guidance on the correct product, application and approval path for the proposed use cases below.

**Product description**
- Website: https://vishal-551.github.io/Bharat-Intraday-AI/
- Product: market watchlists, charting, technical indicators, historical research, multi-timeframe calculations and explanatory AI summaries.
- Mode: INFORMATION_ONLY. No broker connection, order routing or trade execution.
- Audience: [public visitors / registered users / estimated concurrent users — to be completed].
- Hosting and processing: backend-only data ingestion and processing; no exchange/vendor credentials in browser code.

Please advise availability and licensing conditions for:
1. Real-time, snapshot, delayed and end-of-day NSE cash-equity and index data, plus F&O if separately available.
2. Public website display versus authenticated multi-user display; user counts, display devices, attribution and entitlement requirements.
3. Redistribution of raw market data and any permitted display of derived data.
4. Server-side storage, caching, historical retention, archival, replay and deletion obligations.
5. Derived analytics such as OHLC aggregation, indicators, alerts, chart overlays and AI-generated summaries.
6. Use of historical data for internal backtesting, walk-forward research and public presentation of derived statistical outputs.
7. Use of licensed prices as inputs to a non-executable paper portfolio or simulated trading ledger. Please confirm whether this is permitted, prohibited, or requires separate written approval/licence. We will not activate simulation with NSE data without explicit written permission.
8. Required approvals from NSE, SEBI or any other authority for the described product category, especially if the platform is treated as trading education or a simulated-trading service.

Please share the current policy documents, product catalogue, application forms, domestic tariffs, agreement templates, technical delivery options, test/sandbox process, compliance contact and expected review timelines. Please identify any prohibited use cases and whether a compliant delayed/EOD-only alternative is available.

We will not redistribute, display or process NSE data beyond the permissions granted in a signed licence.

Regards,  
[Applicant name]  
Bharat Trade / Bharat Intraday AI  
[Legal entity and registered address]  
[Email] | [Phone]

## 3. Scope matrix to attach to both applications

| Use case | Requested scope | Must be expressly approved |
|---|---|---|
| Website display | Public and authenticated website users; real-time/delayed/EOD separately | Yes |
| Multi-user distribution | Server-to-browser distribution, user caps and entitlement model | Yes |
| Historical storage | Ticks/bars/instrument metadata; retention and deletion | Yes |
| Derived analytics | Indicators, alerts, chart overlays, AI explanations | Yes |
| Paper simulation | Simulated order prices, portfolio valuation and paper P&L | Yes — explicit separate answer |
| Backtesting | Historical research, walk-forward and aggregate outputs | Yes |
| Public derived results | Displaying aggregate statistics and research output to users | Yes |
| Mobile access | Same website via mobile browser / optional app webview | Yes |

## 4. Application information to complete before sending

- [ ] Applicant legal name and entity type (individual / proprietorship / company / LLP).
- [ ] Registered address, GSTIN/PAN and billing details, as requested by vendor.
- [ ] Technical and compliance contact details.
- [ ] Website ownership and product screenshots / feature walkthrough.
- [ ] Audience model: public or login-only, expected registered users and peak concurrent users.
- [ ] Exact exchange segments and instrument universe.
- [ ] Requested data types, intervals, latency and historical lookback.
- [ ] Hosting region, cloud provider, backend architecture and data security controls.
- [ ] Data retention, user entitlement and audit approach.
- [ ] Separate yes/no response required for paper simulation and public backtest outputs.

Do not invent entity details or user estimates. Complete placeholders before sending.

## 5. Decision gates — no feed activation

- [ ] Vendor confirms it can contractually supply the requested product.
- [ ] Relevant exchange approval(s) are evidenced in writing.
- [ ] Agreement names the applicant entity and the website/product.
- [ ] Agreement explicitly lists public display, multi-user distribution and permitted user counts.
- [ ] Storage, retention, derived analytics, paper simulation and backtesting each have explicit written outcomes.
- [ ] Current protocol docs and sandbox credentials are received.
- [ ] Technical/security review and conformance suite pass.
- [ ] Compliance sign-off recorded against agreement/version and effective dates.

**If paper simulation is not permitted:** keep licensed data completely out of the paper portfolio and backtesting input path. Do not assume that a research-only label overrides vendor or exchange restrictions. Use a separately licensed data source whose written terms explicitly permit the intended use, or leave the feature disabled.

## 6. Protocol-document review (public reference only)

The public TrueData WebSocket reference currently documents sandbox and production streaming environments, shows example ports 8086 (sandbox) and 8084 (production), and gives a credential-bearing `wss://push.truedata.in:...` URL pattern. It describes a successful-login entitlement response with subscribed segments, maximum symbols and tick/1-minute/5-minute subscription modes. Its listed tick packet fields include symbol ID, timestamp, LTP/LTQ, ATP, total traded quantity, OHLC/previous close, OI, turnover, special tag, tick sequence number and optional bid/ask quantities; bar packets list symbol ID, timestamp, OHLC, volume and OI. These are documentation-level field names only: the page does not fully define an unambiguous serialization/framing schema, timestamp timezone guarantees, sequence reset rules, reconnect/replay behaviour, heartbeat, correction semantics or error catalogue. The page is marked as updated almost two years ago. We therefore did not implement a live parser or connect to the sample endpoint. Obtain current vendor-issued versioned documentation and sandbox payload captures before protocol-specific implementation.

A vendor-neutral normalized tick contract and tests now check required identity/timestamp/sequence/price/volume fields and reject malformed values. These tests validate our internal canonical model only; they are not a substitute for TrueData wire-protocol conformance. NSE feed delivery protocol remains unspecified pending NSE Data & Analytics response.

## 7. Official references checked (28 December 2026)

- TrueData API product and published terms: https://www.truedata.in/products/marketdataapi
- TrueData API overview and compliance statements: https://www.truedata.in/market-data-apis
- TrueData API application / contact: https://www.truedata.in/information/contact
- TrueData API WebSocket reference (protocol details are account/documentation dependent): https://truedataapi.readme.io/reference/websocket-api
- NSE Data & Analytics contact: https://www.nseindia.in/static/nse-data-and-analytics/contact-us
- NSE market-data non-display policy reference: https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Display_Policy.pdf

**Protocol status:** Public documentation links are discovery references only. No vendor-specific wire protocol, credentials, entitlement or production endpoint is embedded in the application. Implement against the exact vendor-issued version and agreement after approval.
