import numpy as np
import pandas as pd
from atlas.engine import analyse


def _prepared_frame():
    n = 220
    return pd.DataFrame({
        "open": [2.4] * n,
        "high": [2.6] * n,
        "low": [2.3] * n,
        "close": [2.5] * n,
        "ema20": [2.0] * n,
        "ema50": [1.8] * n,
        "ema200": [1.5] * n,
        "rsi": [55.0] * n,
        "adx": [26.0] * n,
        "atr": [0.1] * n,
        "plus_di": [30.0] * n,
        "minus_di": [10.0] * n,
        "bb_upper": [3.0] * n,
        "bb_lower": [1.0] * n,
        "prev_swing_high": [np.nan] * n,
        "prev_swing_low": [np.nan] * n,
    })


def test_missing_15m_confirmation_means_wait():
    result = analyse(_prepared_frame())
    assert result["decision"] == "WAIT"
    assert "15-minute" in result["explanation"]


def test_bullish_15m_confirmation_allows_qualified_momentum_candidate():
    result = analyse(_prepared_frame(), higher_bull=True, higher_bear=False)
    assert result["decision"] == "UP CANDIDATE"
    assert result["engine"] == "EMA Momentum (VWAP unavailable)"
