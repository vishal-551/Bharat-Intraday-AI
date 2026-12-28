from datetime import datetime
from collections import defaultdict, deque
from threading import Lock
import time
import os
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException, Query, Depends, Header
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .strategy import build_signal
from .risk import position_size, aggregate_portfolio_risk
from .india_risk import evaluate_india_trade_proposal
from .india_budget import calculate_india_budget
from .nse_lot_sizes import get_current_nse_lot_size
from .backtesting import run_backtest, run_walk_forward, compare_strategies, parameter_sensitivity, monte_carlo_trade_sequences
from .research import get_briefing
from .knowledge import library, psychology
from .market_provider import feed
from .ai_assistant import ask, knowledge_context
import pandas as pd

from .admin import router as admin_router, require_admin

APP_ENV = os.getenv("APP_ENV", "production").strip().lower()
app=FastAPI(
    title="Bharat Intraday AI",
    version="1.0.0",
    description="Indian market information and research assistant. No trade execution.",
    docs_url="/docs" if APP_ENV != "production" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if APP_ENV != "production" else None,
)
app.include_router(admin_router)

# Per-process abuse throttling for public credential endpoints. For multi-instance
# deployments, enforce the same or stricter limits at the edge/API gateway.
_auth_limit_lock = Lock()
_auth_attempts = defaultdict(deque)
_AUTH_WINDOW_SECONDS = 60
_AUTH_MAX_REQUESTS = 8

@app.middleware("http")
async def throttle_auth_endpoints(request, call_next):
    if request.url.path in {"/api/account/login", "/api/account/register"}:
        client_key = request.client.host if request.client else "unknown-client"
        now = time.monotonic()
        with _auth_limit_lock:
            attempts = _auth_attempts[client_key]
            while attempts and now - attempts[0] > _AUTH_WINDOW_SECONDS:
                attempts.popleft()
            if len(attempts) >= _AUTH_MAX_REQUESTS:
                from fastapi.responses import JSONResponse
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many authentication requests. Try again in one minute."},
                    headers={"Retry-After": "60", "Cache-Control": "no-store"},
                )
            attempts.append(now)
    return await call_next(request)

@app.get("/", include_in_schema=False)
def app_home():
    """Send browser visitors from the API host to the actual frontend."""
    return RedirectResponse("https://vishal-551.github.io/Bharat-Intraday-AI/", status_code=307)
