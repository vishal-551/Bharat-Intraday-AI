"""Specialist research agents. Deterministic checks, not autonomous trading."""
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo


AGENT_CATALOG = [
    {"id":"market","name":"Market Intelligence Agent","role":"Summarises supplied index and watchlist observations."},
    {"id":"technical","name":"Technical Structure Agent","role":"Reviews indicator and multi-timeframe confluence."},
    {"id":"psychology","name":"Trading Psychology Agent","role":"Checks cognitive biases, emotional discipline and journal process."},
    {"id":"risk","name":"Risk Guardian Agent","role":"Checks exposure, stop-risk inputs and risk-process completeness."},
    {"id":"strategy","name":"Strategy Research Agent","role":"Reviews backtest quality, sample size, costs and out-of-sample evidence."},
    {"id":"regime","name":"Market Regime Agent","role":"Labels supplied trend/range/volatility observations cautiously."},
    {"id":"event","name":"Event & News Risk Agent","role":"Flags headlines and scheduled-event verification needs."},
    {"id":"data_quality","name":"Data Quality Agent","role":"Checks timestamps, missing fields, freshness and provider caveats."},
    {"id":"education","name":"Learning Coach Agent","role":"Turns concepts and journal reviews into educational prompts."},
]


def run_specialist_agents(*, market: dict, technical: list, news: dict, journal_insights: dict, data_status: dict):
    """Produce explainable checklists from supplied application context; no prediction or order."""
    symbols = market.get("indices", []) if isinstance(market, dict) else []
    observations = [x for x in technical if isinstance(x, dict)]
    headlines = news.get("items", []) if isinstance(news, dict) else []
    stale = bool(data_status.get("fresh") is False or data_status.get("connected") is False)
    psychology = [
        {"bias":"Confirmation bias","check":"Write the strongest credible opposing explanation before accepting a thesis."},
        {"bias":"FOMO / herding","check":"Separate verified price/news evidence from social-media excitement and urgency."},
        {"bias":"Loss aversion / disposition effect","check":"Review whether exit decisions followed the pre-written invalidation rule."},
        {"bias":"Overconfidence and recency","check":"Record sample size and compare recent outcomes with the full journal history."},
        {"bias":"Revenge trading","check":"After a loss, check whether a cooling-off rule and daily loss limit were respected."},
    ]
    data_checks = [
        {"check":"Provider identity","status":data_status.get("provider","unknown")},
        {"check":"Freshness","status":"stale_or_unavailable" if stale else ("fresh_flag_not_confirmed" if data_status.get("fresh") is None else "fresh_flagged")},
        {"check":"Watchlist observations","status":len(symbols)},
        {"check":"Technical observations","status":len(observations)},
        {"check":"News items","status":len(headlines)},
    ]
    return {
        "generated_at":datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "mode":"SPECIALIST_RESEARCH_ONLY",
        "agents":[
            {"id":"market","name":"Market Intelligence Agent","status":"review_required" if symbols else "insufficient_data","findings":[f"{len(symbols)} watchlist/index observations supplied."],"next_checks":["Verify current price and timestamp with an authoritative exchange or licensed data source."]},
            {"id":"technical","name":"Technical Structure Agent","status":"review_required" if observations else "insufficient_data","findings":[f"{len(observations)} technical observations supplied."],"next_checks":["Compare timeframe agreement and note contradictory indicators; disagreement means uncertainty."]},
            {"id":"psychology","name":"Trading Psychology Agent","status":"educational_checklist","findings":psychology,"next_checks":["Review journal emotion tags and compare planned versus actual process; do not infer a mental state from price data."]},
            {"id":"risk","name":"Risk Guardian Agent","status":"process_check","findings":["No portfolio positions were supplied to this run; portfolio exposure cannot be assessed."],"next_checks":["Set a maximum loss budget before any discretionary decision.","Stress-test gaps, slippage, fees and correlated positions."]},
            {"id":"strategy","name":"Strategy Research Agent","status":"process_check","findings":["Backtest results must include realistic costs and a separate chronological holdout."],"next_checks":["Check trade count, drawdown, expectancy and sensitivity to costs.","Avoid selecting parameters on the same sample used to report performance."]},
            {"id":"regime","name":"Market Regime Agent","status":"review_required" if observations else "insufficient_data","findings":["Regime labels require validated trend, range and volatility measures; this run does not infer a regime from missing observations."],"next_checks":["Compare ADX, moving-average structure, ATR and range expansion across timeframes."]},
            {"id":"event","name":"Event & News Risk Agent","status":"review_required" if headlines else "no_items_returned","findings":[f"{len(headlines)} headline items supplied; keyword relevance is not verification."],"next_checks":["Open original publisher or exchange releases and confirm event time and facts."]},
            {"id":"data_quality","name":"Data Quality Agent","status":"attention" if stale else "checks_reported","findings":data_checks,"next_checks":["Verify exchange timestamps, missing candles, symbol mapping and corporate-action adjustments."]},
            {"id":"education","name":"Learning Coach Agent","status":"available","findings":[{"journal_insights_available":bool(journal_insights),"message":"Use journal reviews to identify process improvements, not to promise a profitable edge."}],"next_checks":["Record thesis, evidence, invalidation condition and outcome review for each research exercise."]},
        ],
        "journal_insights":journal_insights,
        "chart_context": {
            "market": [
                {"symbol": item.get("symbol"), "price": item.get("price"),
                 "change_pct": item.get("change_pct"), "timestamp": item.get("timestamp")}
                for item in symbols if isinstance(item, dict)
            ],
            "technical": [
                {"symbol": item.get("symbol"), "timeframe": item.get("timeframe"),
                 "classification": item.get("classification"),
                 "last_price": item.get("last_price"), "timestamp": item.get("timestamp"),
                 "confluence": item.get("confluence"), "observations": item.get("observations"),
                 "indicators": item.get("indicators"), "reference_levels": item.get("reference_levels"),
                 "market_structure": item.get("market_structure")}
                for item in observations
            ],
            "news": [
                {"title": item.get("title"), "url": item.get("url"),
                 "published_at": item.get("published_at"),
                 "publisher_feed": item.get("publisher_feed"),
                 "event_categories": item.get("event_categories"),
                 "sentiment": item.get("sentiment", {}).get("label") if isinstance(item.get("sentiment"), dict) else None}
                for item in headlines[:6]
            ],
            "psychology_checks": psychology,
            "data_quality_checks": data_checks,
            "source_status": data_status,
            "generated_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        },
        "disclaimer":"Agents are explainable research checklists, not independent human experts, psychological diagnosis, financial advice, forecasts or trade instructions. No broker execution.",
    }


def build_chief_assessment(team: dict) -> dict:
    """Combine specialist checklists into a conservative, explainable research gate."""
    agents = team.get("agents", []) if isinstance(team, dict) else []
    by_id = {item.get("id"): item for item in agents if isinstance(item, dict)}
    technical = by_id.get("technical", {})
    market = by_id.get("market", {})
    event = by_id.get("event", {})
    data = by_id.get("data_quality", {})
    risk = by_id.get("risk", {})
    blockers = []
    if market.get("status") == "insufficient_data":
        blockers.append("Market observations are unavailable.")
    if technical.get("status") == "insufficient_data":
        blockers.append("Technical observations are unavailable.")
    if data.get("status") == "attention":
        blockers.append("Market data freshness or connectivity needs attention.")
    if event.get("status") == "no_items_returned":
        blockers.append("No news items were returned; event risk is unverified.")
    if risk.get("status") != "process_check":
        blockers.append("Risk process has not been fully assessed.")
    return {
        "name": "Chief Trading Intelligence Agent",
        "mode": "CONSERVATIVE_RESEARCH_GATE",
        "decision": "WAIT_FOR_VERIFICATION" if blockers else "RESEARCH_REVIEW_REQUIRED",
        "summary": ("Do not treat this run as an actionable setup. Resolve the evidence gaps first."
                    if blockers else "Specialist checks are available, but a human must verify the setup and risk plan."),
        "blockers": blockers,
        "contributing_agents": [item.get("id") for item in agents],
        "required_before_paper_experiment": [
            "Verify live exchange-grade price and candle timestamps.",
            "Confirm the technical thesis, entry trigger and invalidation level.",
            "Review current news and scheduled events from original sources.",
            "Calculate position size, stop risk, costs and available capital.",
            "Check the trader's pre-trade psychology checklist."
        ],
        "no_trade_authorization": True,
        "disclaimer": "This is an evidence-quality gate for research only, not a BUY/SELL recommendation or broker instruction."
    }
