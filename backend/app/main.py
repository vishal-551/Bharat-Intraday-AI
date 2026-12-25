from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .market import demo_snapshot, demo_candles
from .strategy import build_signal
from .risk import position_size
from .paper import PaperBook
from .assistant import handle_command
from .dhan_feed import feed
import pandas as pd

app = FastAPI(title="Bharat Intraday AI", version="0.3.0", description="Paper-first Indian market research and decision support API.")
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
symbols=["NIFTY 50","BANKNIFTY","RELIANCE","HDFCBANK","ICICIBANK"]

@app.on_event("startup")
async def start_optional_dhan_feed():
    import os
    if os.getenv("DHAN_AUTO_CONNECT","false").lower()=="true":
        try: await feed.start()
        except RuntimeError: pass
@app.on_event("shutdown")
async def stop_dhan_feed(): await feed.stop()

@app.post("/api/assistant/command")
def assistant_command(command: VoiceCommand): return handle_command(command.text)
@app.get("/api/health")
def health(): return {"status":"ok","mode":"PAPER_ONLY","timezone":"Asia/Kolkata"}
@app.get("/api/dhan/status")
def dhan_status(): return feed.status()
@app.post("/api/dhan/connect")
async def dhan_connect():
    try: return await feed.start()
    except RuntimeError as exc: raise HTTPException(400,str(exc))
@app.post("/api/dhan/disconnect")
async def dhan_disconnect():
    await feed.stop()
    return feed.status()
@app.get("/api/dhan/ticks")
def dhan_ticks():
    return {"data_status":"LIVE_DHAN" if feed.connected and feed.status()["fresh"] else "NO_LIVE_FEED","ticks":feed.snapshot()}
@app.get("/api/market")
def market():
    now=datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
    live=feed.snapshot()
    if feed.connected and feed.status()["fresh"] and live:
        rows=[{"symbol":x["symbol"],"price":x["ltp"],"change_pct":round(((x["ltp"]/x["close"]-1)*100),2) if x["close"] else 0,"status":"LIVE_DHAN","tick_time":x["tick_time"]} for x in live]
        return {"data_status":"LIVE_DHAN","timestamp":now,"indices":rows}
    return {"data_status":"DEMO_NOT_LIVE","timestamp":now,"indices":demo_snapshot(),"feed_status":feed.status()}
@app.get("/api/watchlist")
def watchlist():
    configured=[x["symbol"] for x in feed.instruments]
    return {"data_status":"LIVE_DHAN" if feed.connected and feed.status()["fresh"] else "DEMO_NOT_LIVE","symbols":configured or symbols}
@app.get("/api/signal/{symbol}")
def signal(symbol: str):
    allowed=[x["symbol"] for x in feed.instruments] or symbols
    if symbol.upper() not in [s.upper() for s in allowed]: raise HTTPException(404,"Symbol not in configured watchlist")
    bars=feed.candles(symbol.upper()) if feed.connected and feed.status()["fresh"] else []
    if len(bars)>=25: return build_signal(symbol.upper(),pd.DataFrame(bars)) | {"data_status":"LIVE_DHAN"}
    return build_signal(symbol.upper(),demo_candles(symbol.upper())) | {"data_status":"DEMO_NOT_LIVE"}
@app.get("/api/candles/{symbol}")
def candles(symbol: str):
    allowed=[x["symbol"] for x in feed.instruments] or symbols
    if symbol.upper() not in [s.upper() for s in allowed]: raise HTTPException(404,"Symbol not in configured watchlist")
    bars=feed.candles(symbol.upper()) if feed.connected and feed.status()["fresh"] else []
    if bars: return {"data_status":"LIVE_DHAN","candles":bars}
    return {"data_status":"DEMO_NOT_LIVE","candles":demo_candles(symbol.upper()).to_dict(orient="records")}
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
    raise HTTPException(403,"Live trading is disabled. Dhan adapter is read-only; broker order execution is intentionally not implemented.")
