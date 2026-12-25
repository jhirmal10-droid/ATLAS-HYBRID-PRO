import pandas as pd
from atlas.backtest import _align_higher_timeframe


def test_15m_context_is_used_only_after_15m_candle_closes():
    five = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-01 10:00:00+00:00",
            "2026-01-01 10:05:00+00:00",
            "2026-01-01 10:10:00+00:00",
            "2026-01-01 10:15:00+00:00",
        ])
    })
    fifteen = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-01 10:00:00+00:00",
            "2026-01-01 10:15:00+00:00",
        ]),
        "ema20": [2.0, 1.0],
        "ema50": [1.0, 2.0],
    })
    bull, bear = _align_higher_timeframe(five, fifteen)
    assert bull[0] is None
    assert bull[1] is None
    assert bull[2] is True
    assert bear[2] is False
    assert bull[3] is True
    assert bear[3] is False


def test_missing_15m_context_never_confirms_a_direction():
    five = pd.DataFrame({"timestamp": pd.to_datetime(["2026-01-01 10:00:00+00:00"])})
    bull, bear = _align_higher_timeframe(five, None)
    assert bull == [None]
    assert bear == [None]
