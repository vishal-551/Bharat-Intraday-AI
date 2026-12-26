import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents import build_chief_assessment, run_specialist_agents


def sample_team():
    market = {
        "indices": [
            {"symbol": "NIFTY 50", "price": 25000, "change_pct": 0.4,
             "timestamp": "2026-12-27T10:00:00+05:30"}
        ]
    }
    technical = [{
        "symbol": "NIFTY 50", "timeframe": "5m",
        "classification": "mixed_conditions", "last_price": 25000,
        "timestamp": "2026-12-27T10:00:00+05:30",
        "confluence": {"bullish_components": 3, "bearish_components": 2},
        "observations": {"trend": "mixed"},
        "indicators": {"rsi14": 52, "session_vwap": 24980},
        "reference_levels": {"support_estimate": 24850, "resistance_estimate": 25100},
        "market_structure": {"higher_high_lower_low_context": "mixed"},
    }]
    news = {"items": [{
        "title": "RBI policy update",
        "url": "https://example.com/news",
        "published_at": "2026-12-27T09:00:00+05:30",
        "publisher_feed": "Test feed",
        "event_categories": ["central_bank_policy"],
        "sentiment": {"label": "mixed_or_unclear"},
    }]}
    data_status = {"provider": "FREE_UNOFFICIAL", "fresh": True, "connected": True}
    return run_specialist_agents(
        market=market, technical=technical, news=news,
        journal_insights={"sample_size": 4}, data_status=data_status,
    )


def test_specialist_agent_output_contains_compact_chart_evidence():
    result = sample_team()
    context = result["chart_context"]
    assert context["market"][0]["symbol"] == "NIFTY 50"
    assert context["technical"][0]["indicators"]["rsi14"] == 52
    assert context["news"][0]["title"] == "RBI policy update"
    assert context["psychology_checks"]
    assert context["data_quality_checks"]


def test_chief_agent_gate_exposes_blockers_and_never_authorizes_a_trade():
    result = sample_team()
    result["chief_agent"] = build_chief_assessment(result)
    assert result["chief_agent"]["no_trade_authorization"] is True
    assert result["chief_agent"]["decision"] in {
        "WAIT_FOR_VERIFICATION", "RESEARCH_REVIEW_REQUIRED"
    }
    assert "technical" in result["chief_agent"]["contributing_agents"]


def test_missing_market_and_technical_inputs_force_wait():
    result = run_specialist_agents(
        market={"indices": []}, technical=[], news={"items": []},
        journal_insights={}, data_status={"connected": False, "fresh": False},
    )
    chief = build_chief_assessment(result)
    assert chief["decision"] == "WAIT_FOR_VERIFICATION"
    assert chief["blockers"]
