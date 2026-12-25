"""Descriptive technical observations; deliberately no BUY/SELL output."""
import pandas as pd
import numpy as np

def build_signal(symbol: str, df: pd.DataFrame):
    d=df.copy()
    required={"open","high","low","close","volume"}
    if not required.issubset(d.columns) or len(d)<25:
        raise ValueError("At least 25 OHLCV candles are required")
    d["ema9"]=d.close.ewm(span=9,adjust=False).mean()
    d["ema20"]=d.close.ewm(span=20,adjust=False).mean()
    typical=(d.high+d.low+d.close)/3
    volume=d.volume.replace(0,np.nan)
    d["vwap"]=(typical*volume).cumsum()/volume.cumsum()
    delta=d.close.diff()
    gain=delta.clip(lower=0).rolling(14).mean()
    loss=-delta.clip(upper=0).rolling(14).mean()
    rs=gain/loss.replace(0,np.nan)
    d["rsi"]=100-(100/(1+rs))
    tr=pd.concat([d.high-d.low,(d.high-d.close.shift()).abs(),(d.low-d.close.shift()).abs()],axis=1).max(axis=1)
    d["atr14"]=tr.rolling(14).mean()
    last=d.iloc[-1]
    prior_high=float(d.high.iloc[-21:-1].max())
    prior_low=float(d.low.iloc[-21:-1].min())
    trend="uptrend" if last.ema9>last.ema20 else "downtrend" if last.ema9<last.ema20 else "mixed"
    vwap_state="above_vwap" if pd.notna(last.vwap) and last.close>last.vwap else "below_vwap" if pd.notna(last.vwap) else "unavailable"
    rsi=float(last.rsi) if pd.notna(last.rsi) else None
    momentum="stronger_momentum" if rsi is not None and rsi>=60 else "weaker_momentum" if rsi is not None and rsi<=40 else "neutral_momentum"
    breakout="above_20_bar_high" if last.close>prior_high else "below_20_bar_low" if last.close<prior_low else "inside_20_bar_range"
    observations=[trend,vwap_state,momentum,breakout]
    bullish=sum(x in observations for x in ["uptrend","above_vwap","stronger_momentum","above_20_bar_high"])
    bearish=sum(x in observations for x in ["downtrend","below_vwap","weaker_momentum","below_20_bar_low"])
    alignment="bullish_conditions_aligned" if bullish>=3 else "bearish_conditions_aligned" if bearish>=3 else "mixed_conditions"
    return {"symbol":symbol,"timeframe":"5m","classification":alignment,"observations":{"trend":trend,"vwap":vwap_state,"momentum":momentum,"range_position":breakout},
      "last_price":round(float(last.close),2),"timestamp":str(last.get("time",d.index[-1])),"indicators":{"ema9":round(float(last.ema9),2),"ema20":round(float(last.ema20),2),"vwap":round(float(last.vwap),2) if pd.notna(last.vwap) else None,"rsi14":round(rsi,1) if rsi is not None else None,"atr14":round(float(last.atr14),2) if pd.notna(last.atr14) else None},
      "reference_levels":{"prior_20_bar_high":round(prior_high,2),"prior_20_bar_low":round(prior_low,2)},
      "explanation":"Descriptive indicator alignment only. It is not a forecast, entry, exit, or BUY/SELL recommendation.",
      "data_status":"PROVIDER_DATA_REQUIRES_VERIFICATION"}
