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


from datetime import datetime, timedelta, timezone
import app.nse_lot_sizes as nse


def test_parser_accepts_nse_report_with_preamble_and_skips_invalid_cells():
    report = "NSE DERIVATIVES\\nPermitted market lot sizes\\nSYMBOL,DEC-26,JAN-27\\nNIFTY,65,65\\nBANKNIFTY,30,0\\n"
    assert nse.parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65
    with pytest.raises(ValueError, match="symbol/expiry"):
        nse.parse_nse_lot_csv(report, "BANKNIFTY", "JAN-27")


def test_refresh_persists_dated_snapshot_and_returns_no_lot_values_in_status(monkeypatch):
    saved = []
    monkeypatch.setattr(nse, "_download_nse_report", lambda: (
        "SYMBOL,DEC-26,JAN-27\\nNIFTY,65,65\\nBANKNIFTY,30,30\\n",
        "2026-12-25T03:00:00+00:00",
    ))
    monkeypatch.setattr(nse, "_persist_snapshot", lambda snapshot: saved.append(snapshot))
    nse.clear_lot_cache()
    result = nse.refresh_nse_lot_sizes()
    assert result["status"] == "refreshed"
    assert len(saved) == 1
    assert saved[0]["retrieval_date_utc"] == "2026-12-25"
    assert saved[0]["report_sha256"]
    assert saved[0]["lots"]["NIFTY"]["DEC-26"] == 65
    assert "lots" not in result["snapshot"]


def test_latest_snapshot_status_emits_stale_alert(monkeypatch):
    from app import learning_memory
    old = (datetime.now(timezone.utc) - timedelta(hours=40)).isoformat()
    monkeypatch.setattr(learning_memory, "recent_records", lambda kind, limit=1: [
        {"payload": {"retrieved_at": old, "symbols_count": 2, "expiries": ["DEC-26"],
                     "report_sha256": "abc"}}
    ])
    result = nse.get_latest_nse_lot_status()
    assert result["status"] == "stale"
    assert result["stale"] is True
    assert result["alert"] == "NSE_LOT_REPORT_STALE"


def test_latest_snapshot_status_reports_missing_snapshot(monkeypatch):
    from app import learning_memory
    monkeypatch.setattr(learning_memory, "recent_records", lambda kind, limit=1: [])
    nse.clear_lot_cache()
    result = nse.get_latest_nse_lot_status()
    assert result["status"] == "unavailable"
    assert result["alert"] == "NSE_LOT_REPORT_MISSING"


def test_failed_refresh_fails_closed_and_does_not_keep_cached_lots(monkeypatch):
    monkeypatch.setattr(nse, "_download_nse_report", lambda: (_ for _ in ()).throw(TimeoutError()))
    nse._cache.update({"rows": "SYMBOL,DEC-26\\nNIFTY,65\\n", "loaded_at": 1, "as_of": "2026-12-25T00:00:00+00:00"})
    result = nse.refresh_nse_lot_sizes()
    assert result["status"] == "unavailable"
    assert result["alert"] == "NSE_LOT_REPORT_REFRESH_FAILED"
    assert nse._cache["rows"] is None


def test_current_lot_lookup_uses_validated_official_report_and_reports_retrieval_time(monkeypatch):
    monkeypatch.setattr(nse, "_download_nse_report", lambda: (
        "SYMBOL,DEC-26\\nNIFTY,65\\n", "2026-12-25T03:00:00+00:00"))
    monkeypatch.setattr(nse, "_persist_snapshot", lambda snapshot: None)
    nse.clear_lot_cache()
    result = nse.get_current_nse_lot_size("NIFTY", "DEC-26")
    assert result["lot_size"] == 65
    assert result["source"] == nse.NSE_LOT_CSV_URL
    assert result["retrieved_at"] == "2026-12-25T03:00:00+00:00"


from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import app.nse_lot_sizes as lots


