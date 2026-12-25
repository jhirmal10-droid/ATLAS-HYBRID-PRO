import pandas as pd
from atlas import backtest


def test_forex_stop_gap_uses_adverse_open_fill(monkeypatch):
    def force_up_signal(*args, **kwargs):
        return {
            "decision": "UP CANDIDATE",
            "engine": "test",
            "score": 90,
        }

    monkeypatch.setattr(backtest, "analyse", force_up_signal)
    n = 213
    df = pd.DataFrame({
        "open": [100.0] * n,
        "high": [100.5] * n,
        "low": [99.5] * n,
        "close": [100.0] * n,
        "atr": [1.0] * n,
    })
    # Signal is evaluated at row 210; row 211 is the entry candle.
    # Row 212 gaps below the 1.2 ATR stop, so the fill must be its open.
    df.loc[212, ["open", "high", "low", "close"]] = [97.0, 98.0, 96.0, 97.0]
    result = backtest.run_backtest(df, mode="forex")
    trade = result["trades"].iloc[0]
    assert trade["outcome"] == "STOP"
    assert trade["exit"] == 97.0
    assert trade["result_units"] < -1.0
