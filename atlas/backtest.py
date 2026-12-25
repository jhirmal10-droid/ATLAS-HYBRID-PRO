"""Conservative, candle-close backtesting for ATLAS HYBRID PRO.

Signals are evaluated only after a candle closes. Entries occur at the next
candle open. When both Forex stop and target are touched in one candle, the
stop is assumed to have been hit first. This is deliberately pessimistic.
"""
import math
import pandas as pd
from atlas.engine import analyse


def _metrics(returns):
    values = [float(x) for x in returns]
    if not values:
        return {"trades": 0, "win_rate_pct": 0.0, "net_return_units": 0.0,
                "expectancy_units": 0.0, "profit_factor": None,
                "max_drawdown_units": 0.0}
    wins = [x for x in values if x > 0]
    losses = [x for x in values if x < 0]
    equity = peak = 0.0
    max_dd = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    return {
        "trades": len(values),
        "win_rate_pct": round(100 * len(wins) / len(values), 2),
        "net_return_units": round(sum(values), 4),
        "expectancy_units": round(sum(values) / len(values), 4),
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss else (None if not wins else "infinite"),
        "max_drawdown_units": round(max_dd, 4),
    }


def _align_higher_timeframe(enriched, higher_timeframe):
    """Return 15m trend booleans aligned only after each 15m candle has closed.

    Both timestamp columns must be candle OPEN times and timezone-compatible.
    """
    if higher_timeframe is None:
        return [None] * len(enriched), [None] * len(enriched)
    if "timestamp" not in enriched or "timestamp" not in higher_timeframe:
        raise ValueError("5m and 15m data both require timestamp columns.")
    five_times = pd.to_datetime(enriched["timestamp"], utc=True, errors="coerce")
    fifteen_times = pd.to_datetime(higher_timeframe["timestamp"], utc=True, errors="coerce")
    if five_times.isna().any() or fifteen_times.isna().any():
        raise ValueError("5m and 15m timestamps must all be valid.")
    if five_times.duplicated().any() or fifteen_times.duplicated().any():
        raise ValueError("Duplicate timestamps are not allowed in 5m or 15m data.")
    if not five_times.is_monotonic_increasing or not fifteen_times.is_monotonic_increasing:
        raise ValueError("5m and 15m data must be sorted chronologically.")
    needed = {"ema20", "ema50", "timestamp"}
    if not needed.issubset(higher_timeframe.columns):
        raise ValueError("higher_timeframe must be enriched with EMA20 and EMA50.")
    left = pd.DataFrame({
        "_index": range(len(enriched)),
        "_signal_close": pd.to_datetime(enriched["timestamp"], utc=True) + pd.Timedelta(minutes=5)
    }).sort_values("_signal_close")
    right = pd.DataFrame({
        "_15m_close": pd.to_datetime(higher_timeframe["timestamp"], utc=True) + pd.Timedelta(minutes=15),
        "_ema20": higher_timeframe["ema20"].to_numpy(),
        "_ema50": higher_timeframe["ema50"].to_numpy()
    }).dropna(subset=["_ema20", "_ema50"]).sort_values("_15m_close")
    aligned = pd.merge_asof(left, right, left_on="_signal_close", right_on="_15m_close",
                            direction="backward", allow_exact_matches=True).sort_values("_index")
    bull = (aligned["_ema20"] > aligned["_ema50"]).where(aligned["_ema20"].notna(), None).tolist()
    bear = (aligned["_ema20"] < aligned["_ema50"]).where(aligned["_ema20"].notna(), None).tolist()
    return bull, bear