allowed_origins=[x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:5173,http://127.0.0.1:5173,https://vishal-551.github.io").split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=allowed_origins,allow_credentials=False,allow_methods=["GET","POST","PUT","DELETE"],allow_headers=["Content-Type","Authorization"])

@app.middleware("http")
async def add_security_headers(request, call_next):
    """Apply baseline browser security headers to API responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if request.url.path.startswith(("/api/admin", "/api/account")):
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

class AccountRegister(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=12,max_length=128)

class AccountLogin(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=1,max_length=128)

class WorkspaceInput(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    payload: dict = Field(default_factory=dict)

def current_user(authorization: str | None = Header(default=None)):
    from .user_accounts import verify_token
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401,"Sign in to access your private workspace")
    try: return verify_token(authorization[7:].strip())
    except RuntimeError as exc: raise HTTPException(503,str(exc))
    except ValueError as exc: raise HTTPException(401,str(exc))

@app.post("/api/account/register")
def account_register(payload: AccountRegister):
    from .user_accounts import register,issue_token
    try:
        issue_token({"id":"configuration-check","email":"configuration-check"})
        user=register(payload.email,payload.password)
        token=issue_token(user)
        return {"user":user,"access_token":token,"token_type":"bearer","expires_in":43200}
    except ValueError as exc: raise HTTPException(422,str(exc))
    except RuntimeError as exc: raise HTTPException(503,str(exc))

@app.post("/api/account/login")
def account_login(payload: AccountLogin):
    from .user_accounts import authenticate,issue_token
    try: user=authenticate(payload.email,payload.password)
    except RuntimeError as exc: raise HTTPException(503,str(exc))
    if not user: raise HTTPException(401,"Email or password is incorrect")
    try: token=issue_token(user)
    except RuntimeError as exc: raise HTTPException(503,str(exc))
    return {"user":user,"access_token":token,"token_type":"bearer","expires_in":43200}

@app.get("/api/account/me")
def account_me(user:dict=Depends(current_user)):
    return {"user":user,"plan":"free","product_mode":"INFORMATION_ONLY"}

@app.get("/api/account/workspaces")
def account_workspaces(user:dict=Depends(current_user)):
    from .user_accounts import list_workspaces
    return {"workspaces":list_workspaces(user["id"]),"limit":50}

@app.post("/api/account/workspaces")
def account_save_workspace(payload:WorkspaceInput,user:dict=Depends(current_user)):
    from .user_accounts import save_workspace
    try: return save_workspace(user["id"],payload.name,payload.payload)
    except ValueError as exc: raise HTTPException(422,str(exc))
    except RuntimeError as exc: raise HTTPException(503,"Workspace storage unavailable")

class ChartPreferencesInput(BaseModel):
    payload: dict = Field(default_factory=dict)

@app.get("/api/account/chart-preferences")
def account_chart_preferences(user:dict=Depends(current_user)):
    from .user_accounts import get_chart_preferences
    try: return {"preferences":get_chart_preferences(user["id"])}
    except RuntimeError as exc: raise HTTPException(503,"Chart preference storage unavailable")

@app.put("/api/account/chart-preferences")
def account_save_chart_preferences(payload:ChartPreferencesInput,user:dict=Depends(current_user)):
    from .user_accounts import save_chart_preferences
    try: return save_chart_preferences(user["id"],payload.payload)
    except ValueError as exc: raise HTTPException(422,str(exc))
    except RuntimeError as exc: raise HTTPException(503,"Chart preference storage unavailable")

class Question(BaseModel):
    question:str=Field(min_length=2,max_length=2000)
@app.get("/api/health")
def health():
    return {"status":"ok","product_mode":"INFORMATION_ONLY","timezone":"Asia/Kolkata","market_data":"FREE_UNOFFICIAL"}
@app.get("/api/market-data/status")
def market_data_status(): return feed.status()
@app.get("/api/market-data/agent")
def market_data_agent_report():
    """Expose data-source health and freshness without claiming exchange-grade real-time data."""
    return feed.data_agent_report()
@app.post("/api/market-data/refresh", dependencies=[Depends(require_admin)])
def refresh_market_data():
    rows=feed.snapshot()
    return {"status":feed.status(),"market":rows}
@app.get("/api/market")
def market():
    rows=feed.snapshot()
    return {"data_status":"FREE_YAHOO_UNVERIFIED" if any(x["price"] is not None for x in rows) else "DATA_UNAVAILABLE","timestamp":datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),"indices":rows,"warning":"Unofficial third-party data may be delayed, incomplete or unavailable."}
@app.get("/api/watchlist")
def watchlist(): return {"symbols":list(feed.status()["symbols"])}
@app.get("/api/candles/{symbol}")
def candles(symbol:str,timeframe:str=Query(default="5m",pattern="^(1m|2m|5m|15m|30m|60m)$"),period:str=Query(default="1d",pattern="^(1d|5d|1mo|3mo|ytd|1y|5y|10y|max)$")):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try:
        # Preserve the selected intraday timeframe. Yahoo's free history windows
        # vary by interval, so cap lookback instead of silently returning daily bars.
        max_period_by_interval = {
            "1m": "7d", "2m": "60d", "5m": "60d",
            "15m": "60d", "30m": "60d", "60m": "730d",
        }
        period_rank = {
            "1d": 1, "5d": 5, "7d": 7, "1mo": 30, "3mo": 90,
            "ytd": 365, "1y": 365, "60d": 60, "730d": 730,
            "5y": 1825, "10y": 3650, "max": 9999,
        }
        max_period = max_period_by_interval[timeframe]
        selected_period = period if period_rank.get(period, 9999) <= period_rank[max_period] else max_period
        bars=feed.history(key,timeframe,period=selected_period)
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))
    return {"symbol":key,"interval":timeframe,"range":period,"data_status":"FREE_YAHOO_UNVERIFIED","candles":bars,"warning":"Unofficial source; verify timestamp and quote independently."}
@app.get("/api/analysis/{symbol}")
def analysis(symbol:str,timeframe:str=Query(default="5m",pattern="^(5m|15m|60m)$")):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try: bars=feed.history(key,timeframe)
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))
    if len(bars)<25: raise HTTPException(503,"Not enough provider candles")
    result=build_signal(key,pd.DataFrame(bars),timeframe)
    result["data_status"]="FREE_YAHOO_UNVERIFIED"
    result["warning"]="Research observation only. Free data is unofficial and may be delayed."
    return result
@app.get("/api/analysis/{symbol}/multi-timeframe")
def multi_timeframe_analysis(symbol: str):
    """Compare independent 5m, 15m and 60m observations; never emits a trade instruction."""
    key = symbol.upper()
    if key not in feed.status()["symbols"]:
        raise HTTPException(404, "Symbol not in watchlist")
    frames = {}
    for interval in ("5m", "15m", "60m"):
        try:
            bars = feed.history(key, interval)
            if len(bars) < 25:
                raise RuntimeError("Not enough candles")
            frames[interval] = build_signal(key, pd.DataFrame(bars), interval)
        except (RuntimeError, ValueError) as exc:
            frames[interval] = {"status": "unavailable", "reason": str(exc)[:180]}
    available = [v for v in frames.values() if v.get("classification")]
    classes = [v["classification"] for v in available]
    aligned = len(available) == 3 and len(set(classes)) == 1
    return {
        "symbol": key,
        "timeframes": frames,
        "alignment": "same_observation_across_all_timeframes" if aligned else "mixed_or_incomplete_timeframe_observations",
        "available_timeframes": len(available),
        "methodology": "Each timeframe is calculated independently from provider candles. Agreement is descriptive, not predictive and not a trade signal.",
        "data_status": "FREE_YAHOO_UNVERIFIED",
        "warning": "Unofficial third-party data may be delayed, incomplete or unavailable. Verify timestamps and quotes independently."
    }

@app.get("/api/backtest/{symbol}")
def historical_backtest(symbol: str,
    timeframe: str = Query(default="5m", pattern="^(5m|15m|60m)$"),
    side: str = Query(default="long_only", pattern="^(long_only|long_short)$"),
    initial_capital: float = Query(default=100000, gt=0, le=100000000),
    quantity: int = Query(default=1, ge=1, le=100000),
    slippage_bps: float = Query(default=5, ge=0, le=500),
    fee_per_order: float = Query(default=20, ge=0, le=100000),
    strategy: str = Query(default="ema_crossover", pattern="^(ema_crossover|rsi_reversion|indicator_confluence)$")):
    """Historical strategy baseline simulation; never an instruction to trade."""
    key = symbol.upper()
    if key not in feed.status()["symbols"]:
        raise HTTPException(404, "Symbol not in watchlist")
    try:
        bars = feed.history(key, timeframe)
        result = run_backtest(pd.DataFrame(bars), initial_capital=initial_capital,
            quantity=quantity, side=side, slippage_bps=slippage_bps,
            fee_per_order=fee_per_order, strategy=strategy)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc))
    return {"symbol": key, "timeframe": timeframe,
        "data_status": "FREE_YAHOO_UNVERIFIED",
        "historical_candles": len(bars), "warning": "Research simulation only; no forecast or trade execution.",
        **result}


@app.get("/api/backtest/{symbol}/walk-forward")
def walk_forward_backtest(symbol: str,
    timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$"),
    train_fraction: float = Query(default=0.7, ge=0.5, le=0.85),
    side: str = Query(default="long_only", pattern="^(long_only|long_short)$"),
    initial_capital: float = Query(default=100000, gt=0, le=100000000),
    quantity: int = Query(default=1, ge=1, le=100000),
    slippage_bps: float = Query(default=5, ge=0, le=500),
    fee_per_order: float = Query(default=20, ge=0, le=100000),
    strategy: str = Query(default="ema_crossover", pattern="^(ema_crossover|rsi_reversion|indicator_confluence)$")):
    """Chronological out-of-sample research evaluation; no execution."""
    key = symbol.upper()
    if key not in feed.status()["symbols"]:
        raise HTTPException(404, "Symbol not in watchlist")
    try:
        bars = feed.history(key, timeframe)
        result = run_walk_forward(pd.DataFrame(bars), train_fraction=train_fraction,
            initial_capital=initial_capital, quantity=quantity, side=side,
            slippage_bps=slippage_bps, fee_per_order=fee_per_order, strategy=strategy)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc))
    return {"symbol": key, "timeframe": timeframe, "data_status": "FREE_YAHOO_UNVERIFIED",
            "historical_candles": len(bars), **result}

@app.get("/api/backtest/{symbol}/compare")
def compare_backtest_strategies(symbol: str,
    timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$"),
    side: str = Query(default="long_only", pattern="^(long_only|long_short)$"),
    initial_capital: float = Query(default=100000, gt=0, le=100000000),
    quantity: int = Query(default=1, ge=1, le=100000),
    slippage_bps: float = Query(default=5, ge=0, le=500),
    fee_per_order: float = Query(default=20, ge=0, le=100000)):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try:
        bars=feed.history(key,timeframe)
        return {"symbol":key,"timeframe":timeframe,"historical_candles":len(bars),
            **compare_strategies(pd.DataFrame(bars),initial_capital=initial_capital,quantity=quantity,
                side=side,slippage_bps=slippage_bps,fee_per_order=fee_per_order)}
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))


@app.get("/api/backtest/{symbol}/sensitivity")
def backtest_sensitivity(symbol: str,
    timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$"),
    strategy: str = Query(default="indicator_confluence", pattern="^(ema_crossover|rsi_reversion|indicator_confluence)$"),
    initial_capital: float = Query(default=100000, gt=0, le=100000000),
    quantity: int = Query(default=1, ge=1, le=100000),
    side: str = Query(default="long_only", pattern="^(long_only|long_short)$")):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try:
        bars=feed.history(key,timeframe)
        return {"symbol":key,"timeframe":timeframe,"historical_candles":len(bars),
            **parameter_sensitivity(pd.DataFrame(bars),strategy=strategy,initial_capital=initial_capital,
                quantity=quantity,side=side)}
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))


@app.get("/api/backtest/{symbol}/monte-carlo")
def backtest_monte_carlo(symbol: str,
    timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$"),
    strategy: str = Query(default="indicator_confluence", pattern="^(ema_crossover|rsi_reversion|indicator_confluence)$"),
    initial_capital: float = Query(default=100000, gt=0, le=100000000),
    quantity: int = Query(default=1, ge=1, le=100000),
    side: str = Query(default="long_only", pattern="^(long_only|long_short)$"),
    slippage_bps: float = Query(default=5, ge=0, le=500),
    fee_per_order: float = Query(default=20, ge=0, le=100000),
    simulations: int = Query(default=1000, ge=100, le=10000)):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try:
        bars=feed.history(key,timeframe)
        baseline=run_backtest(pd.DataFrame(bars),strategy=strategy,initial_capital=initial_capital,
            quantity=quantity,side=side,slippage_bps=slippage_bps,fee_per_order=fee_per_order)
        if not baseline["trades"]: raise ValueError("No completed simulated trades available for Monte Carlo resampling")
        return {"symbol":key,"timeframe":timeframe,"strategy_id":strategy,
            **monte_carlo_trade_sequences([t["net_pnl"] for t in baseline["trades"]],
                initial_capital=initial_capital,simulations=simulations)}
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))


@app.get("/api/risk/position-size")
def risk_position_size(
    capital: float = Query(gt=0, le=1000000000),
    risk_percent: float = Query(gt=0, le=100),
    entry: float = Query(gt=0),
    stop: float = Query(gt=0),
):
    """Illustrative position sizing from a user-defined risk budget; not a trade recommendation."""
    try:
        result = position_size(capital, risk_percent, entry, stop)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {
        **result,
        "inputs": {"capital": capital, "risk_percent": risk_percent, "entry": entry, "stop": stop},
        "methodology": "Quantity is floored to whole units using capital × risk percentage ÷ absolute entry-stop distance.",
        "warning": "Illustrative calculation only. Excludes fees, slippage, lot sizes, liquidity, gaps, taxes and suitability. Not a trade recommendation."
    }


@app.get("/api/risk/reward")
def risk_reward(
    entry: float = Query(gt=0),
    stop: float = Query(gt=0),
    target: float = Query(gt=0),
    direction: str = Query(default="long", pattern="^(long|short)$"),
):
    """Calculate hypothetical price-distance reward/risk; not a trade recommendation."""
    if direction == "long":
        if not stop < entry < target:
            raise HTTPException(422, "For long calculations, stop must be below entry and target above entry")
        risk_distance = entry - stop
        reward_distance = target - entry
    else:
        if not target < entry < stop:
            raise HTTPException(422, "For short calculations, target must be below entry and stop above entry")
        risk_distance = stop - entry
        reward_distance = entry - target
    ratio = reward_distance / risk_distance
    return {
        "direction": direction,
        "risk_per_unit": round(risk_distance, 4),
        "potential_reward_per_unit": round(reward_distance, 4),
        "reward_risk_ratio": round(ratio, 4),
        "break_even_win_rate_pct_before_costs": round(100 / (1 + ratio), 2),
        "warning": "Hypothetical price-distance arithmetic only. Excludes costs, slippage, gaps and execution uncertainty; not a forecast or trade recommendation."
    }


class PortfolioPosition(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    quantity: int = Field(gt=0, le=10000000)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    direction: str = Field(default="long", pattern="^(long|short)$")


class PortfolioRiskRequest(BaseModel):
    positions: list[PortfolioPosition] = Field(min_length=1, max_length=50)

class IndiaTradeProposal(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    product_type: str = Field(default="CASH", pattern="^(?i:CASH|FUTURES|OPTIONS)$")
    side: str = Field(default="LONG", pattern="^(?i:LONG|SHORT)$")
    quantity: int = Field(gt=0, le=10000000)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    lot_size: int | None = Field(default=None, gt=0, le=1000000)


class IndiaRiskAccount(BaseModel):
    capital: float = Field(gt=0, le=1000000000)
    realized_daily_loss: float = Field(default=0, ge=0, le=1000000000)
    open_stop_risk: float = Field(default=0, ge=0, le=1000000000)
    gross_exposure: float = Field(default=0, ge=0, le=1000000000)


class IndiaRiskPolicy(BaseModel):
    max_trade_risk_pct: float = Field(default=1.0, gt=0, le=10)
    max_daily_loss_pct: float = Field(default=2.0, gt=0, le=20)
    max_gross_exposure_pct: float = Field(default=100.0, gt=0, le=500)
    allow_intraday_short: bool = False


class IndiaPreTradeCheckRequest(BaseModel):
    proposal: IndiaTradeProposal
    account: IndiaRiskAccount
    policy: IndiaRiskPolicy = Field(default_factory=IndiaRiskPolicy)
    market_context: dict = Field(default_factory=dict)

class IndiaBudgetRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    product_type: str = Field(default="CASH", pattern="^(?i:CASH|FUTURES|OPTIONS)$")
    side: str = Field(default="LONG", pattern="^(?i:LONG|SHORT)$")
    capital: float = Field(gt=0, le=1000000000)
    risk_percent: float = Field(default=1.0, gt=0, le=10)
    cash_buffer_percent: float = Field(default=20.0, ge=0, lt=100)
    max_position_exposure_percent: float = Field(default=25.0, gt=0, le=500)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    existing_gross_exposure: float = Field(default=0, ge=0, le=1000000000)
    realized_daily_loss: float = Field(default=0, ge=0, le=1000000000)
    open_stop_risk: float = Field(default=0, ge=0, le=1000000000)
    lot_size: int | None = Field(default=None, gt=0, le=1000000)
    expiry: str | None = Field(default=None, min_length=3, max_length=12)
    lot_size_as_of: str | None = None
    lot_size_source: str | None = None
    data_fresh: bool = False
    source_verified: bool = False
    market_session: str = "UNKNOWN"
    allow_intraday_short: bool = False
    max_daily_loss_percent: float = Field(default=2.0, gt=0, le=20)


@app.get("/api/risk/india/nse-lots/status")
def india_nse_lot_status():
    """Safe operational status and stale-data alert; no backend secrets are returned."""
    from .nse_lot_sizes import nse_lot_report_status
    return nse_lot_report_status()


@app.post("/api/admin/nse-lots/refresh", dependencies=[Depends(require_admin)])
def admin_refresh_india_nse_lots():
    """Admin-only manual refresh of the official NSE permitted-lot report."""
    from .nse_lot_sizes import refresh_nse_lot_report
    try:
        return refresh_nse_lot_report()
    except Exception as exc:
        raise HTTPException(502, "NSE permitted-lot refresh failed; the last verified snapshot, if any, remains available only while fresh.") from exc


@app.post("/api/risk/india/budget")
def india_budget_manager(payload: IndiaBudgetRequest):
    """Build INR position budget, resolve live NSE lots for F&O, then run Risk Guardian."""
    lot_size = payload.lot_size
    lot_size_as_of = payload.lot_size_as_of
    lot_size_source = payload.lot_size_source
    lot_lookup = None
    if payload.product_type.upper() in {"FUTURES", "OPTIONS"}:
        if not payload.expiry:
            lot_size = None
            lot_size_as_of = None
            lot_size_source = None
        else:
            try:
                lot_lookup = get_current_nse_lot_size(payload.symbol, payload.expiry)
                lot_size = lot_lookup["lot_size"]
                lot_size_as_of = lot_lookup["retrieved_at"][:10]
                lot_size_source = "NSE_PERMITTED_LOT_SIZE_REPORT"
            except (RuntimeError, ValueError) as exc:
                lot_size = None
                lot_size_as_of = None
                lot_size_source = None
                lot_lookup = {"status": "unavailable", "reason": str(exc)}
    try:
        budget = calculate_india_budget(
            capital=payload.capital,
            risk_percent=payload.risk_percent,
            cash_buffer_percent=payload.cash_buffer_percent,
            max_position_exposure_percent=payload.max_position_exposure_percent,
            entry=payload.entry,
            stop=payload.stop,
            product_type=payload.product_type,
            lot_size=lot_size,
            lot_size_as_of=lot_size_as_of,
            lot_size_source=lot_size_source,
            existing_gross_exposure=payload.existing_gross_exposure,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    if budget["status"] == "BLOCK" or budget["suggested_quantity"] <= 0:
        return {
            "budget": budget,
            "risk_guardian": {
                "verdict": "BLOCK",
                "reasons": budget["blockers"] or ["Budget does not support a whole share/lot."],
                "mode": "RESEARCH_ONLY_NO_ORDER_EXECUTION",
            },
            "overall_status": "BLOCK",
            "nse_lot_lookup": lot_lookup,
        }

    proposal = {
        "symbol": payload.symbol,
        "product_type": payload.product_type,
        "side": payload.side,
        "quantity": budget["suggested_quantity"],
        "entry": payload.entry,
        "stop": payload.stop,
        "lot_size": budget["lot_size"],
    }
    account = {
        "capital": payload.capital,
        "realized_daily_loss": payload.realized_daily_loss,
        "open_stop_risk": payload.open_stop_risk,
        "gross_exposure": payload.existing_gross_exposure,
    }
    policy = {
        "max_trade_risk_pct": payload.risk_percent,
        "max_daily_loss_pct": payload.max_daily_loss_percent,
        "max_gross_exposure_pct": payload.max_position_exposure_percent,
        "allow_intraday_short": payload.allow_intraday_short,
    }
    guardian = evaluate_india_trade_proposal(
        proposal, account, policy,
        {"data_fresh": payload.data_fresh,
         "source_verified": payload.source_verified,
         "market_session": payload.market_session},
    )
    return {
        "budget": budget,
        "risk_guardian": guardian,
        "overall_status": "PASS" if guardian["verdict"] == "PASS" else "BLOCK",
        "nse_lot_lookup": lot_lookup,
        "disclaimer": "Budget arithmetic and Risk Guardian checks are research-only. PASS is not broker approval or an instruction to trade.",
    }


@app.post("/api/risk/india/pre-trade-check")
def india_pre_trade_check(payload: IndiaPreTradeCheckRequest):
    """Deterministic Indian-market risk gate for a hypothetical proposal; never places orders."""
    try:
        result = evaluate_india_trade_proposal(
            payload.proposal.model_dump(),
            payload.account.model_dump(),
            payload.policy.model_dump(),
            payload.market_context,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, str(exc))
    return result


@app.post("/api/risk/portfolio")
def portfolio_risk(payload: PortfolioRiskRequest):
    """Aggregate hypothetical stop risk for user-entered positions; no trade advice."""
    try:
        result = aggregate_portfolio_risk([item.model_dump() for item in payload.positions])
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {
        **result,
        "warning": "Illustrative portfolio arithmetic only. Does not model correlation, gaps, costs, liquidity or execution. Not a trade recommendation."
    }


@app.get("/api/agent/briefing")
def agent_briefing(timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$"), user: dict = Depends(current_user)):
    """One-run research packet combining market, technical, news and journal context."""
    snapshot = market()
    technical = []
    for item in snapshot.get("indices", []):
        symbol = item.get("symbol")
        if not symbol:
            continue
        try:
            bars = feed.history(symbol, timeframe)
            if len(bars) >= 25:
                technical.append(build_signal(symbol, pd.DataFrame(bars), timeframe))
            else:
                technical.append({"symbol": symbol, "status": "insufficient_candles"})
        except (RuntimeError, ValueError) as exc:
            technical.append({"symbol": symbol, "status": "unavailable", "reason": str(exc)[:120]})
    news = get_briefing(None, 30)
    events = [x for x in news.get("items", []) if x.get("potential_market_relevance") == "review_required"]
    return {
        "generated_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "mode": "INFORMATION_ONLY",
        "market_snapshot": snapshot,
        "market_data_status": feed.status(),
        "technical_observations": technical,
        "event_watch": events[:15],
        "news_methodology": news.get("methodology"),
        "journal_insights": learning_insights(200, user_id=user["id"]),
        "memory_status": storage_status(),
        "agent_checklist": [
            "Verify provider timestamps and prices against an authoritative source.",
            "Open original publisher links and confirm event dates and facts.",
            "Compare higher and lower timeframe observations; disagreement is uncertainty, not a signal.",
            "Record a thesis, invalidation evidence and later outcome review.",
            "Apply independently defined risk limits; the agent does not execute trades."
        ],
        "limitations": "This is a research packet, not a forecast or personalised trading recommendation. Free market data and headline categorisation are unverified."
    }

@app.get("/api/agents/catalog")
def specialist_agent_catalog():
    from .agents import AGENT_CATALOG
    return {"agents":AGENT_CATALOG,"count":len(AGENT_CATALOG),"mode":"research_only"}


@app.get("/api/agents/run")
def run_specialist_agent_team(timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$"), symbol: str | None = Query(default=None, max_length=40), user: dict = Depends(current_user)):
    """Run specialist research for the selected chart symbol and Indian index context."""
    from .agents import run_specialist_agents, build_chief_assessment
    snapshot=market()
    symbols=[item.get("symbol") for item in snapshot.get("indices",[]) if item.get("symbol")]
    if symbol:
        requested=symbol.strip().upper()
        if requested not in feed.status()["symbols"]:
            raise HTTPException(404,"Selected chart symbol is not in the supported watchlist")
        symbols.insert(0,requested)
    symbols=list(dict.fromkeys(symbols))
    technical=[]
    for current_symbol in symbols:
        try:
            bars=feed.history(current_symbol,timeframe)
            technical.append(build_signal(current_symbol,pd.DataFrame(bars),timeframe) if len(bars)>=25 else {"symbol":current_symbol,"status":"insufficient_candles"})
        except (RuntimeError,ValueError):
            technical.append({"symbol":current_symbol,"status":"unavailable"})
    news=get_briefing(None,30)
    team=run_specialist_agents(market=snapshot,technical=technical,news=news,
        journal_insights=learning_insights(200, user_id=user["id"]),data_status=feed.status())
    team["chief_agent"]=build_chief_assessment(team)
    team["requested_symbol"]=symbol.strip().upper() if symbol else None
    team["research_timeframe"]=timeframe
    return team


@app.get("/api/market-agent/{symbol}")
def market_agent_output(symbol: str, timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$")):
    """Public chart-scoped synthesis; excludes private journal/workspace data."""
    from .agents import run_specialist_agents, build_chief_assessment
    key = symbol.strip().upper()
    if key not in feed.status()["symbols"]:
        raise HTTPException(404, "Selected instrument is not supported")
    try:
        bars = feed.history(key, timeframe)
        if len(bars) < 25:
            raise HTTPException(503, "Insufficient candles for a reliable research summary")
        technical = [build_signal(key, pd.DataFrame(bars), timeframe)]
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc))
    snapshot = market()
    news = get_briefing(None, 30)
    status = feed.data_agent_report()
    team = run_specialist_agents(market=snapshot, technical=technical, news=news,
        journal_insights={}, data_status=status)
    team["multi_timeframe"] = {}
    for interval in ("5m", "15m", "60m"):
        try:
            frame = feed.history(key, interval)
            team["multi_timeframe"][interval] = build_signal(key, pd.DataFrame(frame), interval) if len(frame) >= 25 else {"status":"insufficient_candles"}
        except (RuntimeError, ValueError):
            team["multi_timeframe"][interval] = {"status":"unavailable"}
    team["chief_agent"] = build_chief_assessment(team)
    team["requested_symbol"] = key
    team["research_timeframe"] = timeframe
    # Curated book notes and official free learning resources are server-side research context.
    # Research output remains useful when the optional learning store is offline.
    # Never write to SQLite here: configured MongoDB failures stay fail-closed.
    try:
        learned_resources = recent_records("learning_resource", 30)
        memory_state = {"available": True, "storage": "persistent_store"}
        catalog_resources = [row.get("payload", {}) for row in learned_resources]
    except RuntimeError as exc:
        learned_resources = []
        catalog_resources = []
        memory_state = {
            "available": False,
            "storage": "unavailable",
            "reason": "Persistent research memory is temporarily unavailable.",
            "error_type": type(exc).__name__,
            "writes_disabled": True,
        }
    team["learning_context"] = {"books": library()["books"], "open_resources": library()["open_resources"], "psychology": psychology()["biases"], "recently_discovered_catalog_resources": catalog_resources, "persistent_memory": memory_state}
    team["knowledge_notice"] = "Metadata and original study notes only; no copyrighted book chapters are copied. Research memory is optional for this read-only report; durable writes remain disabled while MongoDB is unavailable."
    return team


@app.get("/api/research/briefing")
def research_briefing(q:str|None=None,limit:int=25): return get_briefing(q,limit)
@app.get("/api/knowledge/library")
def knowledge_library(): return library()
@app.get("/api/knowledge/psychology")
def knowledge_psychology(): return psychology()
@app.get("/api/assistant/status")
def assistant_status():
    configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {"provider": "OpenAI Responses API" if configured else "not_configured",
            "model": os.getenv("OPENAI_MODEL", "gpt-6-luna"),
            "api_key_present": configured, "connection_verified": False,
            "configuration_note": "Key presence is not proof of API connectivity; use an assistant request to verify."}

@app.get("/api/system/readiness", dependencies=[Depends(require_admin)])
def system_readiness():
    """Return an admin-only, user-friendly readiness summary without raw configuration details."""
    ai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    memory = storage_status()
    market_status = feed.status()
    checks = {
        "core_service": {"ok": True, "status": "Available"},
        "ai_research": {"ok": ai_configured, "status": "Available" if ai_configured else "Limited mode"},
        "saved_research": {"ok": bool(memory.get("persistent_store_connected")),
            "status": "Available" if memory.get("persistent_store_connected") else "Limited persistence"},
        "market_data": {"ok": bool(market_status.get("connected")) and bool(market_status.get("fresh")),
            "status": "Available" if market_status.get("connected") and market_status.get("fresh") else "Needs attention"},
    }
    return {
        "generated_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "product_mode": "INFORMATION_ONLY",
        "ready": all(item["ok"] for item in checks.values()),
        "checks": checks,
        "note": "Service status only. Credentials, provider configuration and database details are managed server-side.",
    }

@app.post("/api/assistant/ask")
def assistant_ask(payload:Question, user: dict = Depends(current_user)):
    news=get_briefing(None,12)
    technical=[]
    for symbol in feed.status()["symbols"]:
        try:
            bars=feed.history(symbol,"15m")
            if len(bars)>=25:
                technical.append(build_signal(symbol,pd.DataFrame(bars),"15m"))
        except (RuntimeError,ValueError):
            technical.append({"symbol":symbol,"status":"unavailable"})
    context={"market":market(),"technical_observations":technical,"recent_news":news,"knowledge":knowledge_context(),"long_term_memory":recent_records(limit=30,user_id=user["id"]),"journal_insights":learning_insights(200,user_id=user["id"]),"sources":[{"name":"SEBI investor education","url":"https://investor.sebi.gov.in/iematerial.html"},{"name":"NSE","url":"https://www.nseindia.com/"}]+[{"name":x["title"],"url":x["url"]} for x in news.get("items",[])[:12]]}
    try: return ask(payload.question,context)
    except RuntimeError as exc: raise HTTPException(502,str(exc))

from .learning_memory import save_record, recent_records, ingest_daily_news, learning_insights, storage_status

class JournalEntry(BaseModel):
    category: str = Field(default="analysis", min_length=2, max_length=40)
    symbol: str | None = Field(default=None, max_length=40)
    timeframe: str | None = Field(default=None, max_length=10)
    thesis: str = Field(min_length=3, max_length=4000)
    evidence: str | None = Field(default=None, max_length=4000)
    outcome_review: str | None = Field(default=None, max_length=4000)
    emotion_tags: list[str] = Field(default_factory=list, max_length=20)

@app.post("/api/learning/journal")
def add_learning_journal(entry: JournalEntry, user: dict = Depends(current_user)):
    """Save user-submitted research notes and later outcome reviews; no trade execution."""
    result = save_record("journal", entry.model_dump(), user_id=user["id"])
    return {"status": "saved", **result}

@app.get("/api/learning/memory")
def learning_memory(kind: str | None = None, limit: int = Query(default=50, ge=1, le=200), user: dict = Depends(current_user)):
    return {**storage_status(),
            "records": recent_records(kind, limit, user_id=user["id"]),
            "notice": "SQLite on ephemeral hosting is not durable. Configure MongoDB Atlas for persistent hosted memory."}

@app.post("/api/learning/ingest", dependencies=[Depends(require_admin)])
def learning_ingest():
    """Manual ingestion endpoint; scheduled ingestion runs via Render Cron."""
    return ingest_daily_news()

@app.get("/api/learning/status")
def learning_status():
    return {**storage_status(),
            "daily_news_ingestion": "scheduled by Render Cron when deployed",
            "learning_scope": ["source-linked news archive", "user journal notes", "later outcome reviews"],
            "limitations": "The system archives and retrieves evidence; it does not autonomously retrain its language model."}


@app.get("/api/research/daily-briefing")
def daily_news_briefing(limit: int = Query(default=30, ge=1, le=50)):
    """Return the latest persisted public-news archive and ingestion run summary."""
    runs = recent_records("daily_learning_run", 1)
    ai_runs = recent_records("daily_ai_briefing", 1)
    news = recent_records("news", limit)
    latest_ai = ai_runs[0].get("payload", {}) if ai_runs else {}
    intelligence = latest_ai.get("intelligence", {})
    return {
        "latest_ingestion": runs[0]["payload"] if runs else None,
        "ai_briefing": intelligence or None,
        "generated_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "items": news,
        "items_count": len(news),
        "status": "available" if news else "not_ingested_yet",
        "ai_status": intelligence.get("status", "not_generated"),
        "notice": "AI event impact is conditional research analysis of RSS headlines, not independently verified facts, a price forecast or a trade instruction. Open publisher links to verify."
    }
@app.get("/api/learning/insights")
def learning_insight_report(user: dict = Depends(current_user)):
    return learning_insights(500, user_id=user["id"])

@app.get("/api/briefing/session")
def session_briefing(phase: str = Query(default="pre_market", pattern="^(pre_market|intraday|closing)$"), user: dict = Depends(current_user)):
    """Session-aware research briefing templates; informational only."""
    packet = agent_briefing("15m", user)
    templates = {
        "pre_market": ("Pre-market preparation", [
            "Review overnight global context and verified scheduled events.",
            "Check prior-session levels and provider timestamps.",
            "Write scenarios and invalidation evidence before the session.",
            "Define personal risk limits independently; no trade instruction is generated."]),
        "intraday": ("Intraday monitoring", [
            "Compare 5m, 15m and 60m observations; disagreement means uncertainty.",
            "Check whether the latest candle timestamp is current for the session.",
            "Re-check original sources for developing news and official announcements.",
            "Journal thesis changes and reasons; do not react to headline tone alone."]),
        "closing": ("Closing review", [
            "Record the session's observed trend, volatility and key levels.",
            "Review which pre-written scenarios were invalidated.",
            "Complete outcome reviews and self-reported emotion tags.",
            "Do not treat one session's result as proof of strategy edge."])
    }
    title, checklist = templates[phase]
    return {**packet, "session_phase": phase, "session_title": title, "session_checklist": checklist}



class PaperOrderInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: int = Field(ge=1, le=1000000)
    price: float = Field(gt=0, le=100000000)
    stop: float | None = Field(default=None, gt=0)
    target: float | None = Field(default=None, gt=0)
    reason: str = Field(default="Manual", max_length=40)


class PaperLegacyImport(BaseModel):
    cash: float = Field(gt=0, le=1000000000)
    orders: list[dict] = Field(default_factory=list, max_length=5000)


@app.get("/api/paper/portfolio")
def paper_portfolio(user: dict = Depends(current_user)):
    from .paper_trading import get_state
    try:
        state = get_state(user["id"])
        return {"cash": state["cash"], "orders": state["orders"],
                "ledger": state["ledger"], "version": state["version"],
                "currency": "INR", "storage": "account_scoped_durable"}
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))


@app.post("/api/paper/orders")
def paper_place_order(payload: PaperOrderInput, user: dict = Depends(current_user)):
    from .paper_trading import place_order
    try:
        return place_order(user["id"], payload.symbol, payload.side, payload.quantity,
                           payload.price, payload.stop, payload.target, payload.reason)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))


@app.post("/api/paper/migrate-local")
def paper_migrate_local(payload: PaperLegacyImport, user: dict = Depends(current_user)):
    from .paper_trading import import_legacy
    try:
        return import_legacy(user["id"], payload.cash, payload.orders)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))