def test_discover_official_download_link_from_nse_contract_page():
    page = '<a href="https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv">Permitted Lot Sizes (.csv)</a>'
    assert lots.discover_nse_lot_report_url(page).endswith("/fo_mktlots.csv")


def test_discovery_rejects_non_nse_hosts_and_missing_link():
    with pytest.raises(RuntimeError, match="did not expose"):
        lots.discover_nse_lot_report_url('<a href="https://evil.example/lots.csv">Permitted Lot Sizes</a>')


def test_refresh_downloads_from_discovered_nse_link_and_persists_hashed_snapshot(monkeypatch):
    page = '<a href="https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv">Permitted Lot Sizes (.csv)</a>'
    csv_text = "SYMBOL,DEC-26,JAN-27\\nNIFTY,65,65\\nBANKNIFTY,30,30\\n"
    calls = []
    def fake_request(url, accept=None):
        calls.append(url)
        return page.encode() if "contract-information" in url else csv_text.encode()
    saved = []
    monkeypatch.setattr(lots, "_request", fake_request)
    monkeypatch.setattr("app.learning_memory.save_record", lambda kind, payload: saved.append((kind, payload)) or {"stored": True})
    result = lots.refresh_nse_lot_report()
    assert result["status"] == "success"
    assert result["symbol_count"] == 2
    assert result["contract_lot_count"] == 4
    assert calls[1].endswith("fo_mktlots.csv")
    assert result["sha256"] == hashlib.sha256(csv_text.encode()).hexdigest()
    assert any(kind == "nse_lot_report" for kind, _ in saved)
    assert any(kind == "nse_lot_refresh" for kind, _ in saved)


def test_download_supports_official_gzip_csv(monkeypatch):
    page = '<a href="https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv.gz">Permitted Lot Sizes (.csv)</a>'
    csv_text = "SYMBOL,DEC-26\\nNIFTY,65\\n"
    payloads = [page.encode(), gzip.compress(csv_text.encode())]
    monkeypatch.setattr(lots, "_request", lambda *args, **kwargs: payloads.pop(0))
    report, _, url = lots._download_nse_report()
    assert "fo_mktlots.csv.gz" in url
    assert lots.parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65


def test_failed_refresh_is_recorded_and_does_not_overwrite_snapshot(monkeypatch):
    saved = []
    monkeypatch.setattr("app.learning_memory.save_record", lambda kind, payload: saved.append((kind, payload)) or {"stored": True})
    monkeypatch.setattr(lots, "_download_nse_report", lambda: (_ for _ in ()).throw(RuntimeError("network unavailable")))
    with pytest.raises(RuntimeError, match="network unavailable"):
        lots.refresh_nse_lot_report()
    assert len(saved) == 1
    assert saved[0][0] == "nse_lot_refresh"
    assert saved[0][1]["status"] == "failed"
    assert saved[0][1]["error_type"] == "RuntimeError"


def test_lot_status_flags_missing_and_stale_snapshots(monkeypatch):
    monkeypatch.setattr("app.learning_memory.recent_records", lambda kind, limit=1: [])
    status = lots.nse_lot_report_status()
    assert status["status"] == "stale"
    assert status["stale_alert"] is True
    assert status["warning"]


def test_lot_status_reports_fresh_snapshot_and_last_failed_refresh(monkeypatch):
    now = datetime.now(timezone.utc)
    snapshot = {"retrieved_at": now.isoformat(), "symbol_count": 2, "contract_lot_count": 3, "sha256": "abc"}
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


def test_get_current_lot_blocks_stale_snapshot_even_if_cached(monkeypatch):
    stale = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    monkeypatch.setattr(lots, "_load_snapshot", lambda: ({"NIFTY": {"DEC26": 65}}, stale, "hash", lots.NSE_INFORMATION_URL))
    with pytest.raises(RuntimeError, match="stale"):
        lots.get_current_nse_lot_size("NIFTY", "DEC-26")
