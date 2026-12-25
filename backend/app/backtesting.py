"""Deterministic, no-lookahead strategy backtests for research only."""
from __future__ import annotations
import math
import pandas as pd


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    required={"open","high","low","close"}
    if not required.issubset(df.columns): raise ValueError("OHLC candles required")
    d=df.copy().reset_index(drop=True)
    for col in ("open","high","low","close"): d[col]=pd.to_numeric(d[col],errors="coerce")
    d=d.dropna(subset=["open","high","low","close"]).reset_index(drop=True)
    if len(d)<30 or (d[["open","high","low","close"]]<=0).any().any(): raise ValueError("At least 30 valid positive-price candles are required")
    if (d.high<d[["open","close","low"]].max(axis=1)).any() or (d.low>d[["open","close","high"]].min(axis=1)).any():
        raise ValueError("OHLC candle ranges are inconsistent")
    return d


def _regime(d: pd.DataFrame, strategy: str):
    close,high,low=d.close,d.high,d.low
    d["ema9"]=close.ewm(span=9,adjust=False).mean()
    d["ema20"]=close.ewm(span=20,adjust=False).mean()
    delta=close.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    loss=-delta.clip(upper=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    d["rsi14"]=100-100/(1+gain/loss.replace(0,float("nan")))
    d.loc[(loss==0)&(gain>0),"rsi14"]=100
    tr=pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
    atr=tr.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    plus=high.diff().where((high.diff()>-low.diff())&(high.diff()>0),0.0)
    minus=(-low.diff()).where((-low.diff()>high.diff())&(-low.diff()>0),0.0)
    pdi=100*plus.ewm(alpha=1/14,adjust=False,min_periods=14).mean()/atr.replace(0,float("nan"))
    mdi=100*minus.ewm(alpha=1/14,adjust=False,min_periods=14).mean()/atr.replace(0,float("nan"))
    dx=100*(pdi-mdi).abs()/(pdi+mdi).replace(0,float("nan"))
    adx=dx.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    macd=close.ewm(span=12,adjust=False).mean()-close.ewm(span=26,adjust=False).mean()
    macd_signal=macd.ewm(span=9,adjust=False).mean()
    vol=pd.to_numeric(d.get("volume",pd.Series(0,index=d.index)),errors="coerce").fillna(0).clip(lower=0)
    avgvol=vol.rolling(20).mean()
    relvol=vol/avgvol.replace(0,float("nan"))
    typical=(high+low+close)/3
    if "time" in d:
        stamps=pd.to_datetime(d.time,errors="coerce")
        sessions=stamps.dt.date
    else:
        sessions=pd.Series([0]*len(d))
    d["vwap"]=(typical*vol).groupby(sessions).cumsum()/vol.groupby(sessions).cumsum().replace(0,float("nan"))
    if strategy=="ema_crossover":
        regime=d.ema9.gt(d.ema20).map({True:1,False:-1})
        return regime,{"method":"EMA 9/20 crossover","volume_confirmed_bars":0}
    if strategy=="rsi_reversion":
        regime=pd.Series(0,index=d.index)
        regime.loc[d.rsi14<=30]=1
        regime.loc[d.rsi14>=70]=-1
        return regime,{"method":"RSI 14 mean reversion threshold baseline","volume_confirmed_bars":0}
    if strategy!="indicator_confluence": raise ValueError("Unknown strategy")
    bullish=(d.ema9>d.ema20).astype(int)+(close>d.vwap).astype(int)+(d.rsi14>55).astype(int)+(macd>macd_signal).astype(int)+(adx>=20).astype(int)+(pdi>mdi).astype(int)
    bearish=(d.ema9<d.ema20).astype(int)+(close<d.vwap).astype(int)+(d.rsi14<45).astype(int)+(macd<macd_signal).astype(int)+(adx>=20).astype(int)+(mdi>pdi).astype(int)
    volume_ok=relvol>=1.2
    # Signals are evaluated at close; simulator enters/exits at the following open.
    regime=pd.Series(0,index=d.index,dtype=int)
    regime.loc[(bullish>=5)&volume_ok]=1
    regime.loc[(bearish>=5)&volume_ok]=-1
    return regime,{"method":"Six-component EMA/VWAP/RSI/MACD/ADX-DI confluence; >=5 components and >=1.2x relative volume","volume_confirmed_bars":int(volume_ok.sum())}


def run_backtest(df: pd.DataFrame, *, initial_capital: float=100000.0, quantity: int=1,
                 side: str="long_only", slippage_bps: float=5.0, fee_per_order: float=20.0,
                 strategy: str="ema_crossover", start_bar: int=1):
    if initial_capital<=0 or quantity<1 or slippage_bps<0 or fee_per_order<0: raise ValueError("Capital and quantity must be positive; costs cannot be negative")
    if side not in {"long_only","long_short"}: raise ValueError("side must be long_only or long_short")
    if strategy not in {"ema_crossover","rsi_reversion","indicator_confluence"}: raise ValueError("Unknown strategy")
    d=_prepare(df)
    if start_bar<1 or start_bar>=len(d)-1: raise ValueError("start_bar must leave at least two scoring candles")
    regime,meta=_regime(d,strategy)
    slip=slippage_bps/10000.0
    trades=[]; equity=float(initial_capital); curve=[{"bar":0,"equity":round(equity,2)}]
    position=0; entry=None; entry_bar=None; entry_cost=0.0
    for i in range(max(1,start_bar-1),len(d)-1):
        previous,current=int(regime.iloc[i-1]),int(regime.iloc[i])
        desired=(1 if current==1 else (-1 if side=="long_short" and current==-1 else 0))
        if desired!=position and (previous!=current or (position and desired==0)):
            px=float(d.open.iloc[i+1])
            if position:
                exit_px=px*(1-slip if position==1 else 1+slip)
                gross=(exit_px-entry)*quantity*position
                net=gross-entry_cost-fee_per_order; equity+=net
                trades.append({"entry_bar":entry_bar,"exit_bar":i+1,"direction":"long" if position==1 else "short","entry_price":round(entry,4),"exit_price":round(exit_px,4),"quantity":quantity,"gross_pnl":round(gross,2),"costs":round(entry_cost+fee_per_order,2),"net_pnl":round(net,2),"return_pct_on_entry_notional":round(net/(entry*quantity)*100,4)})
                position,entry,entry_bar,entry_cost=0,None,None,0.0
            if desired:
                entry=px*(1+slip if desired==1 else 1-slip); entry_bar=i+1; entry_cost=fee_per_order; position=desired
        mark=float(d.close.iloc[i+1])
        unrealised=((mark-entry)*quantity*position-entry_cost) if position else 0.0
        curve.append({"bar":i+1,"equity":round(equity+unrealised,2)})
    if position:
        px=float(d.close.iloc[-1]); exit_px=px*(1-slip if position==1 else 1+slip)
        gross=(exit_px-entry)*quantity*position; net=gross-entry_cost-fee_per_order; equity+=net
        trades.append({"entry_bar":entry_bar,"exit_bar":len(d)-1,"direction":"long" if position==1 else "short","entry_price":round(entry,4),"exit_price":round(exit_px,4),"quantity":quantity,"gross_pnl":round(gross,2),"costs":round(entry_cost+fee_per_order,2),"net_pnl":round(net,2),"return_pct_on_entry_notional":round(net/(entry*quantity)*100,4)})
        curve[-1]={"bar":len(d)-1,"equity":round(equity,2)}
    pnls=[t["net_pnl"] for t in trades]; wins=[p for p in pnls if p>0]; losses=[p for p in pnls if p<0]
    peak=float(initial_capital); max_dd=0.0
    for point in curve:
        peak=max(peak,point["equity"])
        if peak>0:max_dd=max(max_dd,(peak-point["equity"])/peak*100)
    gp,gl=sum(wins),abs(sum(losses))
    return {"strategy":meta["method"],"strategy_id":strategy,"strategy_diagnostics":meta,"side":side,"initial_capital":round(initial_capital,2),"final_equity":round(equity,2),"net_pnl":round(equity-initial_capital,2),"net_return_pct":round((equity/initial_capital-1)*100,3),"trade_count":len(trades),"win_rate_pct":round(len(wins)/len(trades)*100,2) if trades else 0,"profit_factor":round(gp/gl,3) if gl else (None if not gp else "infinite_no_losses"),"expectancy_per_trade":round(sum(pnls)/len(pnls),2) if trades else 0,"max_drawdown_pct":round(max_dd,3),"assumptions":{"quantity":quantity,"slippage_bps_per_side":slippage_bps,"fee_per_order":fee_per_order,"taxes_and_exchange_charges":"not modelled; include a conservative all-in estimate in fee_per_order"},"buy_and_hold_return_pct":round((float(d.close.iloc[-1])/float(d.close.iloc[0])-1)*100,3),"equity_curve":curve,"trades":trades,"limitations":"Historical simulation only. Signals are close-confirmed and executed next bar open. Fees and slippage are modelled; taxes, margin, market impact, partial fills, liquidity constraints, corporate actions and survivorship are not. Single-sample results do not establish a durable edge; free Yahoo data is unofficial."}


def run_walk_forward(df: pd.DataFrame, *, train_fraction: float=0.7, initial_capital: float=100000.0,
                     quantity: int=1, side: str="long_only", slippage_bps: float=5.0,
                     fee_per_order: float=20.0, strategy: str="ema_crossover"):
    """Chronological holdout; fixed rules, with train history used only to warm test indicators."""
    if not 0.5<=train_fraction<=0.85: raise ValueError("train_fraction must be between 0.50 and 0.85")
    if len(df)<80: raise ValueError("At least 80 candles are required for a train/test split")
    split=int(len(df)*train_fraction)
    if split<30 or len(df)-split<30: raise ValueError("Train and test segments must each contain at least 30 candles")
    train=df.iloc[:split].copy().reset_index(drop=True)
    # Keep pre-test candles for indicator warm-up, but score only trades opened in the test window.
    common=dict(initial_capital=initial_capital,quantity=quantity,side=side,slippage_bps=slippage_bps,fee_per_order=fee_per_order,strategy=strategy)
    train_result=run_backtest(train,**common)
    test_result=run_backtest(df.reset_index(drop=True),start_bar=split,**common)
    # Indicators see prior candles for warm-up, but no test position can open before split.
    return {"method":"chronological_holdout","indicator_warmup":"Uses pre-test candles only to initialize indicators; trades are restricted to the holdout window","train_fraction":train_fraction,"train_candles":len(train),"test_candles":len(df)-split,"train":train_result,"out_of_sample":test_result,"interpretation":"Chronological holdout with indicator warm-up from earlier candles. Rules and thresholds are fixed, not optimized. Test performance remains a single historical sample, not proof of future edge."}



def compare_strategies(df: pd.DataFrame, *, initial_capital: float=100000.0, quantity: int=1,
                       side: str="long_only", slippage_bps: float=5.0, fee_per_order: float=20.0):
    """Run fixed, comparable strategies on the same candles and cost assumptions."""
    results=[]
    for strategy in ("ema_crossover","rsi_reversion","indicator_confluence"):
        result=run_backtest(df,initial_capital=initial_capital,quantity=quantity,side=side,
            slippage_bps=slippage_bps,fee_per_order=fee_per_order,strategy=strategy)
        results.append({k:result[k] for k in ("strategy_id","net_pnl","net_return_pct","trade_count",
            "win_rate_pct","profit_factor","expectancy_per_trade","max_drawdown_pct","buy_and_hold_return_pct")})
    return {"comparison":results,"common_assumptions":{"initial_capital":initial_capital,"quantity":quantity,
        "side":side,"slippage_bps_per_side":slippage_bps,"fee_per_order":fee_per_order},
        "warning":"Same historical sample and cost assumptions; comparison is descriptive, not evidence of future performance."}


def parameter_sensitivity(df: pd.DataFrame, *, strategy: str="indicator_confluence",
                          initial_capital: float=100000.0, quantity: int=1, side: str="long_only",
                          slippage_values=(0.0,5.0,10.0,20.0), fee_values=(0.0,20.0,40.0)):
    """Grid of execution-cost assumptions; strategy rules remain fixed."""
    rows=[]
    for slip in slippage_values:
        for fee in fee_values:
            result=run_backtest(df,initial_capital=initial_capital,quantity=quantity,side=side,
                slippage_bps=float(slip),fee_per_order=float(fee),strategy=strategy)
            rows.append({"slippage_bps_per_side":float(slip),"fee_per_order":float(fee),
                "net_pnl":result["net_pnl"],"net_return_pct":result["net_return_pct"],
                "trade_count":result["trade_count"],"max_drawdown_pct":result["max_drawdown_pct"]})
    return {"strategy_id":strategy,"scenarios":rows,
        "warning":"Sensitivity grid varies execution costs only; it is not parameter optimization and does not model taxes or market impact."}


def monte_carlo_trade_sequences(trade_pnls, *, initial_capital: float=100000.0,
                                simulations: int=1000, seed: int=7):
    """Bootstrap completed net trade P&Ls with replacement; no new trades are forecast."""
    import random
    if initial_capital<=0: raise ValueError("initial_capital must be positive")
    if not 100<=simulations<=10000: raise ValueError("simulations must be between 100 and 10000")
    pnls=[float(x) for x in trade_pnls]
    if not pnls or len(pnls)>5000 or any(not math.isfinite(x) for x in pnls):
        raise ValueError("Between 1 and 5000 finite completed trade P&Ls are required")
    rng=random.Random(seed); finals=[]; drawdowns=[]
    for _ in range(simulations):
        equity=float(initial_capital); peak=equity; max_dd=0.0
        for _ in range(len(pnls)):
            equity+=rng.choice(pnls); peak=max(peak,equity)
            if peak>0: max_dd=max(max_dd,(peak-equity)/peak*100)
        finals.append(equity); drawdowns.append(max_dd)
    finals.sort(); drawdowns.sort()
    def percentile(values,p): return round(values[min(len(values)-1,int((len(values)-1)*p))],2)
    return {"simulations":simulations,"trades_per_path":len(pnls),"seed":seed,
        "final_equity_median":percentile(finals,.5),"final_equity_p05":percentile(finals,.05),
        "final_equity_p95":percentile(finals,.95),"max_drawdown_median_pct":percentile(drawdowns,.5),
        "max_drawdown_p95_pct":percentile(drawdowns,.95),
        "method":"Bootstrap with replacement from supplied historical net trade P&Ls; trade order is randomized.",
        "warning":"Monte Carlo scenarios resample past outcomes and are not forecasts. They cannot capture regime change, dependence, liquidity or tail events."}
