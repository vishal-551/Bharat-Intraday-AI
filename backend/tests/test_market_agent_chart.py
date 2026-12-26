from app.agents import build_chief_assessment, run_specialist_agents


def test_chart_context_contains_technical_news_and_psychology_evidence():
    team = run_specialist_agents(
        market={"indices": [{"symbol": "NIFTY 50", "price": 25000,
                             "change_pct": 0.25, "timestamp": "2026-12-27T10:00:00+05:30"}]},
        technical=[{"symbol": "NIFTY 50", "timeframe": "5m",
                    "classification": "mixed_conditions", "last_price": 25000,
                    "timestamp": "2026-12-27T10:00:00+05:30",
                    "confluence": {"bullish_components": 3, "bearish_components": 2},
                    "observations": {"trend": "mixed"},
                    "indicators": {"rsi14": 52, "session_vwap": 24980},
                    "reference_levels": {"support_estimate": 24850, "resistance_estimate": 25100},
                    "market_structure": {"higher_high_lower_low_context": "mixed"}}],
        news={"items": [{"title": "RBI policy update", "url": "https://example.com/news",
                         "published_at": "2026-12-27T09:00:00+05:30",
                         "publisher_feed": "Test feed", "event_categories": ["central_bank_policy"],
                         "sentiment": {"label": "mixed_or_unclear"}}]},
        journal_insights={"sample_size": 4},
        data_status={"provider": "FREE_UNOFFICIAL", "fresh": True, "connected": True},
    )
    context = team["chart_context"]
    assert context["technical"][0]["indicators"]["rsi14"] == 52
    assert context["news"][0]["title"] == "RBI policy update"
    assert context["psychology_checks"]
    assert context["data_quality_checks"]


def test_chief_assessment_is_a_research_gate_not_trade_authorization():
    team = run_specialist_agents(
        market={"indices": []}, technical=[], news={"items": []},
        journal_insights={}, data_status={"connected": False, "fresh": False},
    )
    chief = build_chief_assessment(team)
    assert chief["decision"] == "WAIT_FOR_VERIFICATION"
    assert chief["no_trade_authorization"] is True
    assert chief["blockers"]
