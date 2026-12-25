"""Small, server-side protected admin status API.

Credentials are configured only as Render secrets. No secret values are returned.
"""
import hmac
import os
import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from .market_provider import feed
from .learning_memory import ingest_daily_news, recent_records, save_record, storage_status

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _audit(action: str, outcome: str, details: dict | None = None):
    """Persist a minimal admin activity record without credentials or secret values."""
    try:
        save_record("admin_audit", {"action": action, "outcome": outcome, "details": details or {}})
    except Exception:
        # Audit storage failure must not leak secrets or break the operational response.
        pass
security = HTTPBasic(auto_error=False)
_attempt_lock = Lock()
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)
_BLOCK_WINDOW_SECONDS = 300
_BLOCK_AFTER_FAILURES = 5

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

def require_admin(credentials: HTTPBasicCredentials | None = Depends(security), request: Request | None = None):
    username = os.getenv("ADMIN_USERNAME", "")
    password = os.getenv("ADMIN_PASSWORD", "")
    if not username or not password:
        raise HTTPException(status_code=503, detail="Admin login is not configured on the server.")
    client_key = request.client.host if request and request.client else "unknown-client"
    _check_admin_attempt(client_key)
    if credentials is None:
        _record_admin_failure(client_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
            headers={"WWW-Authenticate": "Basic"},
        )
    valid_user = hmac.compare_digest(credentials.username.encode(), username.encode())
    valid_pass = hmac.compare_digest(credentials.password.encode(), password.encode())
    if not (valid_user and valid_pass):
        _record_admin_failure(client_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin credentials.",
            headers={"WWW-Authenticate": "Basic"},
        )
    _clear_admin_failures(client_key)
    return True


@router.get("/status")
def admin_status(_: bool = Depends(require_admin)):
    """Return only user-facing operational readiness; keep provider and storage configuration private."""
    market = feed.status()
    memory = storage_status()
    ai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {
        "authenticated": True,
        "product_mode": "INFORMATION_ONLY",
        "services": {
            "market_data": "available" if market.get("connected") else "unavailable",
            "market_data_freshness": "fresh" if market.get("fresh") else "check_required",
            "ai_research": "configured_unverified" if ai_configured else "limited_mode",
            "saved_research": "available" if memory.get("persistent_store_connected") else "local_or_limited",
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
