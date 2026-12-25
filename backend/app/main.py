from datetime import datetime
import os
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .strategy import build_signal
from .backtesting import run_backtest, run_walk_forward
from .research import get_briefing
from .knowledge import library, psychology
from .free_feed import feed
from .ai_assistant import ask, knowledge_context
import pandas as pd

app=FastAPI(title="Bharat Intraday AI",version="1.0.0",description="Indian market information and research assistant. No trade execution.")
allowed_origins=[x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=allowed_origins,allow_credentials=False,allow_methods=["GET","POST"],allow_headers=["Content-Type"])
class Question(BaseModel):
    question:str=Field(min_length=2,max_length=2000)
@app.get("/api/health")
def health():
    return {"status":"ok","product_mode":"INFORMATION_ONLY","timezone":"Asia/Kolkata","market_data":"FREE_UNOFFICIAL"}
@app.get("/api/market-data/status")
def market_data_status(): return feed.status()
@app.post("/api/market-data/refresh")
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
def candles(symbol:str,timeframe:str=Query(default="5m",pattern="^(5m|15m|60m)$")):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try: bars=feed.history(key,timeframe)
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))
    return {"symbol":key,"interval":timeframe,"data_status":"FREE_YAHOO_UNVERIFIED","candles":bars,"warning":"Unofficial source; verify timestamp and quote independently."}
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
    fee_per_order: float = Query(default=20, ge=0, le=100000)):
    """Historical EMA baseline simulation; never an instruction to trade."""
    key = symbol.upper()
    if key not in feed.status()["symbols"]:
        raise HTTPException(404, "Symbol not in watchlist")
    try:
        bars = feed.history(key, timeframe)
        result = run_backtest(pd.DataFrame(bars), initial_capital=initial_capital,
            quantity=quantity, side=side, slippage_bps=slippage_bps,
            fee_per_order=fee_per_order)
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
    fee_per_order: float = Query(default=20, ge=0, le=100000)):
    """Chronological out-of-sample research evaluation; no execution."""
    key = symbol.upper()
    if key not in feed.status()["symbols"]:
        raise HTTPException(404, "Symbol not in watchlist")
    try:
        bars = feed.history(key, timeframe)
        result = run_walk_forward(pd.DataFrame(bars), train_fraction=train_fraction,
            initial_capital=initial_capital, quantity=quantity, side=side,
            slippage_bps=slippage_bps, fee_per_order=fee_per_order)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc))
    return {"symbol": key, "timeframe": timeframe, "data_status": "FREE_YAHOO_UNVERIFIED",
            "historical_candles": len(bars), **result}

@app.get("/api/agent/briefing")
def agent_briefing(timeframe: str = Query(default="15m", pattern="^(5m|15m|60m)$")):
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
        "technical_observations": technical,
        "event_watch": events[:15],
        "news_methodology": news.get("methodology"),
        "journal_insights": learning_insights(200),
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

@app.get("/api/research/briefing")
def research_briefing(q:str|None=None,limit:int=25): return get_briefing(q,limit)
@app.get("/api/knowledge/library")
def knowledge_library(): return library()
@app.get("/api/knowledge/psychology")
def knowledge_psychology(): return psychology()
@app.get("/api/assistant/status")
def assistant_status():
    import os
    return {"provider":"OpenAI Responses API" if os.getenv("OPENAI_API_KEY","").strip() else "not_configured","model":os.getenv("OPENAI_MODEL","gpt-6-luna"),"api_key_present":bool(os.getenv("OPENAI_API_KEY","").strip())}
@app.post("/api/assistant/ask")
def assistant_ask(payload:Question):
    news=get_briefing(None,12)
    technical=[]
    for symbol in feed.status()["symbols"]:
        try:
            bars=feed.history(symbol,"15m")
            if len(bars)>=25:
                technical.append(build_signal(symbol,pd.DataFrame(bars),"15m"))
        except (RuntimeError,ValueError):
            technical.append({"symbol":symbol,"status":"unavailable"})
    context={"market":market(),"technical_observations":technical,"recent_news":news,"knowledge":knowledge_context(),"long_term_memory":recent_records(limit=30),"journal_insights":learning_insights(200),"sources":[{"name":"SEBI investor education","url":"https://investor.sebi.gov.in/iematerial.html"},{"name":"NSE","url":"https://www.nseindia.com/"}]+[{"name":x["title"],"url":x["url"]} for x in news.get("items",[])[:12]]}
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
def add_learning_journal(entry: JournalEntry):
    """Save user-submitted research notes and later outcome reviews; no trade execution."""
    result = save_record("journal", entry.model_dump())
    return {"status": "saved", **result}

@app.get("/api/learning/memory")
def learning_memory(kind: str | None = None, limit: int = Query(default=50, ge=1, le=200)):
    return {**storage_status(),
            "records": recent_records(kind, limit),
            "notice": "SQLite on ephemeral hosting is not durable. Configure MongoDB Atlas for persistent hosted memory."}

@app.post("/api/learning/ingest")
def learning_ingest():
    """Manual ingestion endpoint; scheduled ingestion runs via Render Cron."""
    return ingest_daily_news()

@app.get("/api/learning/status")
def learning_status():
    return {**storage_status(),
            "daily_news_ingestion": "scheduled by Render Cron when deployed",
            "learning_scope": ["source-linked news archive", "user journal notes", "later outcome reviews"],
            "limitations": "The system archives and retrieves evidence; it does not autonomously retrain its language model."}


@app.get("/api/learning/insights")
def learning_insight_report():
    return learning_insights(500)
