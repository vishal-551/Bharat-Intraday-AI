"""Small, server-side protected admin status API.

Credentials are configured only as Render secrets. No secret values are returned.
"""
import hmac
import os
from fastapi import APIRouter, Depends, HTTPException, status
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


def require_admin(credentials: HTTPBasicCredentials | None = Depends(security)):
    username = os.getenv("ADMIN_USERNAME", "")
    password = os.getenv("ADMIN_PASSWORD", "")
    if not username or not password:
        raise HTTPException(status_code=503, detail="Admin login is not configured on the server.")
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
            headers={"WWW-Authenticate": "Basic"},
        )
    valid_user = hmac.compare_digest(credentials.username.encode(), username.encode())
    valid_pass = hmac.compare_digest(credentials.password.encode(), password.encode())
    if not (valid_user and valid_pass):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin credentials.",
            headers={"WWW-Authenticate": "Basic"},
        )
    return True


@router.get("/status")
def admin_status(_: bool = Depends(require_admin)):
    """Return operational metadata only; never returns credentials or secret values."""
    ai_key_present = bool(os.getenv("OPENAI_API_KEY", "").strip())
    market = feed.status()
    memory = storage_status()
    return {
        "authenticated": True,
        "product_mode": "INFORMATION_ONLY",
        "market_data": market,
        "ai": {
            "provider": "OpenAI Responses API" if ai_key_present else "not_configured",
            "model": os.getenv("OPENAI_MODEL", "gpt-6-luna"),
            "api_key_present": ai_key_present,
            "secret_values_exposed": False,
        },
        "memory": memory,
        "admin_security": "HTTP Basic; configure HTTPS and strong Render secrets",
        "management_policy": "Secrets are managed in Render environment settings, never through public frontend forms.",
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
    """Summarise operational dependencies without exposing credentials or claiming untested services work."""
    market = feed.status()
    memory = storage_status()
    ai_key_present = bool(os.getenv("OPENAI_API_KEY", "").strip())
    checks = {
        "backend": {"ok": True, "state": "responding"},
        "market_data": {
            "ok": bool(market.get("connected")) and bool(market.get("fresh")),
            "state": ("stale_data" if market.get("connected") and not market.get("fresh") else market.get("state", "unknown")),
            "provider": market.get("active_provider", "unknown"),
            "fresh": bool(market.get("fresh")),
        },
        "ai_configuration": {
            "ok": False,
            "state": "configured_unverified" if ai_key_present else "not_configured",
            "key_present": ai_key_present,
            "connection_verified": False,
        },
        "persistent_memory": {
            "ok": bool(memory.get("persistent_store_connected")),
            "state": memory.get("storage", "unknown"),
        },
    }
    return {
        "agent": "Bharat Intraday AI",
        "mode": "INFORMATION_ONLY",
        "overall_state": "operational_with_warnings" if all(x["ok"] for x in checks.values()) else "degraded_or_setup_required",
        "checks": checks,
        "limitations": [
            "AI key presence does not verify a successful OpenAI API request.",
            "Market data may be unofficial, delayed or unavailable.",
            "Local SQLite fallback may not persist on ephemeral hosting.",
            "No broker connection or trade execution is available.",
        ],
    }
