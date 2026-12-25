import streamlit as st
import pandas as pd
from atlas.indicators import add_indicators
from atlas.engine import analyse

st.set_page_config(page_title="ATLAS HYBRID PRO", page_icon="🧭", layout="wide")
st.title("🧭 ATLAS HYBRID PRO")
st.caption("Analysis-only prototype • No broker connection • No order execution")
st.warning("This prototype analyses uploaded candle data only. It does not connect to Olymptrade, fetch live prices, or place trades. Outputs are research, not financial advice.")

with st.sidebar:
    st.header("Configuration")
    min_score = st.slider("Minimum candidate score", 70, 100, 85)
    adx_trend = st.number_input("Trend ADX threshold", 15.0, 40.0, 22.0, 0.5)
    adx_range = st.number_input("Range ADX threshold", 5.0, 25.0, 18.0, 0.5)
    st.caption("Initial parameters only; not optimized or validated.")

def load_csv(file):
    df = pd.read_csv(file)
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = {"open","high","low","close"} - set(df.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
        df = df.dropna(subset=["timestamp"]).sort_values("timestamp")
    for c in ["open","high","low","close","volume"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["open","high","low","close"]).reset_index(drop=True)
    if (df[["high","low","open","close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive.")
    if (df["high"] < df["low"]).any():
        raise ValueError("Found candle(s) where high is below low.")
    return df

st.markdown("Upload chronological 5-minute OHLC candles. Required columns: timestamp, open, high, low, close. Volume is optional.")
f5 = st.file_uploader("5-minute OHLCV CSV", type=["csv"])
f15 = st.file_uploader("15-minute OHLC CSV (recommended)", type=["csv"])
if f5:
    try:
        raw5 = load_csv(f5)
        enriched = add_indicators(raw5)
        bull = bear = None
        if f15:
            h = add_indicators(load_csv(f15))
            bull = bool(h.iloc[-1]["ema20"] > h.iloc[-1]["ema50"])
            bear = bool(h.iloc[-1]["ema20"] < h.iloc[-1]["ema50"])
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
    except Exception as exc:
        st.error(f"Could not analyse this file: {exc}")
else:
    st.info("Upload historical candle data to begin. No fabricated sample prices are used.")
    st.code("timestamp,open,high,low,close,volume\n2026-01-01 10:00:00,1.1000,1.1010,1.0990,1.1005,120")
