import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_position_size_endpoint_calculates_whole_unit_quantity():
    response = client.get(
        "/api/risk/position-size",
        params={"capital": 100000, "risk_percent": 1, "entry": 250, "stop": 245},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["risk_budget"] == 1000
    assert result["risk_per_unit"] == 5
    assert result["suggested_quantity"] == 200
    assert result["max_position_value"] == 50000
    assert "not a trade recommendation" in result["warning"].lower()


def test_position_size_endpoint_rejects_equal_entry_and_stop():
    response = client.get(
        "/api/risk/position-size",
        params={"capital": 100000, "risk_percent": 1, "entry": 250, "stop": 250},
    )
    assert response.status_code == 422


def test_position_size_endpoint_rejects_invalid_risk_percent():
    response = client.get(
        "/api/risk/position-size",
        params={"capital": 100000, "risk_percent": 0, "entry": 250, "stop": 245},
    )
    assert response.status_code == 422
