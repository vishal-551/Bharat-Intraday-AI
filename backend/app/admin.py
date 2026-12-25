"""Small, server-side protected admin status API.

Credentials are configured only as Render secrets. No secret values are returned.
"""
import hmac
import hashlib
import os
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from .market_provider import feed
from .nse_lot_sizes import get_latest_nse_lot_status, refresh_nse_lot_sizes
from .learning_memory import (cleanup_admin_sessions, delete_admin_session, get_admin_session_expiry, ingest_daily_news, recent_records, save_record, storage_status, store_admin_session)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _audit(action: str, outcome: str, details: dict | None = None):
    """Persist a minimal admin activity record without credentials or secret values."""
    try:
        save_record("admin_audit", {"action": action, "outcome": outcome, "details": details or {}})
    except Exception:
        # Audit storage failure must not leak secrets or break the operational response.
        pass
_attempt_lock = Lock()
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)
_BLOCK_WINDOW_SECONDS = 300
_BLOCK_AFTER_FAILURES = 5
_ADMIN_SESSION_TTL_SECONDS = max(300, min(int(os.getenv("ADMIN_SESSION_TTL_SECONDS", "1800")), 86400))


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


def _check_admin_attempt(client_key: str) -> None:
    now = time.monotonic()
    with _attempt_lock:
        attempts = _failed_attempts[client_key]
        while attempts and now - attempts[0] > _BLOCK_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= _BLOCK_AFTER_FAILURES:
            raise HTTPException(status_code=429, detail="Too many failed admin login attempts. Try again later.")


def _record_admin_failure(client_key: str) -> None:
    with _attempt_lock:
        _failed_attempts[client_key].append(time.monotonic())


def _clear_admin_failures(client_key: str) -> None:
    with _attempt_lock:
        _failed_attempts.pop(client_key, None)


def create_admin_session(payload: AdminLogin, request: Request) -> dict:
    username = os.getenv("ADMIN_USERNAME", "")
    password = os.getenv("ADMIN_PASSWORD", "")
    if not username or not password:
        raise HTTPException(status_code=503, detail="Admin login is not configured on the server.")
    client_key = request.client.host if request.client else "unknown-client"
    _check_admin_attempt(client_key)
    valid_user = hmac.compare_digest(payload.username.encode(), username.encode())
    valid_pass = hmac.compare_digest(payload.password.encode(), password.encode())
    if not (valid_user and valid_pass):
        _record_admin_failure(client_key)
        raise HTTPException(status_code=401, detail="Invalid admin credentials.")
    _clear_admin_failures(client_key)
    token = secrets.token_urlsafe(48)
    expires_at = time.time() + _ADMIN_SESSION_TTL_SECONDS
    cleanup_admin_sessions()
    store_admin_session(hashlib.sha256(token.encode()).hexdigest(), expires_at)
    _audit("admin_login", "success")
    return {"access_token": token, "token_type": "Bearer", "expires_in": _ADMIN_SESSION_TTL_SECONDS}


def require_admin(authorization: str | None = Header(default=None)) -> bool:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Admin session required.")
    token = authorization[7:].strip()
    if not token or len(token) > 256:
        raise HTTPException(status_code=401, detail="Admin session is invalid or expired.")
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    expiry = get_admin_session_expiry(token_hash)
    if expiry is None or expiry <= time.time():
        if expiry is not None:
            delete_admin_session(token_hash)
        raise HTTPException(status_code=401, detail="Admin session is invalid or expired.")
    return True


def admin_session_dependency(authorization: str | None = Header(default=None)) -> bool:
    return require_admin(authorization)


@router.post("/session")
def admin_login(payload: AdminLogin, request: Request):
    return create_admin_session(payload, request)


@router.get("/session")
def admin_session_status(_: bool = Depends(admin_session_dependency)):
    return {"authenticated": True, "expires_in": _ADMIN_SESSION_TTL_SECONDS}


