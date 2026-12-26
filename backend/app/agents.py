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
    """Synthesize technical, market, event, risk, psychology and data checks into one conditional research brief."""
    agents = team.get("agents", []) if isinstance(team, dict) else []
    by_id = {item.get("id"): item for item in agents if isinstance(item, dict)}
    context = team.get("chart_context", {}) or {}
    tech_rows = context.get("technical", []) or []
    primary = next((x for x in tech_rows if x.get("symbol") == team.get("requested_symbol")), tech_rows[0] if tech_rows else {})
    mtf = team.get("multi_timeframe", {}) or {}
    frames = [mtf.get(tf, {}) for tf in ("5m", "15m", "60m")]
    valid_frames = [x for x in frames if x.get("classification")]
    aligned_bull = len(valid_frames) == 3 and all(x.get("classification") == "bullish_alignment" for x in valid_frames)
    aligned_bear = len(valid_frames) == 3 and all(x.get("classification") == "bearish_alignment" for x in valid_frames)
    indicators = primary.get("indicators") or {}
    levels = primary.get("reference_levels") or {}
    confluence = primary.get("confluence") or {}
    source_status = context.get("source_status") or {}
    data_fresh = bool(source_status.get("fresh")) and bool(source_status.get("connected"))
    blockers = []
    if not primary or not primary.get("classification"):
        blockers.append("Selected-symbol technical candles are unavailable.")
    if not data_fresh:
        blockers.append("Feed freshness is not verified; do not treat displayed prices as live.")
    if len(valid_frames) < 3:
        blockers.append("Complete 5m, 15m and 60m agreement is unavailable.")
    if not context.get("news"):
        blockers.append("Current event/news risk could not be verified.")
    if not confluence.get("volume_confirmed"):
        blockers.append("Relative-volume confirmation is missing.")
    bull = int(confluence.get("bullish_components") or 0)
    bear = int(confluence.get("bearish_components") or 0)
    last = primary.get("last_price")
    support = levels.get("support_estimate")
    resistance = levels.get("resistance_estimate")
    atr = indicators.get("atr14")
    rsi = indicators.get("rsi14")
    plan = {"setup_state":"WAIT","bias":"NEUTRAL","entry_trigger":None,"invalidation":None,
            "target_1":None,"target_2":None,"risk_reward_estimate":None,
            "explanation":"No validated conditional setup. Wait for complete evidence and candle-close confirmation."}
    if last is not None and support is not None and resistance is not None and atr:
        if aligned_bull and bull >= 6 and bull > bear and confluence.get("volume_confirmed"):
            entry = round(max(float(last), float(resistance)) + 0.05 * float(atr), 2)
            stop = round(min(float(support), entry - float(atr)), 2)
            risk = entry - stop
            plan = {"setup_state":"CONDITIONAL_BULLISH_WATCH","bias":"BULLISH_IF_CONFIRMED",
                    "entry_trigger":entry,"invalidation":stop,"target_1":round(entry+2*risk,2),
                    "target_2":round(entry+3*risk,2),"risk_reward_estimate":"1:2 and 1:3 reference scenarios",
                    "explanation":"Only consider this research scenario if price closes above the trigger with volume, feed freshness is independently verified, and event risk is clear. A level touch alone is not confirmation."}
        elif aligned_bear and bear >= 6 and bear > bull and confluence.get("volume_confirmed"):
            entry = round(min(float(last), float(support)) - 0.05 * float(atr), 2)
            stop = round(max(float(resistance), entry + float(atr)), 2)
            risk = stop - entry
            plan = {"setup_state":"CONDITIONAL_BEARISH_WATCH","bias":"BEARISH_IF_CONFIRMED",
                    "entry_trigger":entry,"invalidation":stop,"target_1":round(entry-2*risk,2),
                    "target_2":round(entry-3*risk,2),"risk_reward_estimate":"1:2 and 1:3 reference scenarios",
                    "explanation":"Only consider this research scenario if price closes below the trigger with volume, feed freshness is independently verified, and event risk is clear. A level touch alone is not confirmation."}
    if blockers:
        plan["setup_state"] = "WAIT"
        plan["explanation"] = "Wait: " + " ".join(blockers)
    elif plan["setup_state"] == "WAIT":
        plan["explanation"] = "Indicators do not meet the defined multi-timeframe and volume criteria. No setup is preferable to a forced trade."
    return {
        "name":"Bharat Trade Market Agent",
        "mode":"UNIFIED_CONDITIONAL_RESEARCH",
        "decision":plan["setup_state"],
        "summary":plan["explanation"],
        "setup":plan,
        "evidence":{"symbol":team.get("requested_symbol"),"last_price":last,"timeframe":team.get("research_timeframe"),
            "bullish_components":bull,"bearish_components":bear,"volume_confirmed":bool(confluence.get("volume_confirmed")),
            "multi_timeframe_available":len(valid_frames),"aligned_bullish":aligned_bull,"aligned_bearish":aligned_bear,
            "rsi14":rsi,"support":support,"resistance":resistance,"atr14":atr,"feed_freshness_verified":data_fresh},
        "blockers":blockers,
        "contributing_agents":[item.get("id") for item in agents],
        "psychology_checks":(by_id.get("psychology",{}).get("findings") or []),
        "required_before_any_decision":["Verify quote and candle timestamps with an authoritative source.","Wait for a completed candle close beyond the stated trigger.","Check current news and scheduled events.","Calculate quantity from personal risk budget and actual costs.","Follow the pre-written stop and daily loss limit."],
        "no_trade_authorization":True,
        "disclaimer":"Conditional research scenario only; not a personalised BUY/SELL recommendation, guaranteed signal or broker instruction."
    }
