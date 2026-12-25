from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .strategy import build_signal
from .risk import position_size
from .paper import PaperBook
from .assistant import handle_command
from .research import get_briefing
from .knowledge import library, psychology
from .free_feed import feed
import pandas as pd

app = FastAPI(title="Bharat Intraday AI", version="0.4.0", description="Free-source, paper-first Indian market research and decision support API.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
book = PaperBook()

class Settings(BaseModel):
    capital: float = Field(gt=0, le=100000000)
    risk_percent: float = Field(default=0.5, gt=0, le=2)
    daily_loss_limit_percent: float = Field(default=2, gt=0, le=5)
    max_trades_per_day: int = Field(default=3, ge=1, le=20)
class PaperOrder(BaseModel):
    symbol: str
    side: str
    quantity: int = Field(gt=0, le=100000)
    entry_price: float = Field(gt=0)
    stop_loss: float = Field(gt=0)
    target: float = Field(gt=0)
class VoiceCommand(BaseModel):
    text: str = Field(min_length=1, max_length=500)

settings=Settings(capital=25000)
symbols=list(feed_symbols for feed_symbols in feed.status()["symbols"])

@app.post("/api/assistant/command")
def assistant_command(command: VoiceCommand): return handle_command(command.text)
@app.get("/api/knowledge/library")
def knowledge_library(): return library()

@app.get("/api/knowledge/psychology")
def knowledge_psychology(): return psychology()

@app.get("/api/research/briefing")
def research_briefing(q: str | None = None, limit: int = 25):
    return get_briefing(q, limit)

@app.get("/api/health")
def health(): return {"status":"ok","mode":"PAPER_ONLY","timezone":"Asia/Kolkata","market_data":"FREE_UNOFFICIAL"}
@app.get("/api/dhan/status")
@app.get("/api/market-data/status")
def market_data_status(): return feed.status()
@app.post("/api/dhan/connect")
@app.post("/api/market-data/refresh")
def refresh_market_data():
    rows=feed.snapshot()
    return {"status":feed.status(),"market":rows}
@app.post("/api/dhan/disconnect")
def legacy_disconnect():
    return {"provider":"Yahoo Finance free source","state":"no_persistent_connection","note":"Free source is fetched on demand."}
@app.get("/api/dhan/ticks")
def market_ticks():
    rows=feed.snapshot()
    available=any(x["price"] is not None for x in rows)
    return {"data_status":"FREE_YAHOO_UNVERIFIED" if available else "DATA_UNAVAILABLE","ticks":rows}
@app.get("/api/market")
def market():
    rows=feed.snapshot()
    available=any(x["price"] is not None for x in rows)
    return {"data_status":"FREE_YAHOO_UNVERIFIED" if available else "DATA_UNAVAILABLE",
            "timestamp":datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),"indices":rows,
            "warning":"Free third-party data may be delayed or incomplete. Verify prices with your broker before any decision."}
@app.get("/api/watchlist")
def watchlist():
    return {"data_status":"FREE_YAHOO_UNVERIFIED","symbols":symbols}
@app.get("/api/signal/{symbol}")
def signal(symbol: str):
    key=symbol.upper()
    if key not in symbols: raise HTTPException(404,"Symbol not in watchlist")
    try: bars=feed.history(key,"5m")
    except RuntimeError as exc: raise HTTPException(503,str(exc))
    if len(bars)<25: raise HTTPException(503,"Not enough provider candles for a reliable signal")
    result=build_signal(key,pd.DataFrame(bars))
    result["data_status"]="FREE_YAHOO_UNVERIFIED"
    result["warning"]="Research signal only; free data can be delayed. Paper-trade and verify independently."
    return result
@app.get("/api/candles/{symbol}")
def candles(symbol: str):
    key=symbol.upper()
    if key not in symbols: raise HTTPException(404,"Symbol not in watchlist")
    try: bars=feed.history(key,"5m")
    except RuntimeError as exc: raise HTTPException(503,str(exc))
    return {"data_status":"FREE_YAHOO_UNVERIFIED","candles":bars,
            "warning":"Unofficial third-party data; timing and completeness are not guaranteed."}
@app.get("/api/settings")
def get_settings(): return settings.model_dump() | {"execution_mode":"PAPER_ONLY","live_trading_enabled":False}
@app.put("/api/settings")
def update_settings(new: Settings):
    global settings
    settings=new
    return get_settings()
@app.post("/api/risk/position-size")
def calc_size(payload: dict):
    try: return position_size(capital=float(payload["capital"]),risk_percent=float(payload["risk_percent"]),entry=float(payload["entry"]),stop=float(payload["stop"]))
    except (KeyError,ValueError) as exc: raise HTTPException(400,f"Invalid input: {exc}")
@app.get("/api/paper/trades")
def trades(): return book.list_trades()
@app.post("/api/paper/orders")
def paper_order(order: PaperOrder):
    if order.side.upper() not in ("BUY","SELL"): raise HTTPException(400,"side must be BUY or SELL")
    if order.side.upper()=="BUY" and not order.stop_loss<order.entry_price<order.target: raise HTTPException(400,"For BUY: stop_loss < entry_price < target required")
    if order.side.upper()=="SELL" and not order.target<order.entry_price<order.stop_loss: raise HTTPException(400,"For SELL: target < entry_price < stop_loss required")
    return book.add_trade(order.model_dump())
@app.post("/api/live/enable")
def live_locked():
    raise HTTPException(403,"Live trading is disabled. Free third-party data is not suitable for unattended order execution.")
