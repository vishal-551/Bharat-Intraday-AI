import numpy as np
import pandas as pd
import pytest
from app.backtesting import run_backtest, run_walk_forward


def candles(n=240):
    x=np.arange(n)
    close=100+0.08*x+2*np.sin(x/5)+0.7*np.sin(x/13)
    return pd.DataFrame({"open":close-0.15,"high":close+0.6,"low":close-0.6,
        "close":close,"volume":1000+((x%9)*350)})


def test_walk_forward_is_chronological_and_reports_holdout():
    result=run_walk_forward(candles())
    assert result["method"]=="chronological_holdout"
    assert "indicator_warmup" in result
    assert result["train_candles"]==168
    assert result["test_candles"]==72
    assert result["out_of_sample"]["trade_count"]>=0


def test_walk_forward_rejects_too_short_history():
    with pytest.raises(ValueError): run_walk_forward(candles(60))


def test_walk_forward_rejects_invalid_split():
    with pytest.raises(ValueError): run_walk_forward(candles(),train_fraction=0.9)


def test_confluence_backtest_exposes_diagnostics_and_costs():
    frame=candles()
    result=run_backtest(frame,strategy="indicator_confluence",slippage_bps=8,fee_per_order=15)
    assert result["strategy_id"]=="indicator_confluence"
    assert result["strategy_diagnostics"]["volume_confirmed_bars"]>0
    assert result["assumptions"]["slippage_bps_per_side"]==8
    assert result["assumptions"]["fee_per_order"]==15
    assert "net_pnl" in result and "max_drawdown_pct" in result
    assert all(t["costs"]>=30 for t in result["trades"])


def test_confluence_requires_volume_and_component_agreement():
    frame=candles()
    frame["volume"]=0
    result=run_backtest(frame,strategy="indicator_confluence")
    assert result["trade_count"]==0


def test_walk_forward_confluence_does_not_trade_during_warmup():
    frame=candles(240)
    split=int(len(frame)*0.7)
    result=run_walk_forward(frame,strategy="indicator_confluence")
    trades=result["out_of_sample"]["trades"]
    assert all(t["entry_bar"]>=split for t in trades)


def test_backtest_rejects_invalid_ohlc_range():
    frame=candles()
    frame.loc[10,"high"]=frame.loc[10,"low"]-1
    with pytest.raises(ValueError): run_backtest(frame)


def test_walk_forward_confluence_uses_same_fixed_rules_and_cost_model():
    frame=candles(260)
    result=run_walk_forward(frame,strategy="indicator_confluence",train_fraction=0.7,
        initial_capital=75000,quantity=2,side="long_short",slippage_bps=12,fee_per_order=18)
    assert result["method"]=="chronological_holdout"
    assert result["train"]["strategy_id"]=="indicator_confluence"
    assert result["out_of_sample"]["strategy_id"]=="indicator_confluence"
    assert result["out_of_sample"]["assumptions"]["slippage_bps_per_side"]==12
    assert result["out_of_sample"]["assumptions"]["fee_per_order"]==18
    split=int(len(frame)*0.7)
    assert all(t["entry_bar"]>=split for t in result["out_of_sample"]["trades"])
    assert result["out_of_sample"]["max_drawdown_pct"]>=0


def test_confluence_backtest_rejects_missing_volume_as_no_confirmed_entries():
    frame=candles(180).drop(columns=["volume"])
    result=run_backtest(frame,strategy="indicator_confluence")
    assert result["strategy_diagnostics"]["volume_confirmed_bars"]==0
    assert result["trade_count"]==0
