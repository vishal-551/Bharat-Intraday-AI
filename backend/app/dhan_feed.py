"""DhanHQ v2 read-only market-data WebSocket adapter."""
from __future__ import annotations
import asyncio, json, os, struct
from collections import deque
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from pathlib import Path
from dotenv import load_dotenv
import websockets

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

IST = ZoneInfo("Asia/Kolkata")
WS_BASE = "wss://api-feed.dhan.co"

def load_instruments() -> list[dict[str, str]]:
    try:
        items = json.loads(os.getenv("DHAN_INSTRUMENTS_JSON", "[]"))
    except json.JSONDecodeError as exc:
        raise ValueError("DHAN_INSTRUMENTS_JSON must be valid JSON") from exc
    if not isinstance(items, list) or len(items) > 5000:
        raise ValueError("DHAN_INSTRUMENTS_JSON must be a list of at most 5000 instruments")
    clean, seen = [], set()
    allowed = {"IDX_I","NSE_EQ","NSE_FNO","BSE_EQ","BSE_FNO","MCX_COMM","NSE_CURRENCY","BSE_CURRENCY"}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each Dhan instrument must be an object")
        symbol = str(item.get("symbol","")).strip().upper()
        segment = str(item.get("exchange_segment","")).strip().upper()
        security_id = str(item.get("security_id","")).strip()
        if not symbol or segment not in allowed or not security_id.isdigit():
            raise ValueError(f"Invalid Dhan instrument entry: {item!r}")
        key = (segment,security_id)
        if key not in seen:
            clean.append({"symbol":symbol,"exchange_segment":segment,"security_id":security_id})
            seen.add(key)
    return clean

