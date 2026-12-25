# ATLAS HYBRID PRO

Analysis-only research prototype for 5-minute OHLC candles with optional 15-minute trend context.

## Features
- CSV upload for OHLCV data.
- EMA 20/50/200, RSI 14, ADX 14, ATR 14, Bollinger Bands 20/2.
- VWAP when volume is present.
- Simplified confirmed-swing sweep/structure proxy.
- Range reversal conditions.
- Signal table and downloadable enriched CSV.
- No broker connection, live feed, order placement, or account access.

## Limitations
This is a prototype, not a validated profitable strategy. The SMC component is a simplified proxy, not a complete BOS/CHoCH/FVG/order-block state machine. Candidate scores are filters, not probabilities or win-rate estimates. The 15-minute file currently provides EMA trend alignment only. Fixed-time payout modelling, forex spread/slippage modelling, position sizing, and robust walk-forward backtesting are not implemented.

Do not use on a live account. Validate calculations, data quality, costs, and platform-specific price differences first.

## Run
Create a Python virtual environment, install requirements.txt, then run:
streamlit run app.py

## CSV format
Required columns: timestamp, open, high, low, close. Optional: volume.
Use chronological candles, consistent timezone, and one instrument per file.
At least 210 five-minute candles are recommended for EMA200 warm-up.

## Safety
Analysis only. No automated trading. No broker credentials should be uploaded.
