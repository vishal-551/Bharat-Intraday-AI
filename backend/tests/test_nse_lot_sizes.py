import gzip
import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import nse_lot_sizes as lots


SAMPLE_CSV = "SYMBOL,DEC-26,JAN-27,FEB-27\nNIFTY,65,65,65\nBANKNIFTY,30,30,30\nRELIANCE,250,250,250\n"


def test_parse_nse_permitted_lots_by_symbol_and_expiry():
    assert lots.parse_nse_lot_csv(SAMPLE_CSV, "NIFTY", "DEC-26") == 65
    assert lots.parse_nse_lot_csv(SAMPLE_CSV, "banknifty", "JAN-27") == 30
    parsed = lots.parse_nse_lot_report(SAMPLE_CSV)
    assert parsed["RELIANCE"]["FEB27"] == 250


def test_parser_rejects_missing_expiry_symbol_and_invalid_reports():
    with pytest.raises(ValueError, match="symbol/expiry"):
        lots.parse_nse_lot_csv(SAMPLE_CSV, "NIFTY", "APR-27")
    with pytest.raises(ValueError, match="symbol/expiry"):
        lots.parse_nse_lot_csv(SAMPLE_CSV, "UNKNOWN", "DEC-26")
    with pytest.raises(ValueError, match="empty"):
        lots.parse_nse_lot_report("")
    with pytest.raises(ValueError, match="format"):
        lots.parse_nse_lot_report("name,qty\nNIFTY,65\n")


def test_parser_handles_preamble_and_skips_invalid_cells():
    report = "NSE DERIVATIVES\nPermitted market lot sizes\nSYMBOL,DEC-26,JAN-27\nNIFTY,65,65\nBANKNIFTY,30,0\n"
    assert lots.parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65
    with pytest.raises(ValueError, match="symbol/expiry"):
        lots.parse_nse_lot_csv(report, "BANKNIFTY", "JAN-27")


def test_discover_official_download_link_from_nse_contract_page():
    page = '<a href="https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv">Permitted Lot Sizes (.csv)</a>'
    assert lots.discover_nse_lot_report_url(page).endswith("/fo_mktlots.csv")


def test_discovery_rejects_non_nse_hosts_and_missing_link():
    with pytest.raises(RuntimeError, match="did not expose"):
        lots.discover_nse_lot_report_url('<a href="https://evil.example/lots.csv">Permitted Lot Sizes</a>')


def test_download_discovers_official_link_and_validates_csv(monkeypatch):
    page = '<a href="https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv">Permitted Lot Sizes (.csv)</a>'
    calls = []
    def fake_request(url, accept=None):
        calls.append(url)
        return page.encode() if "contract-information" in url else SAMPLE_CSV.encode()
    monkeypatch.setattr(lots, "_request", fake_request)
    report, retrieved_at, report_url = lots._download_nse_report()
    assert lots.parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65
    assert retrieved_at
    assert calls[1].endswith("fo_mktlots.csv")
    assert report_url == calls[1]


def test_download_supports_official_gzip_csv(monkeypatch):
    page = '<a href="https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv.gz">Permitted Lot Sizes (.csv)</a>'
    payloads = [page.encode(), gzip.compress(b"SYMBOL,DEC-26\nNIFTY,65\n")]
    monkeypatch.setattr(lots, "_request", lambda *args, **kwargs: payloads.pop(0))
    report, _, url = lots._download_nse_report()
    assert "fo_mktlots.csv.gz" in url
    assert lots.parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65


def test_refresh_persists_timestamped_hash_and_full_contract_snapshot(monkeypatch):
    saved = []
    monkeypatch.setattr(lots, "_download_nse_report", lambda: (
        SAMPLE_CSV, "2026-12-25T03:00:00+00:00", lots.NSE_INFORMATION_URL
    ))
    monkeypatch.setattr("app.learning_memory.save_record",
                        lambda kind, payload: saved.append((kind, payload)) or {"stored": True})
    lots.clear_lot_cache()
    result = lots.refresh_nse_lot_report()
    snapshot = next(payload for kind, payload in saved if kind == "nse_lot_report")
    assert result["status"] == "success"
    assert result["stored"] is True
    assert result["symbol_count"] == 3
    assert result["contract_lot_count"] == 9
    assert result["sha256"] == hashlib.sha256(SAMPLE_CSV.encode()).hexdigest()
    assert snapshot["retrieved_at"] == "2026-12-25T03:00:00+00:00"
    assert snapshot["rows"]["NIFTY"]["DEC26"] == 65
    assert any(kind == "nse_lot_refresh" for kind, _ in saved)


