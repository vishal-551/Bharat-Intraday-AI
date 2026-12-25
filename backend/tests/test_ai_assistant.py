import io
import sys
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from app import ai_assistant


def test_openai_http_error_body_is_not_exposed(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-secret")
    monkeypatch.setattr(
        ai_assistant,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            HTTPError(
                "https://api.openai.com/v1/responses",
                401,
                "unauthorized",
                {},
                io.BytesIO(b'{"error":"bad key: unit-test-secret"}'),
            )
        ),
    )
    with pytest.raises(RuntimeError) as exc:
        ai_assistant.ask("Explain RSI", {})
    assert "HTTP 401" in str(exc.value)
    assert "unit-test-secret" not in str(exc.value)
    assert "bad key" not in str(exc.value)


def test_ai_rules_mode_does_not_call_provider(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = ai_assistant.ask("Explain VWAP", {"sources": []})
    assert result["mode"] == "rules_only"
    assert result["model"] is None
