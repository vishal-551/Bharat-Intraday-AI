from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .strategy import build_signal
from .research import get_briefing
from .knowledge import library, psychology
from .free_feed import feed
from .ai_assistant import ask, knowledge_context
import pandas as pd

app=FastAPI(title="Bharat Intraday AI",version="1.0.0",description="Indian market information and research assistant. No trade execution.")
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],allow_credentials=False,allow_methods=["*"],allow_headers=["*"])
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
def candles(symbol:str):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try: bars=feed.history(key,"5m")
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))
    return {"symbol":key,"interval":"5m","data_status":"FREE_YAHOO_UNVERIFIED","candles":bars,"warning":"Unofficial source; verify timestamp and quote independently."}
@app.get("/api/analysis/{symbol}")
def analysis(symbol:str):
    key=symbol.upper()
    if key not in feed.status()["symbols"]: raise HTTPException(404,"Symbol not in watchlist")
    try: bars=feed.history(key,"5m")
    except (RuntimeError,ValueError) as exc: raise HTTPException(503,str(exc))
    if len(bars)<25: raise HTTPException(503,"Not enough provider candles")
    result=build_signal(key,pd.DataFrame(bars))
    result["data_status"]="FREE_YAHOO_UNVERIFIED"
    result["warning"]="Research observation only. Free data is unofficial and may be delayed."
    return result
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
    context={"market":market(),"recent_news":get_briefing(None,12),"knowledge":knowledge_context(),"sources":[{"name":"SEBI investor education","url":"https://investor.sebi.gov.in/iematerial.html"},{"name":"NSE","url":"https://www.nseindia.com/"}]}
    try: return ask(payload.question,context)
    except RuntimeError as exc: raise HTTPException(502,str(exc))
@app.get("/api/dhan/status")
def legacy_status(): return market_data_status()
@app.post("/api/dhan/connect")
def legacy_connect(): return refresh_market_data()
@app.post("/api/dhan/disconnect")
def legacy_disconnect(): return {"state":"not_applicable","note":"No broker connection is used by this information-only app."}
@app.get("/api/dhan/ticks")
def legacy_ticks(): return {"ticks":market()["indices"],"data_status":market()["data_status"]}