class DhanMarketFeed:
    """One managed WebSocket connection, quote mode, and in-memory minute bars."""
    def __init__(self):
        self.client_id=os.getenv("DHAN_CLIENT_ID","").strip()
        self.access_token=os.getenv("DHAN_ACCESS_TOKEN","").strip()
        self.instruments=load_instruments()
        self.by_id={(x["exchange_segment"],x["security_id"]):x["symbol"] for x in self.instruments}
        self.ticks: dict[str,dict[str,Any]]={}
        self.bars={x["symbol"]:deque(maxlen=1500) for x in self.instruments}
        self.last_cum_volume={}
        self.task: asyncio.Task | None=None
        self.connected=False
        self.last_error=None
        self.last_message_at=None
        self.connected_at=None
        self._stop=asyncio.Event()

    @property
    def configured(self):
        return bool(self.client_id and self.access_token and self.instruments)

    def _is_fresh(self,max_age_seconds=30):
        if not self.last_message_at: return False
        try:
            return (datetime.now(IST)-datetime.fromisoformat(self.last_message_at)).total_seconds() <= max_age_seconds
        except ValueError: return False

    def status(self):
        if not self.client_id or not self.access_token: state="missing_credentials"
        elif not self.instruments: state="missing_instruments"
        elif self.connected: state="connected"
        elif self.task and not self.task.done(): state="connecting"
        else: state="disconnected"
        return {"provider":"DhanHQ","state":state,"connected":self.connected,
                "fresh":self.connected and self._is_fresh(),"configured":self.configured,
                "instrument_count":len(self.instruments),"symbols":[x["symbol"] for x in self.instruments],
                "connected_at":self.connected_at,"last_message_at":self.last_message_at,
                "last_error":self.last_error,"execution_mode":"PAPER_ONLY"}

    async def start(self):
        if not self.client_id or not self.access_token:
            raise RuntimeError("Set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in backend/.env")
        if not self.instruments:
            raise RuntimeError("Add verified Dhan security IDs in DHAN_INSTRUMENTS_JSON in backend/.env")
        if self.task and not self.task.done(): return self.status()
        self._stop=asyncio.Event()
        self.task=asyncio.create_task(self._run(),name="dhan-market-feed")
        return self.status()

    async def stop(self):
        self._stop.set()
        if self.task and not self.task.done():
            self.task.cancel()
            try: await self.task
            except asyncio.CancelledError: pass
        self.connected=False

    async def _run(self):
        delay=1
        while not self._stop.is_set():
            try:
                params=urlencode({"version":"2","token":self.access_token,"clientId":self.client_id,"authType":"2"})
                # Never log this URL; it contains the personal access token.
                async with websockets.connect(f"{WS_BASE}?{params}",ping_interval=20,ping_timeout=20,close_timeout=5,max_size=2**20) as ws:
                    self.connected=True
                    self.connected_at=datetime.now(IST).isoformat()
                    self.last_error=None
                    delay=1
                    for offset in range(0,len(self.instruments),100):
                        batch=self.instruments[offset:offset+100]
                        await ws.send(json.dumps({"RequestCode":17,"InstrumentCount":len(batch),
                            "InstrumentList":[{"ExchangeSegment":x["exchange_segment"],"SecurityId":x["security_id"]} for x in batch]}))
                    async for packet in ws:
                        if self._stop.is_set(): break
                        if isinstance(packet,bytes): self._handle_packet(packet)
            except asyncio.CancelledError: raise
            except Exception as exc:
                self.connected=False
                self.last_error=type(exc).__name__  # Do not expose token-bearing URL text.
                await asyncio.sleep(delay)
                delay=min(delay*2,30)
            finally: self.connected=False

    def _handle_packet(self,packet:bytes):
        if not packet: return
        if packet[0]==50:
            code=struct.unpack_from("<H",packet,8)[0] if len(packet)>=10 else None
            self.last_error=f"Dhan server disconnect code {code}" if code else "Dhan server disconnected"
            return
        # Dhan SDK quote packet: <BHBIfHIfIIIffff (50 bytes).
        if packet[0]!=4 or len(packet)<50: return
        try:
            v=struct.unpack_from("<BHBIfHIfIIIffff",packet,0)
            segment_names={0:"IDX_I",1:"NSE_EQ",2:"NSE_FNO",3:"NSE_CURRENCY",4:"BSE_EQ",5:"MCX_COMM",7:"BSE_CURRENCY",8:"BSE_FNO"}
            segment=segment_names.get(v[2],str(v[2]))
            security_id=str(v[3])
            symbol=self.by_id.get((segment,security_id))
            if not symbol: return
            ltp,ltq,ltt,avg,volume=float(v[4]),int(v[5]),int(v[6]),float(v[7]),int(v[8])
            opn,close,high,low=map(float,v[11:15])
            tick_time=datetime.fromtimestamp(ltt,timezone.utc).astimezone(IST)
            tick={"symbol":symbol,"security_id":security_id,"exchange_segment":segment,"ltp":ltp,
                  "ltq":ltq,"avg_price":avg,"volume":volume,"open":opn,"close":close,
                  "high":high,"low":low,"tick_time":tick_time.isoformat(),
                  "received_at":datetime.now(IST).isoformat(),"data_status":"LIVE_DHAN"}
            self.ticks[symbol]=tick
            self.last_message_at=tick["received_at"]
            self._update_minute_bar(symbol,tick_time,ltp,volume)
        except (struct.error,ValueError,OverflowError):
            self.last_error="Malformed Dhan quote packet"

    def _update_minute_bar(self,symbol,tick_time,price,cumulative_volume):
        minute=tick_time.replace(second=0,microsecond=0)
        previous=self.last_cum_volume.get(symbol,cumulative_volume)
        delta=max(0,cumulative_volume-previous)
        self.last_cum_volume[symbol]=cumulative_volume
        series=self.bars[symbol]
        if series and series[-1]["time"]==minute.isoformat():
            bar=series[-1]
            bar["high"]=max(bar["high"],price)
            bar["low"]=min(bar["low"],price)
            bar["close"]=price
            bar["volume"]+=delta
        else:
            series.append({"time":minute.isoformat(),"open":price,"high":price,
                           "low":price,"close":price,"volume":delta})

    def snapshot(self): return list(self.ticks.values())
    def candles(self,symbol): return list(self.bars.get(symbol.upper(),[]))

feed=DhanMarketFeed()
