import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import ai_assistant, learning_memory


def test_news_analysis_without_api_key_is_explicit_rules_only(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = ai_assistant.analyse_market_news([{"title": "RBI policy update", "url": "https://example.com"}])
    assert result["mode"] == "rules_only"
    assert result["status"] == "ai_not_configured"
    assert result["event_assessments"] == []


def test_news_analysis_validates_scores_and_source_links(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(ai_assistant, "_responses_json", lambda *args, **kwargs: {
        "summary": "RBI policy headline requires source verification.",
        "market_context": "Rates can affect banks and currency through multiple channels.",
        "overall_risk_level": "medium",
        "event_assessments": [
            {"source_url": "https://publisher.example/rbi", "impact_score": "78", "confidence": "medium"},
            {"source_url": "https://unknown.example/fake", "impact_score": 999, "confidence": "low"},
        ],
        "cross_asset_watchlist": ["INR", "bond yields"],
        "uncertainties": ["Policy details not verified"],
        "confidence": "medium",
    })
    items = [{"title": "RBI policy", "url": "https://publisher.example/rbi"}]
    result = ai_assistant.analyse_market_news(items)
    assert result["mode"] == "openai_responses"
    assert result["event_assessments"][0]["impact_score"] == 78
    assert result["event_assessments"][0]["source_url"] == items[0]["url"]
    assert result["event_assessments"][1]["impact_score"] == 100
    assert result["event_assessments"][1]["source_url"] is None


def test_daily_ingestion_persists_ai_briefing(monkeypatch, tmp_path):
    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "daily.sqlite3"))
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    monkeypatch.setattr("app.research.get_briefing", lambda *args: {
        "source_type": "test RSS",
        "items": [{"title": "NIFTY market update", "url": "https://publisher.example/news",
                   "event_categories": ["general_market_news"], "published_at": None}],
        "source_errors": [],
    })
    monkeypatch.setattr("app.ai_assistant.analyse_market_news", lambda items: {
        "mode": "openai_responses", "status": "analysed",
        "summary": "Daily event summary", "event_assessments": [], "confidence": "medium",
    })
    result = learning_memory.ingest_daily_news()
    assert result["ai_status"] == "analysed"
    assert result["ai_briefing_stored"] is True
    rows = learning_memory.recent_records("daily_ai_briefing", 1)
    assert rows[0]["payload"]["intelligence"]["summary"] == "Daily event summary"
