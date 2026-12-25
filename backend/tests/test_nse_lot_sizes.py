import pytest

from app.nse_lot_sizes import parse_nse_lot_csv


def test_parse_nse_permitted_lots_by_symbol_and_expiry():
    report = "SYMBOL,DEC-26,JAN-27\nNIFTY,65,65\nBANKNIFTY,30,30\n"
    assert parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65
    assert parse_nse_lot_csv(report, "banknifty", "JAN-27") == 30


def test_nse_lot_parser_rejects_missing_expiry_or_symbol():
    report = "SYMBOL,DEC-26\nNIFTY,65\n"
    with pytest.raises(ValueError, match="expiry"):
        parse_nse_lot_csv(report, "NIFTY", "FEB-27")
    with pytest.raises(ValueError, match="symbol"):
        parse_nse_lot_csv(report, "BANKNIFTY", "DEC-26")


def test_nse_lot_parser_rejects_unrecognized_or_empty_report():
    with pytest.raises(ValueError, match="empty"):
        parse_nse_lot_csv("", "NIFTY", "DEC-26")
    with pytest.raises(ValueError, match="format"):
        parse_nse_lot_csv("name,qty\nNIFTY,65\n", "NIFTY", "DEC-26")


from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import nse_lot_sizes as nse


SAMPLE_CSV = """SYMBOL,DEC-26,JAN-27,FEB-27
NIFTY,65,65,65
BANKNIFTY,30,30,30
RELIANCE,250,250,250
"""


def test_parse_official_wide_csv_and_normalize_expiry():
    parsed = nse.parse_nse_lot_report(SAMPLE_CSV)
    assert parsed["NIFTY"]["DEC26"] == 65
    assert parsed["BANKNIFTY"]["JAN27"] == 30
    assert nse.parse_nse_lot_csv(SAMPLE_CSV, "reliance", "DEC-26") == 250


def test_parser_rejects_empty_or_invalid_report():
    with pytest.raises(ValueError):
        nse.parse_nse_lot_report("")
    with pytest.raises(ValueError):
        nse.parse_nse_lot_report("SYMBOL,DEC-26\\nNIFTY,0")
    with pytest.raises(ValueError):
        nse.parse_nse_lot_report("bad,header\\nNIFTY,50")


def test_refresh_persists_timestamped_hash_and_full_contract_snapshot(monkeypatch):
    writes = []
    monkeypatch.setattr(nse, "_download_nse_report", lambda: (
        SAMPLE_CSV, "2026-12-25T03:00:00+00:00"
    ))
    monkeypatch.setattr(nse, "_persist_snapshot", lambda rows, retrieved_at, digest, count:
                        writes.append((rows, retrieved_at, digest, count)))
    nse.clear_lot_cache()
    result = nse.refresh_nse_lot_report()
    assert result["status"] == "success"
    assert result["stored"] is True
    assert result["symbol_count"] == 3
    assert result["contract_lot_count"] == 9
    assert len(result["sha256"]) == 64
    assert writes[0][1] == "2026-12-25T03:00:00+00:00"
    assert writes[0][0]["NIFTY"]["DEC26"] == 65
    assert writes[0][3] == 9


def test_status_marks_missing_and_old_snapshots_stale(monkeypatch):
    monkeypatch.setattr(nse, "latest_nse_lot_snapshot", lambda: None)
    missing = nse.nse_lot_report_status()
    assert missing["status"] == "stale"
    assert missing["stale_alert"] is True

    old = (datetime.now(timezone.utc) - timedelta(hours=80)).isoformat()
    monkeypatch.setattr(nse, "latest_nse_lot_snapshot", lambda: {
        "retrieved_at": old, "symbol_count": 2, "contract_lot_count": 6,
    })
    stale = nse.nse_lot_report_status()
    assert stale["status"] == "stale"
    assert stale["age_seconds"] > nse.MAX_REPORT_AGE_SECONDS


def test_fresh_snapshot_status_and_lookup_are_available(monkeypatch):
    fresh = datetime.now(timezone.utc).isoformat()
    rows = {"NIFTY": {"DEC26": 65}}
    monkeypatch.setattr(nse, "latest_nse_lot_snapshot", lambda: {
        "retrieved_at": fresh, "rows": rows, "sha256": "abc",
        "symbol_count": 1, "contract_lot_count": 1,
    })
    nse.clear_lot_cache()
    status = nse.nse_lot_report_status()
    assert status["status"] == "fresh"
    result = nse.get_current_nse_lot_size("NIFTY", "DEC-26")
    assert result["lot_size"] == 65
    assert result["sha256"] == "abc"


def test_stale_snapshot_fails_closed_for_risk_sizing(monkeypatch):
    old = (datetime.now(timezone.utc) - timedelta(hours=80)).isoformat()
    monkeypatch.setattr(nse, "latest_nse_lot_snapshot", lambda: {
        "retrieved_at": old, "rows": {"NIFTY": {"DEC26": 65}}, "sha256": "abc",
    })
    nse.clear_lot_cache()
    with pytest.raises(RuntimeError, match="stale"):
        nse.get_current_nse_lot_size("NIFTY", "DEC-26")
