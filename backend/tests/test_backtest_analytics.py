import numpy as np
import pandas as pd
import pytest

from app.backtesting import compare_strategies, parameter_sensitivity, monte_carlo_trade_sequences


def candles(n=220):
    x=np.arange(n)
    close=120+0.06*x+2.5*np.sin(x/6)+0.5*np.sin(x/17)
    return pd.DataFrame({"open":close-.1,"high":close+.7,"low":close-.7,
        "close":close,"volume":1200+(x%11)*260})


def test_strategy_comparison_uses_same_cost_assumptions():
    result=compare_strategies(candles(),initial_capital=80000,quantity=2,
        side="long_short",slippage_bps=9,fee_per_order=17)
    assert [x["strategy_id"] for x in result["comparison"]]==[
        "ema_crossover","rsi_reversion","indicator_confluence"]
    assert result["common_assumptions"]["slippage_bps_per_side"]==9
    assert all("max_drawdown_pct" in x for x in result["comparison"])


def test_sensitivity_grid_has_all_cost_combinations_and_nonnegative_costs():
    result=parameter_sensitivity(candles(),slippage_values=(0,10),fee_values=(0,25))
    assert len(result["scenarios"])==4
    assert {(x["slippage_bps_per_side"],x["fee_per_order"]) for x in result["scenarios"]}=={
        (0.0,0.0),(0.0,25.0),(10.0,0.0),(10.0,25.0)}
    assert all("net_pnl" in x and "max_drawdown_pct" in x for x in result["scenarios"])


def test_monte_carlo_is_reproducible_and_reports_percentiles():
    trades=[100,-50,80,-20,35]
    a=monte_carlo_trade_sequences(trades,initial_capital=10000,simulations=300,seed=42)
    b=monte_carlo_trade_sequences(trades,initial_capital=10000,simulations=300,seed=42)
    assert a==b
    assert a["simulations"]==300
    assert a["final_equity_p05"]<=a["final_equity_median"]<=a["final_equity_p95"]
    assert a["max_drawdown_p95_pct"]>=a["max_drawdown_median_pct"]


@pytest.mark.parametrize("kwargs",[
    {"initial_capital":0},{"simulations":99},{"simulations":10001}
])
def test_monte_carlo_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        monte_carlo_trade_sequences([10,-5],**kwargs)


def test_monte_carlo_rejects_empty_or_nonfinite_trade_history():
    with pytest.raises(ValueError): monte_carlo_trade_sequences([])
    with pytest.raises(ValueError): monte_carlo_trade_sequences([10,float("nan")])