def run_backtest(enriched, mode="forex", min_score=85, expiry_bars=1,
                 payout=0.80, stop_atr=1.2, target_atr=1.8,
                 adx_trend=22, adx_range=18, higher_timeframe=None):
    """Run a single-position-at-a-time backtest on an enriched 5m DataFrame.

    Forex returns are expressed in R multiples (one initial risk unit).
    Fixed-time returns are expressed in stake units, using the supplied
    decimal payout (e.g. 0.80 means +0.80 on a win, -1.0 on a loss).
    """
    mode = str(mode).lower().strip()
    if mode not in {"forex", "fixed_time"}:
        raise ValueError("mode must be 'forex' or 'fixed_time'")
    if len(enriched) < 212:
        raise ValueError("At least 212 enriched candles are required.")
    if not isinstance(expiry_bars, int) or expiry_bars < 1:
        raise ValueError("expiry_bars must be a positive integer")
    if not (0 <= min_score <= 100):
        raise ValueError("min_score must be between 0 and 100")
    if not (0 < payout <= 1.0):
        raise ValueError("payout must be between 0 and 1")
    if stop_atr <= 0 or target_atr <= 0:
        raise ValueError("ATR stop and target multipliers must be positive")

    required = {"open", "high", "low", "close", "atr"}
    missing = required - set(enriched.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    for col in ("open", "high", "low", "close", "atr"):
        if not pd.api.types.is_numeric_dtype(enriched[col]):
            raise ValueError(f"{col} must be numeric.")
    if enriched[["open", "high", "low", "close"]].isna().any().any():
        raise ValueError("OHLC data contains missing values.")
    if (enriched["high"] < enriched[["open", "close", "low"]].max(axis=1)).any():
        raise ValueError("Invalid OHLC data: high is below another candle price.")
    if (enriched["low"] > enriched[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError("Invalid OHLC data: low is above another candle price.")

    higher_bull, higher_bear = _align_higher_timeframe(enriched, higher_timeframe)
    trades = []
    i = 210
    # A signal on i enters at i+1; fixed-time expiry exits at i+expiry_bars.
    last_signal_index = len(enriched) - 2 if mode == "forex" else len(enriched) - expiry_bars - 1
    while i <= last_signal_index:
        history = enriched.iloc[:i + 1]
        result = analyse(history, higher_bull=higher_bull[i], higher_bear=higher_bear[i],
                         min_score=min_score, adx_trend=adx_trend, adx_range=adx_range)
        direction = result["decision"].split()[0] if result["decision"].endswith("CANDIDATE") else None
        if direction not in {"UP", "DOWN"}:
            i += 1
            continue

        entry_i = i + 1
        entry = float(enriched.iloc[entry_i]["open"])
        atr = float(enriched.iloc[i]["atr"])
        if not math.isfinite(entry) or entry <= 0:
            i += 1
            continue
        if not math.isfinite(atr) or atr <= 0:
            i += 1
            continue

        record = {"signal_index": i, "entry_index": entry_i,
                  "direction": direction, "engine": result["engine"],
                  "score": result["score"], "entry": entry}
        if mode == "fixed_time":
            exit_i = entry_i + expiry_bars - 1
            if exit_i >= len(enriched):
                break
            exit_price = float(enriched.iloc[exit_i]["close"])
            won = exit_price > entry if direction == "UP" else exit_price < entry
            ret = payout if won else (-1.0 if exit_price != entry else 0.0)
            record.update({"exit_index": exit_i, "exit": exit_price,
                           "result_units": ret, "outcome": "WIN" if ret > 0 else ("LOSS" if ret < 0 else "TIE")})
            i = exit_i + 1
        else:
            risk = atr * stop_atr
            stop = entry - risk if direction == "UP" else entry + risk
            target = entry + atr * target_atr if direction == "UP" else entry - atr * target_atr
            exit_i, exit_price, ret, outcome = None, None, None, "END_OF_DATA"
            for j in range(entry_i, len(enriched)):
                candle = enriched.iloc[j]
                candle_open = float(candle["open"])
                if direction == "UP":
                    hit_stop = float(candle["low"]) <= stop
                    hit_target = float(candle["high"]) >= target
                    stop_fill = min(stop, candle_open)  # adverse gap through stop
                else:
                    hit_stop = float(candle["high"]) >= stop
                    hit_target = float(candle["low"]) <= target
                    stop_fill = max(stop, candle_open)  # adverse gap through stop
                if hit_stop:  # pessimistic if both levels are touched in the same candle
                    exit_i, exit_price, ret, outcome = j, stop_fill, (stop_fill-entry if direction == "UP" else entry-stop_fill) / risk, "STOP"
                    break
                if hit_target:
                    exit_i, exit_price, ret, outcome = j, target, target_atr / stop_atr, "TARGET"
                    break
            if exit_i is None:
                exit_i = len(enriched) - 1
                exit_price = float(enriched.iloc[exit_i]["close"])
                signed = (exit_price - entry) if direction == "UP" else (entry - exit_price)
                ret, outcome = signed / risk, "END_OF_DATA"
            record.update({"exit_index": exit_i, "exit": exit_price,
                           "stop": stop, "target": target,
                           "result_units": ret, "outcome": outcome})
            i = exit_i + 1
        trades.append(record)

    summary = _metrics([t["result_units"] for t in trades])
    summary["mode"] = mode
    summary["return_unit"] = "R" if mode == "forex" else "stake units"
    summary["assumptions"] = (
        "Signal at completed candle close; entry at next open; one position at a time; "
        "no spread, commission, slippage, gaps, or financing costs. Forex same-candle "
        "stop/target ambiguity is resolved against the strategy."
    )
    return {"summary": summary, "trades": pd.DataFrame(trades)}