@router.delete("/session")
def admin_logout(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Admin session required.")
    token = authorization[7:].strip()
    existed = delete_admin_session(hashlib.sha256(token.encode()).hexdigest())
    if not existed:
        raise HTTPException(status_code=401, detail="Admin session is invalid or expired.")
    _audit("admin_logout", "success")
    return {"authenticated": False, "message": "Admin session ended."}


@router.get("/status")
def admin_status(_: bool = Depends(admin_session_dependency)):
    """Return only user-facing operational readiness; keep provider and storage configuration private."""
    market = feed.status()
    memory = storage_status()
    nse_lots = get_latest_nse_lot_status()
    ai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {
        "authenticated": True,
        "product_mode": "INFORMATION_ONLY",
        "services": {
            "market_data": "available" if market.get("connected") else "unavailable",
            "market_data_freshness": "fresh" if market.get("fresh") else "check_required",
            "ai_research": "configured_unverified" if ai_configured else "limited_mode",
            "saved_research": "available" if memory.get("persistent_store_connected") else "local_or_limited",
            "nse_lot_sizes": nse_lots["status"],
        },
        "secret_values_exposed": False,
        "management_policy": "Sensitive service configuration is managed server-side.",
    }



@router.post("/market-data/refresh")
def admin_refresh_market_data(_: bool = Depends(require_admin)):
    """Refresh provider snapshot from an authenticated admin request."""
    try:
        rows = feed.snapshot()
    except Exception as exc:
        _audit("market_data_refresh", "failed", {"error_type": type(exc).__name__})
        raise HTTPException(status_code=503, detail="Market data refresh failed. Check provider status and server logs.")
    _audit("market_data_refresh", "success", {"symbols_returned": len(rows)})
    return {"status": feed.status(), "market": rows, "product_mode": "INFORMATION_ONLY"}



@router.post("/learning/ingest")
def admin_learning_ingest(_: bool = Depends(require_admin)):
    """Run an authenticated manual RSS archive ingestion; never generates trade actions."""
    try:
        result = ingest_daily_news()
    except Exception as exc:
        _audit("learning_ingest", "failed", {"error_type": type(exc).__name__})
        raise HTTPException(status_code=503, detail="Learning ingestion failed. Check feed availability and server logs.")
    _audit("learning_ingest", "success", {"items_seen": result.get("items_seen", 0), "new_items": result.get("new_items", 0), "duplicates": result.get("duplicates", 0)})
    return {"status": "completed", "result": result, "product_mode": "INFORMATION_ONLY"}



@router.get("/nse-lot-sizes")
def admin_nse_lot_status(_: bool = Depends(require_admin)):
    """Show dated NSE lot ingestion state and stale-data alert without exposing secrets."""
    return get_latest_nse_lot_status()


@router.post("/nse-lot-sizes/refresh")
def admin_refresh_nse_lot_sizes(_: bool = Depends(require_admin)):
    """Manually refresh, validate and persist the official NSE permitted-lot CSV."""
    result = refresh_nse_lot_sizes(force_refresh=True)
    _audit("nse_lot_refresh", result.get("status", "unknown"), {
        "alert": result.get("alert"),
        "error_type": result.get("error_type"),
    })
    if result.get("status") != "refreshed":
        raise HTTPException(status_code=503, detail=result.get("message", "NSE lot report refresh failed"))
    return {"report_status": get_latest_nse_lot_status(), "refresh": result.get("snapshot", {})}


@router.get("/activity")
def admin_activity(limit: int = 50, _: bool = Depends(require_admin)):
    """Return recent admin operation audit entries; never includes credentials."""
    bounded_limit = max(1, min(int(limit), 100))
    return {"records": recent_records("admin_audit", bounded_limit),
            "limit": bounded_limit, "product_mode": "INFORMATION_ONLY"}



@router.get("/agent-health")
def admin_agent_health(_: bool = Depends(require_admin)):
    """Return a minimal operational summary without provider, model, key or storage details."""
    market = feed.status()
    memory = storage_status()
    ai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    checks = {
        "market_data": {
            "ok": bool(market.get("connected")) and bool(market.get("fresh")),
            "state": "available" if market.get("connected") and market.get("fresh") else "needs_attention",
        },
        "ai_research": {
            "ok": ai_configured,
            "state": "configured_unverified" if ai_configured else "limited_mode",
        },
        "saved_research": {
            "ok": bool(memory.get("persistent_store_connected")),
            "state": "available" if memory.get("persistent_store_connected") else "limited_mode",
        },
        "nse_lot_sizes": {
            "ok": not nse_lots.get("stale", True),
            "state": nse_lots.get("status", "unavailable"),
            "alert": nse_lots.get("alert"),
            "retrieved_at": nse_lots.get("retrieved_at"),
        },
    }
    return {
        "mode": "INFORMATION_ONLY",
        "overall_state": "operational" if all(x["ok"] for x in checks.values()) else "needs_attention",
        "checks": checks,
        "limitations": [
            "AI configuration presence does not verify a successful AI request.",
            "Market data may be unofficial, delayed or unavailable.",
            "Local fallback storage may not persist on ephemeral hosting.",
            "No broker connection or trade execution is available.",
        ],
    }



@router.get("/nse-lot-sizes")
def admin_nse_lot_status(_: bool = Depends(require_admin)):
    """Show only the operational freshness state of the official NSE lot report."""
    from .nse_lot_sizes import nse_lot_report_status
    result = nse_lot_report_status()
    if result["stale_alert"]:
        _audit("nse_lot_report_stale_alert", "warning", {
            "retrieved_at": result.get("retrieved_at"),
            "age_seconds": result.get("age_seconds"),
        })
    return result


@router.post("/nse-lot-sizes/refresh")
def admin_refresh_nse_lot_report(_: bool = Depends(require_admin)):
    """Manually refresh and durably archive the official NSE permitted-lot CSV."""
    from .nse_lot_sizes import refresh_nse_lot_report, nse_lot_report_status
    try:
        result = refresh_nse_lot_report()
    except Exception as exc:
        _audit("nse_lot_report_refresh", "failed", {"error_type": type(exc).__name__})
        raise HTTPException(status_code=503, detail="NSE lot report refresh failed. Derivative sizing remains blocked until a fresh report is available.")
    _audit("nse_lot_report_refresh", "success", {
        "retrieved_at": result.get("retrieved_at"),
        "symbol_count": result.get("symbol_count"),
        "contract_lot_count": result.get("contract_lot_count"),
        "sha256": result.get("sha256"),
    })
    return {"refresh": result, "report_status": nse_lot_report_status()}
