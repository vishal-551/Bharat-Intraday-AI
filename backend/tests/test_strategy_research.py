import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from app.strategy import build_signal
from app.research import _sentiment, _event_classification

def test_strategy_returns_observations_not_trade_instruction():
    rows = []
    for i in range(40):
        close = 100 + i * 0.25
        rows.append({"time": f"2026-12-25T09:{i%60:02d}:00+05:30",
                     "open": close - 0.1, "high": close + 0.3,
                     "low": close - 0.3, "close": close,
                     "volume": 1000 + i * 10})
    result = build_signal("NIFTY 50", pd.DataFrame(rows), "5m")
    assert result["symbol"] == "NIFTY 50"
    assert result["timeframe"] == "5m"
    assert "classification" in result
    assert "last_price" in result
    assert "observations" in result
    assert "BUY" not in result["classification"]
    assert "SELL" not in result["classification"]

def test_headline_tone_is_explicitly_heuristic():
    result = _sentiment("Company profit growth surges")
    assert result["label"] == "positive_tone"
    assert "not a validated" in result["note"]

from app.backtesting import run_backtest

def test_backtest_accounts_for_costs_and_returns_metrics():
    rows = []
    for i in range(80):
        close = 100 + (i * 0.35 if i < 40 else (14 - (i-40) * 0.25))
        rows.append({"open": close, "high": close + 0.5, "low": close - 0.5,
                     "close": close, "volume": 1000})
    result = run_backtest(pd.DataFrame(rows), initial_capital=50000,
                          quantity=2, slippage_bps=5, fee_per_order=10)
    assert result["trade_count"] >= 1
    assert "max_drawdown_pct" in result
    assert result["assumptions"]["slippage_bps_per_side"] == 5
    assert all("net_pnl" in trade for trade in result["trades"])

def test_backtest_rejects_invalid_side():
    rows = pd.DataFrame([{"open":100+i,"high":101+i,"low":99+i,"close":100+i} for i in range(40)])
    try:
        run_backtest(rows, side="buy")
        assert False, "invalid side should fail"
    except ValueError:
        assert True

def test_event_classification_is_caveated():
    result = _event_classification("RBI monetary policy decision and inflation data")
    assert "central_bank_policy" in result["event_categories"]
    assert "inflation_and_growth" in result["event_categories"]
    assert "not a verified" in result["classification_note"]


def test_event_classification_is_caveated():
    result = _event_classification("RBI announces policy rate decision")
    assert result["potential_market_relevance"] == "review_required"
    assert "not a verified" in result["classification_note"]


def test_backtest_supports_rsi_baseline_and_buy_hold_benchmark():
    rows = []
    for i in range(100):
        close = 100 + 8 * __import__("math").sin(i / 5)
        rows.append({"open": close, "high": close + 0.8, "low": close - 0.8,
                     "close": close, "volume": 1000})
    result = run_backtest(pd.DataFrame(rows), strategy="rsi_reversion")
    assert result["strategy_id"] == "rsi_reversion"
    assert "buy_and_hold_return_pct" in result
    assert "RSI 14 mean reversion" in result["strategy"]
