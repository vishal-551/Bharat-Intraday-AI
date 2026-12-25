"""Deterministic, no-lookahead EMA crossover backtest for research only."""
from __future__ import annotations
import math
import pandas as pd

def run_backtest(df: pd.DataFrame, *, initial_capital: float = 100000.0,
                 quantity: int = 1, side: str = "long_only",
                 slippage_bps: float = 5.0, fee_per_order: float = 20.0,
                 strategy: str = "ema_crossover"):
    required = {"open", "high", "low", "close"}
    if not required.issubset(df.columns):
        raise ValueError("OHLC candles required")
    if len(df) < 30:
        raise ValueError("At least 30 candles are required")
    if initial_capital <= 0 or quantity < 1 or slippage_bps < 0 or fee_per_order < 0:
        raise ValueError("Capital and quantity must be positive; costs cannot be negative")
    if side not in {"long_only", "long_short"}:
        raise ValueError("side must be long_only or long_short")
    if strategy not in {"ema_crossover", "rsi_reversion"}:
        raise ValueError("strategy must be ema_crossover or rsi_reversion")
    d = df.copy().reset_index(drop=True)
    for col in ("open", "high", "low", "close"):
        d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
    if len(d) < 30 or (d[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Insufficient valid positive-price candles")
    d["ema9"] = d.close.ewm(span=9, adjust=False).mean()
    d["ema20"] = d.close.ewm(span=20, adjust=False).mean()
    delta = d.close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = -delta.clip(upper=0).rolling(14).mean()
    rs = gain / loss.replace(0, float("nan"))
    d["rsi14"] = 100 - (100 / (1 + rs))
    if strategy == "ema_crossover":
        d["regime"] = d.ema9.gt(d.ema20).map({True: 1, False: -1})
    else:
        d["regime"] = 0
        d.loc[d.rsi14 <= 30, "regime"] = 1
        d.loc[d.rsi14 >= 70, "regime"] = -1
    slip = slippage_bps / 10000.0
    trades, equity = [], float(initial_capital)
    curve = [{"bar": 0, "equity": round(equity, 2)}]
    position = 0
    entry = None
    entry_bar = None
    entry_cost = 0.0
    for i in range(1, len(d) - 1):
        previous, current = int(d.regime.iloc[i-1]), int(d.regime.iloc[i])
        desired = (1 if current == 1 else (-1 if side == "long_short" and current == -1 else 0))
        # Crosses are known only at candle close; execute at the next candle open.
        if desired != position and (previous != current or (position and desired == 0)):
            px = float(d.open.iloc[i+1])
            if position:
                exit_px = px * (1 - slip if position == 1 else 1 + slip)
                gross = (exit_px - entry) * quantity * position
                exit_cost = fee_per_order
                net = gross - entry_cost - exit_cost
                equity += net
                trades.append({"entry_bar": entry_bar, "exit_bar": i+1,
                    "direction": "long" if position == 1 else "short",
                    "entry_price": round(entry, 4), "exit_price": round(exit_px, 4),
                    "quantity": quantity, "gross_pnl": round(gross, 2),
                    "costs": round(entry_cost + exit_cost, 2), "net_pnl": round(net, 2),
                    "return_pct_on_entry_notional": round(net/(entry*quantity)*100, 4)})
                position, entry, entry_bar, entry_cost = 0, None, None, 0.0
            if desired:
                entry = px * (1 + slip if desired == 1 else 1 - slip)
                entry_bar = i+1
                entry_cost = fee_per_order
                position = desired
        mark = float(d.close.iloc[i+1])
        unrealised = ((mark-entry) * quantity * position - entry_cost) if position else 0.0
        curve.append({"bar": i+1, "equity": round(equity + unrealised, 2)})
    # Close any remaining position at the final available candle close.
    if position:
        px = float(d.close.iloc[-1])
        exit_px = px * (1 - slip if position == 1 else 1 + slip)
        gross = (exit_px - entry) * quantity * position
        net = gross - entry_cost - fee_per_order
        equity += net
        trades.append({"entry_bar": entry_bar, "exit_bar": len(d)-1,
            "direction": "long" if position == 1 else "short",
            "entry_price": round(entry, 4), "exit_price": round(exit_px, 4),
            "quantity": quantity, "gross_pnl": round(gross, 2),
            "costs": round(entry_cost + fee_per_order, 2), "net_pnl": round(net, 2),
            "return_pct_on_entry_notional": round(net/(entry*quantity)*100, 4)})
        curve[-1] = {"bar": len(d)-1, "equity": round(equity, 2)}
    pnls = [t["net_pnl"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    peak, max_dd = float(initial_capital), 0.0
    for point in curve:
        peak = max(peak, point["equity"])
        if peak > 0:
            max_dd = max(max_dd, (peak - point["equity"])/peak*100)
    gross_profit, gross_loss = sum(wins), abs(sum(losses))
    return {
        "strategy": ("EMA 9/20 crossover" if strategy == "ema_crossover" else "RSI 14 mean reversion: enter at <=30 / >=70, exit on neutral; close-confirmed, next-open execution"),
        "strategy_id": strategy,
        "side": side, "initial_capital": round(initial_capital, 2),
        "final_equity": round(equity, 2), "net_pnl": round(equity-initial_capital, 2),
        "net_return_pct": round((equity/initial_capital-1)*100, 3),
        "trade_count": len(trades), "win_rate_pct": round(len(wins)/len(trades)*100, 2) if trades else 0,
        "profit_factor": round(gross_profit/gross_loss, 3) if gross_loss else (None if not gross_profit else "infinite_no_losses"),
        "expectancy_per_trade": round(sum(pnls)/len(pnls), 2) if trades else 0,
        "max_drawdown_pct": round(max_dd, 3),
        "assumptions": {"quantity": quantity, "slippage_bps_per_side": slippage_bps,
                        "fee_per_order": fee_per_order, "taxes_and_exchange_charges": "not modelled; configure fee_per_order as a conservative all-in estimate"},
        "buy_and_hold_return_pct": round((float(d.close.iloc[-1]) / float(d.close.iloc[0]) - 1) * 100, 3),
        "equity_curve": curve, "trades": trades,
        "limitations": "Historical simulation only. Drawdown uses a bar-by-bar marked-to-market equity curve. No dividends, taxes, margin, market impact, partial fills or survivorship adjustment. EMA crossover is a baseline, not a validated edge. Free Yahoo candles may be incomplete or adjusted. Validate out of sample before drawing conclusions."
    }


def run_walk_forward(df: pd.DataFrame, *, train_fraction: float = 0.7,
                     initial_capital: float = 100000.0, quantity: int = 1,
                     side: str = "long_only", slippage_bps: float = 5.0,
                     fee_per_order: float = 20.0, strategy: str = "ema_crossover"):
    """Chronological holdout evaluation; strategy parameters are fixed, never fit on test data."""
    if not 0.5 <= train_fraction <= 0.85:
        raise ValueError("train_fraction must be between 0.50 and 0.85")
    if len(df) < 80:
        raise ValueError("At least 80 candles are required for a train/test split")
    split = int(len(df) * train_fraction)
    train = df.iloc[:split].copy().reset_index(drop=True)
    test = df.iloc[split:].copy().reset_index(drop=True)
    common = dict(initial_capital=initial_capital, quantity=quantity, side=side,
                  slippage_bps=slippage_bps, fee_per_order=fee_per_order, strategy=strategy)
    train_result = run_backtest(train, **common)
    test_result = run_backtest(test, **common)
    return {
        "method": "chronological_holdout",
        "train_fraction": train_fraction,
        "train_candles": len(train),
        "test_candles": len(test),
        "train": train_result,
        "out_of_sample": test_result,
        "interpretation": "The test period occurs strictly after the training period. EMA parameters are fixed rather than optimised. This is a single holdout, not proof of a durable edge; repeat across market regimes and symbols.",
    }
