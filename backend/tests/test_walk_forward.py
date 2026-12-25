import numpy as np
import pandas as pd
import pytest
from app.backtesting import run_walk_forward

def candles(n=120):
    close = np.linspace(100, 130, n) + np.sin(np.arange(n) / 3)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close})

def test_walk_forward_is_chronological_and_reports_holdout():
    result = run_walk_forward(candles())
    assert result["method"] == "chronological_holdout"
    assert result["train_candles"] == 84
    assert result["test_candles"] == 36
    assert "out_of_sample" in result

def test_walk_forward_rejects_too_short_history():
    with pytest.raises(ValueError):
        run_walk_forward(candles(60))

def test_walk_forward_rejects_invalid_split():
    with pytest.raises(ValueError):
        run_walk_forward(candles(), train_fraction=0.9)
