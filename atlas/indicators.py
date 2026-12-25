import numpy as np
import pandas as pd

def _rma(s, n):
    """Wilder's smoothed moving average with an SMA seed."""
    values = pd.to_numeric(s, errors="coerce").to_numpy(dtype=float)
    output = np.full(len(values), np.nan, dtype=float)
    valid = np.flatnonzero(np.isfinite(values))
    if len(valid) < n:
        return pd.Series(output, index=s.index)
    seed_positions = valid[:n]
    last_seed = int(seed_positions[-1])
    previous = float(np.mean(values[seed_positions]))
    output[last_seed] = previous
    for i in range(last_seed + 1, len(values)):
        if np.isfinite(values[i]):
            previous = ((n - 1) * previous + values[i]) / n
        output[i] = previous
    return pd.Series(output, index=s.index)

def add_indicators(source):
    df = source.copy()
    close, high, low = df["close"], df["high"], df["low"]
    for n in (20, 50, 200):
        df[f"ema{n}"] = close.ewm(span=n, adjust=False, min_periods=n).mean()

    delta = close.diff()
    gain, loss = delta.clip(lower=0), -delta.clip(upper=0)
    avg_gain, avg_loss = _rma(gain, 14), _rma(loss, 14)
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))
    df.loc[(avg_loss == 0) & (avg_gain > 0), "rsi"] = 100
    df.loc[(avg_loss == 0) & (avg_gain == 0), "rsi"] = 50

    prev_close = close.shift(1)
    tr = pd.concat([(high-low), (high-prev_close).abs(), (low-prev_close).abs()], axis=1).max(axis=1)
    df["atr"] = _rma(tr, 14)
    up, down = high.diff(), -low.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    plus_di = 100 * _rma(plus_dm, 14) / df["atr"].replace(0, np.nan)
    minus_di = 100 * _rma(minus_dm, 14) / df["atr"].replace(0, np.nan)
    dx = 100 * (plus_di-minus_di).abs() / (plus_di+minus_di).replace(0, np.nan)
    df["plus_di"], df["minus_di"] = plus_di, minus_di
    df["adx"] = _rma(dx, 14)

    mid = close.rolling(20, min_periods=20).mean()
    sd = close.rolling(20, min_periods=20).std(ddof=0)
    df["bb_mid"], df["bb_upper"], df["bb_lower"] = mid, mid+2*sd, mid-2*sd
    df["bb_width"] = (df["bb_upper"]-df["bb_lower"]) / mid.replace(0, np.nan)

    if "volume" in df.columns:
        typical = (high+low+close)/3
        if "timestamp" in df.columns:
            day = df["timestamp"].dt.date
            pv = typical * df["volume"].fillna(0)
            df["vwap"] = pv.groupby(day).cumsum() / df["volume"].fillna(0).groupby(day).cumsum().replace(0, np.nan)
        else:
            df["vwap"] = (typical*df["volume"].fillna(0)).cumsum() / df["volume"].fillna(0).cumsum().replace(0, np.nan)
    else:
        df["vwap"] = np.nan

    # Pivot values are shifted by five bars so the pivot is not known prematurely.
    w = 5
    roll_hi = high.rolling(2*w+1, center=True).max()
    roll_lo = low.rolling(2*w+1, center=True).min()
    df["confirmed_swing_high"] = high.where(high.eq(roll_hi)).shift(w).ffill()
    df["confirmed_swing_low"] = low.where(low.eq(roll_lo)).shift(w).ffill()
    df["prev_swing_high"] = df["confirmed_swing_high"].shift(1)
    df["prev_swing_low"] = df["confirmed_swing_low"].shift(1)
    return df
