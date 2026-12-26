"""Chronological walk-forward evaluation helpers; no optimization on holdout data."""
import math
import pandas as pd
from atlas.backtest import run_backtest


def parse_timestamp_series(series):
    """Parse ISO timestamps or Unix epoch seconds/milliseconds into UTC."""
    if len(series) == 0:
        return pd.to_datetime(series, utc=True)
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return pd.to_datetime(series, utc=True, errors="coerce")
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().all():
        magnitude = float(numeric.abs().median())
        if magnitude >= 1e11:
            unit = "ms"
        elif magnitude >= 1e9:
            unit = "s"
        else:
            raise ValueError("Numeric timestamps must be Unix seconds or milliseconds.")
        return pd.to_datetime(numeric, unit=unit, utc=True, errors="coerce")
    return pd.to_datetime(series, utc=True, errors="coerce")


def validate_candles(df, interval_minutes, label="candles"):
    required = {"timestamp", "open", "high", "low", "close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{label}: missing columns {sorted(missing)}")
    out = df.copy()
    if out.empty:
        raise ValueError(f"{label}: no candle rows supplied")
    out["timestamp"] = parse_timestamp_series(out["timestamp"])
    if out["timestamp"].isna().any():
        raise ValueError(f"{label}: invalid timestamps found")
    if out["timestamp"].duplicated().any():
        raise ValueError(f"{label}: duplicate timestamps found")
    if not out["timestamp"].is_monotonic_increasing:
        raise ValueError(f"{label}: timestamps must be sorted ascending")
    misaligned = (
        ((out["timestamp"].dt.minute % interval_minutes) != 0).any()
        or (out["timestamp"].dt.second != 0).any()
        or (out["timestamp"].dt.microsecond != 0).any()
    )
    if misaligned:
        raise ValueError(f"{label}: candle OPEN timestamps must align to {interval_minutes}-minute boundaries")
    for col in ("open", "high", "low", "close"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    if out[["open", "high", "low", "close"]].isna().any().any():
        raise ValueError(f"{label}: missing or non-numeric OHLC values")
    if not all(math.isfinite(float(v)) for v in out[["open", "high", "low", "close"]].to_numpy().ravel()):
        raise ValueError(f"{label}: non-finite OHLC values found")
    if (out[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError(f"{label}: OHLC prices must be positive")
    if (out["high"] < out[["open", "close", "low"]].max(axis=1)).any():
        raise ValueError(f"{label}: high violates OHLC bounds")
    if (out["low"] > out[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError(f"{label}: low violates OHLC bounds")
    if "volume" in out.columns:
        out["volume"] = pd.to_numeric(out["volume"], errors="coerce")
        if (out["volume"].dropna() < 0).any():
            raise ValueError(f"{label}: negative volume found")
    gaps = out["timestamp"].diff().dt.total_seconds().div(interval_minutes * 60)
    gap_positions = gaps[gaps > 1.5].index
    gap_events = []
    for position in gap_positions:
        previous = out.loc[position - 1, "timestamp"]
        following = out.loc[position, "timestamp"]
        elapsed_minutes = (following - previous).total_seconds() / 60
        interval_bars = elapsed_minutes / interval_minutes
        # Conservative Dukascopy-style weekend heuristic. It only labels a
        # Friday-evening to Sunday-evening/Monday-early gap as a candidate;
        # it does not silently forgive other gaps or assert a broker calendar.
        weekend_candidate = (
            previous.weekday() == 4
            and (previous.hour * 60 + previous.minute) >= 19 * 60
            and (
                (following.weekday() == 6
                 and (following.hour * 60 + following.minute) >= 19 * 60)
                or
                (following.weekday() == 0
                 and (following.hour * 60 + following.minute) <= 2 * 60)
            )
        )
        classification = (
            "weekend_closure_candidate" if weekend_candidate
            else "unclassified_gap"
        )
        gap_events.append({
            "previous_candle_utc": previous.isoformat(),
            "next_candle_utc": following.isoformat(),
            "elapsed_minutes": round(elapsed_minutes, 2),
            "interval_bars": round(interval_bars, 2),
            "missing_bars": max(int(round(interval_bars)) - 1, 0),
            "classification": classification,
        })
    weekend_gaps = sum(g["classification"] == "weekend_closure_candidate" for g in gap_events)
    unclassified_gaps = len(gap_events) - weekend_gaps
    return {
        "rows": len(out),
        "start_utc": out["timestamp"].iloc[0].isoformat() if len(out) else None,
        "end_utc": out["timestamp"].iloc[-1].isoformat() if len(out) else None,
        "large_gaps": len(gap_events),
        "weekend_gap_candidates": weekend_gaps,
        "unclassified_gaps": unclassified_gaps,
        "largest_gap_bars": round(float(gaps[gaps > 1.5].max()), 2) if len(gap_events) else 0.0,
        "gap_events": gap_events,
        "note": (
            "Weekend labels are conservative candidates, not proof of an official "
            "market closure. Unclassified gaps require provider/session review. "
            "No missing candles are fabricated or filled."
        )
    }, out


def validate_timeframe_alignment(df5, df15):
    """Check whether M5 and M15 candle OPEN timestamps share the same UTC grid."""
    ts5 = pd.to_datetime(df5["timestamp"], utc=True)
    ts15 = pd.to_datetime(df15["timestamp"], utc=True)
    set5 = set(ts5)
    set15 = set(ts15)
    m15_opens_missing_from_m5 = sum(timestamp not in set5 for timestamp in ts15)
    parent_starts = ts5.dt.floor("15min")
    in_shared_span = (parent_starts >= ts15.min()) & (parent_starts <= ts15.max())
    unique_parents = set(parent_starts[in_shared_span])
    m5_parent_starts_missing_from_m15 = sum(timestamp not in set15 for timestamp in unique_parents)
    return {
        "m15_open_timestamps_missing_from_m5": int(m15_opens_missing_from_m5),
        "m5_15m_parent_starts_missing_from_m15": int(m5_parent_starts_missing_from_m15),
        "aligned": m15_opens_missing_from_m5 == 0 and m5_parent_starts_missing_from_m15 == 0,
        "note": (
            "Checks candle OPEN timestamp compatibility over the shared history. "
            "It does not prove price-feed equivalence or validate broker execution."
        )
    }


def chronological_windows(n_rows, development=0.60, validation=0.20):
    if not (0 < development < 1 and 0 < validation < 1 and development + validation < 1):
        raise ValueError("Split ratios must be positive and leave a final test segment.")
    if n_rows < 500:
        raise ValueError("At least 500 five-minute candles are required for three chronological periods.")
    dev_end = int(n_rows * development)
    val_end = int(n_rows * (development + validation))
    if dev_end <= 210 or val_end <= dev_end or n_rows <= val_end:
        raise ValueError("Not enough rows for warm-up and all chronological periods.")
    return {
        "development": (210, dev_end - 1),
        "validation": (dev_end, val_end - 1),
        "final_test": (val_end, n_rows - 1)
    }


def evaluate_walk_forward(enriched_5m, enriched_15m, mode="forex",
                          min_score=85, expiry_bars=1, payout=0.80,
                          stop_atr=1.2, target_atr=1.8,
                          adx_trend=22, adx_range=18,
                          cost_units=0.0, minimum_final_trades=200):
    """Evaluate fixed parameters on sequential dev/validation/final-test windows.

    Indicators must be calculated causally on the full chronological series.
    Prior rows are retained as warm-up context; only signals in each window
    are counted. Do not tune parameters using validation or final-test results.
    """
    if enriched_15m is None or len(enriched_15m) < 50:
        raise ValueError("At least 50 enriched 15-minute candles are required for EMA50 confirmation.")
    if "timestamp" not in enriched_5m or "timestamp" not in enriched_15m:
        raise ValueError("Both timeframes must contain candle OPEN timestamps.")
    windows = chronological_windows(len(enriched_5m))
    results = {}
    for name, (start, end) in windows.items():
        result = run_backtest(
            enriched_5m, mode=mode, min_score=min_score, expiry_bars=expiry_bars,
            payout=payout, stop_atr=stop_atr, target_atr=target_atr,
            adx_trend=adx_trend, adx_range=adx_range,
            higher_timeframe=enriched_15m,
            signal_start_index=start, signal_end_index=end,
            cost_units=cost_units
        )
        summary = dict(result["summary"])
        summary["signal_window_start_index"] = start
        summary["signal_window_end_index"] = end
        summary["sample_sufficient"] = (
            summary["trades"] >= minimum_final_trades if name == "final_test" else None
        )
        results[name] = {"summary": summary, "trades": result["trades"]}
    return {
        "windows": windows,
        "results": results,
        "minimum_final_trades": minimum_final_trades,
        "interpretation": (
            "Development may inform rule design. Validation checks the frozen rules. "
            "Final test is holdout evidence and must not be used to tune parameters. "
            "A small trade count is inconclusive; passing software tests is not proof of edge."
        )
    }
