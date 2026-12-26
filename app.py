import streamlit as st
import pandas as pd
from atlas.indicators import add_indicators
from atlas.engine import analyse
from atlas.evaluation import (
    evaluate_walk_forward, validate_candles, parse_timestamp_series,
    validate_timeframe_alignment,
)

st.set_page_config(page_title="ATLAS HYBRID PRO", page_icon="🧭", layout="wide")
st.title("🧭 ATLAS HYBRID PRO")
st.caption("Analysis-only prototype • No broker connection • No order execution")
st.warning("This prototype analyses uploaded candle data only. It does not connect to Olymptrade, fetch live prices, or place trades. Outputs are research, not financial advice.")

with st.sidebar:
    st.header("Configuration")
    min_score = st.slider("Minimum candidate score", 70, 100, 85)
    adx_trend = st.number_input("Trend ADX threshold", 15.0, 40.0, 22.0, 0.5)
    adx_range = st.number_input("Range ADX threshold", 5.0, 25.0, 18.0, 0.5)
    backtest_mode = st.selectbox("Backtest mode", ["forex", "fixed_time"])
    expiry_bars = st.number_input("Fixed-time expiry (5m bars)", 1, 12, 1)
    payout = st.slider("Fixed-time net payout assumption", 0.10, 1.00, 0.80, 0.05)
    cost_units = st.number_input("Estimated cost per trade (R / stake units)", 0.0, 5.0, 0.0, 0.01)
    st.caption("Costs are deducted in result units: R for Forex, stake units for Fixed Time. Do not leave at zero if real costs apply.")
    st.caption("Initial parameters only; not optimized or validated.")

