import pandas as pd
import pytest
from atlas.evaluation import chronological_windows, validate_candles, evaluate_walk_forward


def test_chronological_windows_are_sequential_and_non_overlapping():
    windows = chronological_windows(1000)
    assert windows["development"] == (210, 599)
    assert windows["validation"] == (600, 799)
    assert windows["final_test"] == (800, 999)


def test_chronological_windows_reject_short_history():
    with pytest.raises(ValueError):
        chronological_windows(499)


def test_validate_candles_reports_gaps_without_rejecting_session_breaks():
    df = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-01 00:00:00+00:00",
            "2026-01-01 00:05:00+00:00",
            "2026-01-01 00:20:00+00:00",
        ]),
        "open": [1.0, 1.1, 1.2],
        "high": [1.1, 1.2, 1.3],
        "low": [0.9, 1.0, 1.1],
        "close": [1.05, 1.15, 1.25],
    })
    report, clean = validate_candles(df, 5, "5m")
    assert len(clean) == 3
    assert report["large_gaps"] == 1
    assert report["largest_gap_bars"] == 3.0


def test_validate_candles_rejects_duplicate_timestamps():
    df = pd.DataFrame({
        "timestamp": pd.to_datetime(["2026-01-01", "2026-01-01"]),
        "open": [1.0, 1.0], "high": [1.1, 1.1],
        "low": [0.9, 0.9], "close": [1.0, 1.0],
    })
    with pytest.raises(ValueError):
        validate_candles(df, 5, "5m")


def test_walk_forward_passes_non_overlapping_signal_windows(monkeypatch):
    import atlas.evaluation as evaluation

    seen = []
    def fake_backtest(data, **kwargs):
        seen.append((kwargs["signal_start_index"], kwargs["signal_end_index"]))
        return {"summary": {"trades": 0, "win_rate_pct": 0.0,
                            "net_return_units": 0.0, "expectancy_units": 0.0,
                            "profit_factor": None, "max_drawdown_units": 0.0},
                "trades": pd.DataFrame()}

    monkeypatch.setattr(evaluation, "run_backtest", fake_backtest)
    data = pd.DataFrame({
        "close": range(1000),
        "timestamp": pd.date_range("2026-01-01", periods=1000, freq="5min", tz="UTC")
    })
    higher = pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=334, freq="15min", tz="UTC")
    })
    result = evaluate_walk_forward(data, higher, minimum_final_trades=200)
    assert seen == [(210, 599), (600, 799), (800, 999)]
    assert result["results"]["final_test"]["summary"]["sample_sufficient"] is False


def test_validate_candles_rejects_misaligned_bar_open():
    df = pd.DataFrame({
        "timestamp": pd.to_datetime(["2026-01-01 00:01:00+00:00"]),
        "open": [1.0], "high": [1.1], "low": [0.9], "close": [1.0],
    })
    with pytest.raises(ValueError, match="align"):
        validate_candles(df, 5, "5m")


def test_validate_candles_rejects_empty_data():
    df = pd.DataFrame(columns=["timestamp", "open", "high", "low", "close"])
    with pytest.raises(ValueError, match="no candle rows"):
        validate_candles(df, 5, "5m")


def test_parse_unix_milliseconds_as_utc():
    from atlas.evaluation import parse_timestamp_series
    parsed = parse_timestamp_series(pd.Series([1767225600000]))
    assert parsed.iloc[0] == pd.Timestamp("2026-01-01 00:00:00", tz="UTC")


def test_parse_iso_timestamp_as_utc():
    from atlas.evaluation import parse_timestamp_series
    parsed = parse_timestamp_series(pd.Series(["2026-01-01 00:00:00+00:00"]))
    assert parsed.iloc[0] == pd.Timestamp("2026-01-01 00:00:00", tz="UTC")


def test_parse_existing_utc_datetime_without_reinterpreting_nanoseconds():
    from atlas.evaluation import parse_timestamp_series
    original = pd.Series(pd.date_range("2026-01-01", periods=2, freq="5min", tz="UTC"))
    parsed = parse_timestamp_series(original)
    assert parsed.equals(original)


def test_validate_candles_classifies_friday_to_sunday_gap_as_weekend_candidate():
    df = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-02 20:55:00+00:00",
            "2026-01-04 21:00:00+00:00",
        ]),
        "open": [1.0, 1.1], "high": [1.1, 1.2],
        "low": [0.9, 1.0], "close": [1.05, 1.15],
    })
    report, clean = validate_candles(df, 5, "5m")
    assert len(clean) == 2
    assert report["large_gaps"] == 1
    assert report["weekend_gap_candidates"] == 1
    assert report["unclassified_gaps"] == 0
    assert report["gap_events"][0]["classification"] == "weekend_closure_candidate"


def test_validate_candles_keeps_weekday_gap_unclassified():
    df = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-05 10:00:00+00:00",
            "2026-01-05 10:20:00+00:00",
        ]),
        "open": [1.0, 1.1], "high": [1.1, 1.2],
        "low": [0.9, 1.0], "close": [1.05, 1.15],
    })
    report, _ = validate_candles(df, 5, "5m")
    assert report["weekend_gap_candidates"] == 0
    assert report["unclassified_gaps"] == 1
    assert report["gap_events"][0]["missing_bars"] == 3


def test_validate_timeframe_alignment_detects_missing_m15_parent():
    from atlas.evaluation import validate_timeframe_alignment
    m5 = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-05 10:00:00+00:00",
            "2026-01-05 10:05:00+00:00",
            "2026-01-05 10:10:00+00:00",
            "2026-01-05 10:15:00+00:00",
        ])
    })
    m15 = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-05 10:00:00+00:00",
            "2026-01-05 10:15:00+00:00",
        ])
    })
    result = validate_timeframe_alignment(m5, m15)
    assert result["aligned"] is True


def test_validate_timeframe_alignment_flags_missing_m15_parent():
    from atlas.evaluation import validate_timeframe_alignment
    m5 = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-05 10:00:00+00:00",
            "2026-01-05 10:05:00+00:00",
            "2026-01-05 10:10:00+00:00",
            "2026-01-05 10:15:00+00:00",
            "2026-01-05 10:20:00+00:00",
            "2026-01-05 10:25:00+00:00",
            "2026-01-05 10:30:00+00:00",
        ])
    })
    m15 = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2026-01-05 10:00:00+00:00",
            "2026-01-05 10:30:00+00:00",
        ])
    })
    result = validate_timeframe_alignment(m5, m15)
    assert result["aligned"] is False
    assert result["m5_15m_parent_starts_missing_from_m15"] == 1
