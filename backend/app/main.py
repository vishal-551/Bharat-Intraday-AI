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

app = FastAPI(title="Bharat Intraday AI", version="0.2.0", description="Paper-first Indian market research and decision support API.")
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

settings = Settings(capital=25000)
symbols = ["NIFTY 50","BANKNIFTY","RELIANCE","HDFCBANK","ICICIBANK"]

@app.post("/api/assistant/command")
def assistant_command(command: VoiceCommand):
    return handle_command(command.text)

@app.get("/api/health")
def health():
    return {"status":"ok","mode":"PAPER_ONLY","timezone":"Asia/Kolkata"}

@app.get("/api/market")
def market():
    return {"data_status":"DEMO_NOT_LIVE","timestamp":datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),"indices":demo_snapshot()}

@app.get("/api/watchlist")
def watchlist():
    return {"data_status":"DEMO_NOT_LIVE","symbols":symbols}

@app.get("/api/signal/{symbol}")
def signal(symbol: str):
    if symbol.upper() not in [s.upper() for s in symbols]:
        raise HTTPException(404,"Symbol not in demo watchlist")
    return build_signal(symbol.upper(),demo_candles(symbol.upper()))

@app.get("/api/candles/{symbol}")
def candles(symbol: str):
    if symbol.upper() not in [s.upper() for s in symbols]:
        raise HTTPException(404,"Symbol not in demo watchlist")
    return {"data_status":"DEMO_NOT_LIVE","candles":demo_candles(symbol.upper()).to_dict(orient="records")}

@app.get("/api/settings")
def get_settings():
    return settings.model_dump() | {"execution_mode":"PAPER_ONLY","live_trading_enabled":False}

@app.put("/api/settings")
def update_settings(new: Settings):
    global settings
    settings = new
    return get_settings()

@app.post("/api/risk/position-size")
def calc_size(payload: dict):
    try:
        return position_size(capital=float(payload["capital"]),risk_percent=float(payload["risk_percent"]),entry=float(payload["entry"]),stop=float(payload["stop"]))
    except (KeyError,ValueError) as exc:
        raise HTTPException(400,f"Invalid input: {exc}")

@app.get("/api/paper/trades")
def trades():
    return book.list_trades()

@app.post("/api/paper/orders")
def paper_order(order: PaperOrder):
    if order.side.upper() not in ("BUY","SELL"):
        raise HTTPException(400,"side must be BUY or SELL")
    if order.side.upper()=="BUY" and not order.stop_loss < order.entry_price < order.target:
        raise HTTPException(400,"For BUY: stop_loss < entry_price < target required")
    if order.side.upper()=="SELL" and not order.target < order.entry_price < order.stop_loss:
        raise HTTPException(400,"For SELL: target < entry_price < stop_loss required")
    return book.add_trade(order.model_dump())

@app.post("/api/live/enable")
def live_locked():
    raise HTTPException(403,"Live trading is disabled. Add a vetted broker adapter, secure credentials, compliance checks, and explicit per-order confirmation first.")
