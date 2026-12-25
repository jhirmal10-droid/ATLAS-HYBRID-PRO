import pandas as pd
from atlas.indicators import _rma


def test_wilder_rma_uses_simple_average_seed():
    source = pd.Series(range(1, 16), dtype=float)
    result = _rma(source, 14)
    assert result.iloc[:13].isna().all()
    assert result.iloc[13] == 7.5
    assert result.iloc[14] == (13 * 7.5 + 15) / 14