def test_failed_refresh_is_recorded_and_does_not_overwrite_snapshot(monkeypatch):
    saved = []
    monkeypatch.setattr("app.learning_memory.save_record",
                        lambda kind, payload: saved.append((kind, payload)) or {"stored": True})
    monkeypatch.setattr(lots, "_download_nse_report",
                        lambda: (_ for _ in ()).throw(RuntimeError("network unavailable")))
    with pytest.raises(RuntimeError, match="network unavailable"):
        lots.refresh_nse_lot_report()
    assert len(saved) == 1
    assert saved[0][0] == "nse_lot_refresh"
    assert saved[0][1]["status"] == "failed"
    assert saved[0][1]["error_type"] == "RuntimeError"


def test_status_marks_missing_and_old_snapshots_stale(monkeypatch):
    monkeypatch.setattr("app.learning_memory.recent_records", lambda kind, limit=1: [])
    missing = lots.nse_lot_report_status()
    assert missing["status"] == "stale"
    assert missing["stale_alert"] is True
    old = (datetime.now(timezone.utc) - timedelta(hours=80)).isoformat()
    monkeypatch.setattr("app.learning_memory.recent_records", lambda kind, limit=1: (
        [{"payload": {"retrieved_at": old, "symbol_count": 2, "contract_lot_count": 6}}]
        if kind == "nse_lot_report" else []
    ))
    stale = lots.nse_lot_report_status()
    assert stale["status"] == "stale"
    assert stale["age_seconds"] > lots.MAX_REPORT_AGE_SECONDS


def test_status_reports_fresh_snapshot_and_last_failed_refresh(monkeypatch):
    now = datetime.now(timezone.utc)
    snapshot = {"retrieved_at": now.isoformat(), "symbol_count": 2,
                "contract_lot_count": 3, "sha256": "abc"}
    def records(kind, limit=1):
        if kind == "nse_lot_report":
            return [{"payload": snapshot}]
        if kind == "nse_lot_refresh":
            return [{"payload": {"status": "failed", "attempted_at": now.isoformat()}}]
        return []
    monkeypatch.setattr("app.learning_memory.recent_records", records)
    status = lots.nse_lot_report_status(now=now)
    assert status["status"] == "fresh"
    assert status["stale_alert"] is True
    assert status["last_refresh_status"] == "failed"


def test_current_lot_lookup_uses_durable_snapshot_and_reports_retrieval_time(monkeypatch):
    fresh = datetime.now(timezone.utc).isoformat()
    snapshot = {"retrieved_at": fresh, "rows": {"NIFTY": {"DEC26": 65}},
                "sha256": "abc", "source_url": lots.NSE_INFORMATION_URL}
    monkeypatch.setattr("app.learning_memory.recent_records", lambda kind, limit=1: (
        [{"payload": snapshot}] if kind == "nse_lot_report" else []
    ))
    lots.clear_lot_cache()
    result = lots.get_current_nse_lot_size("NIFTY", "DEC-26")
    assert result["lot_size"] == 65
    assert result["retrieved_at"] == fresh
    assert result["sha256"] == "abc"


def test_stale_snapshot_fails_closed_even_if_available_from_storage(monkeypatch):
    stale = (datetime.now(timezone.utc) - timedelta(hours=80)).isoformat()
    snapshot = {"retrieved_at": stale, "rows": {"NIFTY": {"DEC26": 65}},
                "sha256": "abc", "source_url": lots.NSE_INFORMATION_URL}
    monkeypatch.setattr("app.learning_memory.recent_records", lambda kind, limit=1: (
        [{"payload": snapshot}] if kind == "nse_lot_report" else []
    ))
    lots.clear_lot_cache()
    with pytest.raises(RuntimeError, match="stale"):
        lots.get_current_nse_lot_size("NIFTY", "DEC-26")
