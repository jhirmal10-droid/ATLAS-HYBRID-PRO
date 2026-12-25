import pandas as pd
from atlas.indicators import add_indicators

def test_indicator_columns_exist():
    n = 260
    close = pd.Series([100 + i*0.05 for i in range(n)])
    df = pd.DataFrame({"open":close-0.02,"high":close+0.1,"low":close-0.1,"close":close,"volume":100})
    out = add_indicators(df)
    for col in ["ema20","ema50","ema200","rsi","adx","atr","bb_upper","bb_lower"]:
        assert col in out.columns
    assert out["ema200"].notna().sum() > 0
