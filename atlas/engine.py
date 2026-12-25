import math

def analyse(df, higher_bull=None, higher_bear=None, min_score=85, adx_trend=22, adx_range=18):
    if len(df) < 210:
        raise ValueError("At least 210 candles are recommended for EMA200 warm-up.")
    r, p = df.iloc[-1], df.iloc[-2]
    required = ["ema20","ema50","ema200","rsi","adx","atr","bb_upper","bb_lower",
                "plus_di","minus_di","prev_swing_high","prev_swing_low"]
    if any(k not in df.columns for k in required):
        raise ValueError("Enriched data is missing required indicator columns.")
    if any(not math.isfinite(float(r[k])) for k in required if k not in ("prev_swing_high","prev_swing_low")):
        raise ValueError("Latest candle has incomplete indicators. Upload more clean history.")

    if r["adx"] >= adx_trend and r["ema20"] > r["ema50"]:
        regime = "TREND UP"
    elif r["adx"] >= adx_trend and r["ema20"] < r["ema50"]:
        regime = "TREND DOWN"
    elif r["adx"] < adx_range:
        regime = "RANGE"
    else:
        regime = "UNCERTAIN"

    engines = []
    # A completed 15-minute trend confirmation is mandatory. None means unavailable,
    # not permission to bypass the higher-timeframe filter.
    vwap_available = "vwap" in df.columns and math.isfinite(float(r["vwap"]))
    vwap_up_ok = not vwap_available or r["close"] > r["vwap"]
    vwap_down_ok = not vwap_available or r["close"] < r["vwap"]
    momentum_name = "VWAP/EMA Momentum" if vwap_available else "EMA Momentum (VWAP unavailable)"
    up = (r["ema20"] > r["ema50"] and 52 <= r["rsi"] <= 68 and
          r["adx"] >= adx_trend and r["close"] > r["ema20"] and vwap_up_ok)
    dn = (r["ema20"] < r["ema50"] and 32 <= r["rsi"] <= 48 and
          r["adx"] >= adx_trend and r["close"] < r["ema20"] and vwap_down_ok)
    if up and higher_bull is True:
        score = 70 + (10 if r["close"] > r["ema200"] else 0) + (10 if r["plus_di"] > r["minus_di"] else 0) + (10 if r["adx"] >= 25 else 0)
        engines.append({"Engine":momentum_name,"Direction":"UP","Score":min(score,100),"Conditions":"EMA alignment, RSI band, ADX, close above EMA20" + (" and above VWAP" if vwap_available else "") + ", confirmed 15m uptrend"})
    elif dn and higher_bear is True:
        score = 70 + (10 if r["close"] < r["ema200"] else 0) + (10 if r["minus_di"] > r["plus_di"] else 0) + (10 if r["adx"] >= 25 else 0)
        engines.append({"Engine":momentum_name,"Direction":"DOWN","Score":min(score,100),"Conditions":"EMA alignment, RSI band, ADX, close below EMA20" + (" and below VWAP" if vwap_available else "") + ", confirmed 15m downtrend"})
    else:
        engines.append({"Engine":momentum_name,"Direction":"NONE","Score":0,"Conditions":"Momentum requirements or completed 15m confirmation not met"})

    sh, sl = r["prev_swing_high"], r["prev_swing_low"]
    sweep_up = bool(math.isfinite(float(sl)) and r["low"] < sl and r["close"] > sl)
    sweep_dn = bool(math.isfinite(float(sh)) and r["high"] > sh and r["close"] < sh)
    if sweep_up and r["close"] > p["high"] and r["close"] > r["open"] and higher_bull is True:
        engines.append({"Engine":"SMC structure proxy","Direction":"UP","Score":85,"Conditions":"Confirmed swing sweep + close beyond prior candle high + confirmed 15m uptrend"})
    elif sweep_dn and r["close"] < p["low"] and r["close"] < r["open"] and higher_bear is True:
        engines.append({"Engine":"SMC structure proxy","Direction":"DOWN","Score":85,"Conditions":"Confirmed swing sweep + close beyond prior candle low + confirmed 15m downtrend"})
    else:
        engines.append({"Engine":"SMC structure proxy","Direction":"NONE","Score":0,"Conditions":"No complete sweep/structure trigger or 15m confirmation"})

    rev_up = r["adx"] < adx_range and r["low"] <= r["bb_lower"] and r["close"] > r["bb_lower"] and r["rsi"] < 30 and r["close"] > r["open"]
    rev_dn = r["adx"] < adx_range and r["high"] >= r["bb_upper"] and r["close"] < r["bb_upper"] and r["rsi"] > 70 and r["close"] < r["open"]
    if rev_up and higher_bull is True:
        engines.append({"Engine":"BB + RSI Reversal","Direction":"UP","Score":85,"Conditions":"Range regime, lower-band reclaim, RSI below 30, confirmed 15m uptrend"})
    elif rev_dn and higher_bear is True:
        engines.append({"Engine":"BB + RSI Reversal","Direction":"DOWN","Score":85,"Conditions":"Range regime, upper-band rejection, RSI above 70, confirmed 15m downtrend"})
    else:
        engines.append({"Engine":"BB + RSI Reversal","Direction":"NONE","Score":0,"Conditions":"No reversal trigger or 15m confirmation"})

    eligible = [e for e in engines if e["Direction"] != "NONE"]
    atr_mean = df["atr"].rolling(20).mean().iloc[-1]
    extreme = bool(math.isfinite(float(atr_mean)) and r["atr"] > 1.8*atr_mean)
    decision, explanation, best = "WAIT", f"Regime: {regime}. WAIT is the default.", None
    directions = {e["Direction"] for e in eligible}
    if regime == "UNCERTAIN" or extreme:
        explanation = "No candidate: uncertain regime or extreme volatility filter."
    elif len(directions) > 1:
        explanation = "Conflicting UP and DOWN engines: WAIT until signals agree."
    elif eligible:
        best = max(eligible, key=lambda e:e["Score"])
        if best["Score"] >= min_score:
            decision = best["Direction"] + " CANDIDATE"
            explanation = f'{best["Engine"]} produced a candidate. This is not a validated edge or an instruction to trade.'
        else:
            explanation = f'Best setup is {best["Engine"]} at {best["Score"]}/100, below threshold {min_score}.'
    elif higher_bull is None and higher_bear is None:
        explanation = "WAIT: completed 15-minute confirmation is required but was not supplied."
    return {"regime":regime,"engine":best["Engine"] if best else "NONE",
            "score":int(best["Score"]) if best else 0,"decision":decision,
            "explanation":explanation,"engines":engines}
