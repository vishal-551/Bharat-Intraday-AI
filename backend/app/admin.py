"""Small, server-side protected admin status API.

Credentials are configured only as Render secrets. No secret values are returned.
"""
import hmac
import os
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from .market_provider import feed
from .learning_memory import ingest_daily_news, storage_status

router = APIRouter(prefix="/api/admin", tags=["admin"])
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
        raise HTTPException(status_code=503, detail=f"Market data refresh failed: {str(exc)[:180]}")
    return {"status": feed.status(), "market": rows, "product_mode": "INFORMATION_ONLY"}



@router.post("/learning/ingest")
def admin_learning_ingest(_: bool = Depends(require_admin)):
    """Run an authenticated manual RSS archive ingestion; never generates trade actions."""
    try:
        result = ingest_daily_news()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Learning ingestion failed: {str(exc)[:180]}")
    return {"status": "completed", "result": result, "product_mode": "INFORMATION_ONLY"}
