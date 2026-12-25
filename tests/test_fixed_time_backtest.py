import pandas as pd
from atlas import backtest


def test_fixed_time_expiry_one_exits_on_entry_candle_close(monkeypatch):
    def force_up_signal(*args, **kwargs):
        return {"decision": "UP CANDIDATE", "engine": "test", "score": 90}

    monkeypatch.setattr(backtest, "analyse", force_up_signal)
    n = 213
    df = pd.DataFrame({
        "open": [100.0] * n,
        "high": [100.5] * n,
        "low": [99.5] * n,
        "close": [100.0] * n,
        "atr": [1.0] * n,
    })
    df.loc[211, ["open", "high", "low", "close"]] = [100.0, 101.0, 99.8, 100.8]
    result = backtest.run_backtest(df, mode="fixed_time", expiry_bars=1, payout=0.80)
    assert len(result["trades"]) == 1
    trade = result["trades"].iloc[0]
    assert trade["exit_index"] == 211
    assert trade["outcome"] == "WIN"
    assert trade["result_units"] == 0.80
