# ATLAS HYBRID PRO

Analysis-only research prototype for 5-minute OHLC candles with mandatory, correctly time-aligned 15-minute trend confirmation.

## Features
- CSV upload for OHLCV data.
- EMA 20/50/200, Wilder-smoothed RSI 14, ADX 14 and ATR 14, Bollinger Bands 20/2.
- VWAP when volume is present.
- Simplified confirmed-swing sweep/structure proxy.
- Range reversal conditions.
- Signal table and downloadable enriched CSV.
- No broker connection, live feed, order placement, or account access.

## Limitations
This is a prototype, not a validated profitable strategy. The SMC component is a simplified proxy, not a complete BOS/CHoCH/FVG/order-block state machine. Candidate scores are filters, not probabilities or win-rate estimates. The 15-minute file provides EMA20/EMA50 trend alignment only and is mandatory for candidates. VWAP is used as a momentum filter only when usable volume data is supplied. Timestamps are assumed to be candle OPEN times; a 15-minute candle is usable only after its close time. Historical backtests can accept an enriched 15-minute DataFrame via `higher_timeframe=` and align it without look-ahead. An initial candle-by-candle backtesting module is now included for Forex (ATR stop/target, results in R) and fixed-time mode (expiry and payout, results in stake units). It is still a research harness: it aligns 15-minute EMA trend using candle OPEN timestamps and only uses fully closed 15-minute candles. It models adverse stop gaps at the next candle open and pessimistically assumes the stop is hit first if stop and target are both touched in one candle. It does not model broker-specific spreads, commissions, slippage beyond that gap rule, financing, actual Olymptrade payout history, or platform price-feed differences. Do not interpret its output as proof of profitability.

Do not use on a live account. Validate calculations, data quality, costs, and platform-specific price differences first.

## Backtesting

The Python API is `run_backtest(enriched_5m, mode='forex', higher_timeframe=enriched_15m)` or `run_backtest(enriched_5m, mode='fixed_time', expiry_bars=1, payout=0.80, higher_timeframe=enriched_15m)`. Prepare both 5-minute and 15-minute data with `add_indicators()`. The 15-minute DataFrame is mandatory for directional candidates; without it, the engine correctly returns no confirmed direction. Signals are evaluated after candle close and entries use the next candle open. Forex uses 1.2×ATR stop and 1.8×ATR target by default; if stop and target are both touched in one candle, the stop is counted first. Fixed-time results use the entered payout assumption and compare the expiry close with the entry price. Returns are in R for Forex and stake units for fixed-time.

The backtester deliberately runs one position at a time and skips forward to the exit candle. It models an adverse stop gap at the next candle open, but does not model spreads, commissions, financing, slippage beyond that gap rule, or actual platform prices/payouts. Those omissions can materially overstate results. This first version is not a substitute for out-of-sample and forward testing.

## Run
Create a Python virtual environment, install requirements.txt, then run:
streamlit run app.py

## CSV format
Required columns: timestamp, open, high, low, close. Timestamps must be unique candle OPEN times in UTC or timezone-aware format. Optional: volume.
Use chronological candles, consistent timezone, and one instrument per file.
At least 210 five-minute candles are recommended for EMA200 warm-up.

## Safety
Analysis only. No automated trading. No broker credentials should be uploaded.
