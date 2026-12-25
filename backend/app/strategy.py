"""Descriptive intraday technical observations; no BUY/SELL output."""
import pandas as pd
import numpy as np

def build_signal(symbol: str, df: pd.DataFrame, timeframe: str = "5m"):
    d=df.copy()
    required={"open","high","low","close","volume"}
    if not required.issubset(d.columns) or len(d)<25:
        raise ValueError("At least 25 OHLCV candles are required")
    d["ema9"]=d.close.ewm(span=9,adjust=False).mean()
    d["ema20"]=d.close.ewm(span=20,adjust=False).mean()
    typical=(d.high+d.low+d.close)/3
    volume=d.volume.fillna(0).clip(lower=0)
    if "time" in d.columns:
        session=pd.to_datetime(d["time"],errors="coerce").dt.date
    else:
        session=pd.to_datetime(d.index,errors="coerce").date
    pv=typical*volume
    d["vwap"]=pv.groupby(session).cumsum()/volume.groupby(session).cumsum().replace(0,np.nan)
    delta=d.close.diff()
    gain=delta.clip(lower=0).rolling(14).mean()
    loss=-delta.clip(upper=0).rolling(14).mean()
    rs=gain/loss.replace(0,np.nan)
    d["rsi"]=100-(100/(1+rs))
    tr=pd.concat([d.high-d.low,(d.high-d.close.shift()).abs(),(d.low-d.close.shift()).abs()],axis=1).max(axis=1)
    d["atr14"]=tr.rolling(14).mean()
    d["avg_volume20"]=d.volume.rolling(20).mean()
    last=d.iloc[-1]
    prior_high=float(d.high.iloc[-21:-1].max())
    prior_low=float(d.low.iloc[-21:-1].min())
    trend="uptrend" if last.ema9>last.ema20 else "downtrend" if last.ema9<last.ema20 else "mixed"
    vwap_state="above_vwap" if pd.notna(last.vwap) and last.close>last.vwap else "below_vwap" if pd.notna(last.vwap) else "unavailable"
    rsi=float(last.rsi) if pd.notna(last.rsi) else None
    momentum="stronger_momentum" if rsi is not None and rsi>=60 else "weaker_momentum" if rsi is not None and rsi<=40 else "neutral_momentum"
    breakout="above_20_bar_high" if last.close>prior_high else "below_20_bar_low" if last.close<prior_low else "inside_20_bar_range"
    prev=d.iloc[-2]
    candle_range=max(float(last.high-last.low),1e-9)
    body=abs(float(last.close-last.open))
    if body/candle_range<=0.10: candle_pattern="doji_like_small_body"
    elif last.close>last.open and prev.close<prev.open and last.open<=prev.close and last.close>=prev.open: candle_pattern="bullish_engulfing_like"
    elif last.close<last.open and prev.close>prev.open and last.open>=prev.close and last.close<=prev.open: candle_pattern="bearish_engulfing_like"
    else: candle_pattern="no_basic_pattern_detected"
    avgvol=float(last.avg_volume20) if pd.notna(last.avg_volume20) else None
    relvol=round(float(last.volume)/avgvol,2) if avgvol and avgvol>0 else None
    observations={"trend":trend,"vwap":vwap_state,"momentum":momentum,"range_position":breakout,"candle_pattern":candle_pattern,"relative_volume_20":relvol}
    bullish=sum(x in observations.values() for x in ["uptrend","above_vwap","stronger_momentum","above_20_bar_high","bullish_engulfing_like"])
    bearish=sum(x in observations.values() for x in ["downtrend","below_vwap","weaker_momentum","below_20_bar_low","bearish_engulfing_like"])
    alignment="bullish_conditions_aligned" if bullish>=3 else "bearish_conditions_aligned" if bearish>=3 else "mixed_conditions"
    stamp=str(last.get("time",d.index[-1]))
    return {"symbol":symbol,"timeframe":timeframe,"classification":alignment,"observations":observations,
      "last_price":round(float(last.close),2),"timestamp":stamp,
      "indicators":{"ema9":round(float(last.ema9),2),"ema20":round(float(last.ema20),2),"session_vwap":round(float(last.vwap),2) if pd.notna(last.vwap) else None,"rsi14":round(rsi,1) if rsi is not None else None,"atr14":round(float(last.atr14),2) if pd.notna(last.atr14) else None,"relative_volume20":relvol},
      "reference_levels":{"prior_20_bar_high":round(prior_high,2),"prior_20_bar_low":round(prior_low,2)},
      "explanation":"Descriptive indicator and candle observations only. VWAP resets by session. Candle patterns are heuristic and need context; no forecast or trade recommendation.",
      "data_status":"PROVIDER_DATA_REQUIRES_VERIFICATION"}
