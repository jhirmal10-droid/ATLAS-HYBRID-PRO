import pandas as pd
import pytest
from atlas.backtest import _metrics, run_backtest


def test_metrics_empty():
    result = _metrics([])
    assert result["trades"] == 0
    assert result["expectancy_units"] == 0


def test_metrics_known_returns():
    result = _metrics([1.5, -1.0, 0.5, -1.0])
    assert result["trades"] == 4
    assert result["win_rate_pct"] == 50.0
    assert result["net_return_units"] == 0.0


def test_rejects_invalid_mode():
    df = pd.DataFrame({"open":[1]*220,"high":[2]*220,"low":[0.5]*220,
                       "close":[1]*220,"atr":[0.1]*220})
    with pytest.raises(ValueError):
        run_backtest(df, mode="binary")


def test_requires_minimum_history():
    df = pd.DataFrame({"open":[1]*100,"high":[2]*100,"low":[0.5]*100,
                       "close":[1]*100,"atr":[0.1]*100})
    with pytest.raises(ValueError):
        run_backtest(df)