def load_csv(file):
    df = pd.read_csv(file)
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = {"timestamp","open","high","low","close"} - set(df.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    df["timestamp"] = parse_timestamp_series(df["timestamp"])
    if df["timestamp"].isna().any():
        raise ValueError("Invalid or blank timestamps found. Correct the CSV instead of silently dropping rows.")
    df = df.sort_values("timestamp")
    if df["timestamp"].duplicated().any():
        raise ValueError("Duplicate candle timestamps found. Use one candle per timestamp.")
    for c in ["open","high","low","close","volume"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if df[["open","high","low","close"]].isna().any().any():
        raise ValueError("Missing or non-numeric OHLC values found. Correct the CSV instead of silently dropping rows.")
    df = df.reset_index(drop=True)
    if df.empty:
        raise ValueError("The CSV contains no valid candle rows.")
    if (df[["high","low","open","close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive.")
    if df.empty:
        raise ValueError("No valid candle rows remain after parsing.")
    if (df["high"] < df[["open","close","low"]].max(axis=1)).any():
        raise ValueError("Invalid OHLC row: high must be at least open, close, and low.")
    if (df["low"] > df[["open","close","high"]].min(axis=1)).any():
        raise ValueError("Invalid OHLC row: low must be at most open, close, and high.")
    if "volume" in df.columns and (df["volume"].dropna() < 0).any():
        raise ValueError("Volume cannot be negative.")
    return df.reset_index(drop=True)

st.markdown("Upload chronological 5-minute OHLC candles. Required columns: timestamp, open, high, low, close. Timestamps must represent candle OPEN times in UTC or include a timezone. Only completed candles are used, and a fully closed 15-minute candle is mandatory for signal confirmation. Volume is optional.")
f5 = st.file_uploader("5-minute OHLCV CSV", type=["csv"])
f15 = st.file_uploader("15-minute OHLC CSV (required for signals)", type=["csv"])
if f5:
    try:
        raw5 = load_csv(f5)
        # Ignore a still-forming 5m candle; decisions must use completed bars.
        now_utc = pd.Timestamp.now(tz="UTC")
        raw5 = raw5[raw5["timestamp"] + pd.Timedelta(minutes=5) <= now_utc].reset_index(drop=True)
        if raw5.empty:
            raise ValueError("No fully closed 5-minute candles are available in this file.")
        enriched = add_indicators(raw5)
        bull = bear = None
        raw15 = None
        h = None
        if f15:
            if "timestamp" not in raw5.columns:
                raise ValueError("A timestamp column is required to align 5-minute and 15-minute candles safely.")
            raw15 = load_csv(f15)
            if "timestamp" not in raw15.columns:
                raise ValueError("The 15-minute CSV must include timestamps.")
            h = add_indicators(raw15)
            # CSV timestamps are assumed to be candle OPEN times. Only use a 15m
            # candle whose close time is at or before the latest 5m candle close.
            signal_close = raw5.iloc[-1]["timestamp"] + pd.Timedelta(minutes=5)
            h_closed = h[h["timestamp"] + pd.Timedelta(minutes=15) <= signal_close]
            if h_closed.empty:
                raise ValueError("No fully closed 15-minute candle is available for the latest 5-minute signal.")
            latest15 = h_closed.iloc[-1]
            if pd.isna(latest15["ema20"]) or pd.isna(latest15["ema50"]):
                raise ValueError("Not enough 15-minute history to calculate EMA20/EMA50.")
            bull = bool(latest15["ema20"] > latest15["ema50"])
            bear = bool(latest15["ema20"] < latest15["ema50"])
        result = analyse(enriched, bull, bear, min_score, adx_trend, adx_range)
        a,b,c,d = st.columns(4)
        a.metric("Last close", f'{enriched.iloc[-1]["close"]:.5f}')
        b.metric("Market regime", result["regime"])
        c.metric("Best engine", result["engine"])
        d.metric("Candidate score", f'{result["score"]}/100')
        st.subheader("Assessment")
        st.write(result["explanation"])
        st.metric("Decision", result["decision"])
        st.dataframe(pd.DataFrame(result["engines"]), use_container_width=True, hide_index=True)
        cols = [c for c in ["timestamp","open","high","low","close","ema20","ema50","ema200","rsi","adx","atr","bb_upper","bb_lower","vwap"] if c in enriched.columns]
        st.subheader("Recent candles and indicators")
        st.dataframe(enriched[cols].tail(30), use_container_width=True, hide_index=True)
        st.download_button("Download analysed CSV", enriched.to_csv(index=False), "atlas_analysis.csv", "text/csv")

        st.divider()
        st.subheader("Chronological historical evaluation")
        st.write("The dataset is divided in time order: 60% development, 20% validation, 20% untouched final test. Earlier candles are retained only to warm up indicators; trades are counted only inside each period.")
        if st.button("Run 60 / 20 / 20 evaluation", type="primary"):
            if h is None:
                st.error("Upload the 15-minute CSV. Completed 15-minute confirmation is mandatory.")
            elif len(enriched) < 500:
                st.error("At least 500 five-minute candles are required for this evaluation.")
            else:
                try:
                    report5, clean5 = validate_candles(raw5, 5, "5-minute data")
                    report15, clean15 = validate_candles(raw15, 15, "15-minute data")
                    st.write(
                        "5-minute data quality",
                        {key: value for key, value in report5.items() if key != "gap_events"}
                    )
                    st.write(
                        "15-minute data quality",
                        {key: value for key, value in report15.items() if key != "gap_events"}
                    )
                    if report5["gap_events"]:
                        st.caption("5-minute large-gap details (UTC)")
                        st.dataframe(pd.DataFrame(report5["gap_events"]), use_container_width=True, hide_index=True)
                    if report15["gap_events"]:
                        st.caption("15-minute large-gap details (UTC)")
                        st.dataframe(pd.DataFrame(report15["gap_events"]), use_container_width=True, hide_index=True)
                    alignment = validate_timeframe_alignment(clean5, clean15)
                    st.write("M5 / M15 timestamp alignment", alignment)
                    unclassified_total = report5["unclassified_gaps"] + report15["unclassified_gaps"]
                    weekend_total = report5["weekend_gap_candidates"] + report15["weekend_gap_candidates"]
                    if unclassified_total:
                        st.warning(
                            f"{unclassified_total} large gaps remain unclassified across M5/M15. "
                            "Review their timestamps against the data provider's trading calendar "
                            "before trusting performance results."
                        )
                    elif weekend_total:
                        st.info(
                            f"{weekend_total} large gaps match the conservative weekend-closure "
                            "pattern. These are candidates, not verified broker-calendar closures."
                        )
                    else:
                        st.success("No large timestamp gaps were detected.")
                    if not alignment["aligned"]:
                        st.warning(
                            "M5/M15 candle OPEN timestamps do not fully align over their shared "
                            "history. Investigate provider/timezone differences and missing bars."
                        )
                    # Recalculate indicators from validated, chronological source data.
                    eval5 = add_indicators(clean5)
                    eval15 = add_indicators(clean15)
                    evaluation = evaluate_walk_forward(
                        eval5, eval15, mode=backtest_mode, min_score=min_score,
                        expiry_bars=int(expiry_bars), payout=payout,
                        adx_trend=adx_trend, adx_range=adx_range,
                        cost_units=cost_units, minimum_final_trades=200
                    )
                    for period in ("development", "validation", "final_test"):
                        st.markdown(f"**{period.replace('_', ' ').title()}**")
                        summary = evaluation["results"][period]["summary"]
                        st.dataframe(pd.DataFrame([summary]), use_container_width=True, hide_index=True)
                    final_summary = evaluation["results"]["final_test"]["summary"]
                    if final_summary["sample_sufficient"]:
                        st.success("Final test has at least 200 trades. Review expectancy, profit factor, drawdown and data costs before drawing conclusions.")
                    else:
                        st.warning(f"Final test has {final_summary['trades']} trades; at least 200 are required for the project's minimum sample-size gate. Treat the result as inconclusive.")
                    for period in ("development", "validation", "final_test"):
                        trades = evaluation["results"][period]["trades"]
                        if not trades.empty:
                            st.download_button(
                                f"Download {period.replace('_', ' ')} trades",
                                trades.to_csv(index=False),
                                f"atlas_{period}_trades.csv",
                                "text/csv"
                            )
                    st.caption(evaluation["interpretation"])
                except Exception as backtest_error:
                    st.error(f"Historical evaluation failed: {backtest_error}")
    except Exception as exc:
        st.error(f"Could not analyse this file: {exc}")
else:
    st.info("Upload historical candle data to begin. No fabricated sample prices are used.")
    st.code("timestamp,open,high,low,close,volume\n2026-01-01 10:00:00,1.1000,1.1010,1.0990,1.1005,120")
