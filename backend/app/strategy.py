import pandas as pd
import numpy as np

def build_signal(symbol: str, df: pd.DataFrame):
    d = df.copy()
    d["ema9"] = d.close.ewm(span=9, adjust=False).mean()
    d["ema20"] = d.close.ewm(span=20, adjust=False).mean()
    typical = (d.high + d.low + d.close) / 3
    d["vwap"] = (typical * d.volume).cumsum() / d.volume.cumsum()
    delta = d.close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = -delta.clip(upper=0).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    d["rsi"] = 100 - (100 / (1 + rs))
    last = d.iloc[-1]
    prior_high = d.high.iloc[-21:-1].max()
    prior_low = d.low.iloc[-21:-1].min()
    bullish = last.close > last.vwap and last.ema9 > last.ema20 and last.rsi >= 52 and last.close > prior_high
    bearish = last.close < last.vwap and last.ema9 < last.ema20 and last.rsi <= 48 and last.close < prior_low
    side = "BUY" if bullish else ("SELL" if bearish else "WAIT")
    atr_proxy = float((d.high - d.low).rolling(14).mean().iloc[-1])
    risk = max(atr_proxy * 1.5, float(last.close) * 0.002)
    entry = float(last.close)
    stop = entry - risk if side == "BUY" else entry + risk
    target = entry + risk*1.8 if side == "BUY" else entry - risk*1.8
    if side == "WAIT": stop = target = None
    return {"symbol":symbol,"timeframe":"5m","signal":side,"data_status":"DEMO_NOT_LIVE","timestamp":str(last.time),
      "last_price":round(entry,2),"indicators":{"ema9":round(float(last.ema9),2),"ema20":round(float(last.ema20),2),
      "vwap":round(float(last.vwap),2),"rsi14":round(float(last.rsi),1) if pd.notna(last.rsi) else None},
      "levels":{"entry":round(entry,2) if side!="WAIT" else None,"stop_loss":round(stop,2) if stop else None,"target":round(target,2) if target else None},
      "reason":"Trend, VWAP, RSI and 20-bar breakout conditions aligned." if side!="WAIT" else "Conditions are not aligned; wait for confirmation.",
      "disclaimer":"Synthetic demonstration only. Not a live signal or investment recommendation."}
