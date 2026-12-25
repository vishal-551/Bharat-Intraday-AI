import numpy as np
import pandas as pd

def demo_snapshot():
    # Synthetic illustrative values only. Never represent these as current market prices.
    return [
        {"symbol":"NIFTY 50","price":24850.0,"change_pct":0.42,"status":"DEMO"},
        {"symbol":"BANKNIFTY","price":56320.0,"change_pct":-0.18,"status":"DEMO"},
        {"symbol":"SENSEX","price":81740.0,"change_pct":0.31,"status":"DEMO"},
    ]

def demo_candles(symbol: str, n: int = 120):
    rng = np.random.default_rng(abs(hash(symbol)) % (2**32))
    base = {"NIFTY 50":24850,"BANKNIFTY":56320,"RELIANCE":1450,"HDFCBANK":980,"ICICIBANK":1320}.get(symbol,1000)
    changes = rng.normal(0, 0.0018, n)
    close = base * np.exp(np.cumsum(changes))
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) * (1 + rng.uniform(0,0.0015,n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0,0.0015,n))
    volume = rng.integers(10000, 90000, n)
    idx = pd.date_range(end=pd.Timestamp.now(tz="Asia/Kolkata"), periods=n, freq="5min")
    return pd.DataFrame({"time":idx.astype(str),"open":open_,"high":high,"low":low,"close":close,"volume":volume})
