import math

def analyse(df, higher_bull=None, higher_bear=None, min_score=85, adx_trend=22, adx_range=18):
    if len(df) < 210:
        raise ValueError("At least 210 candles are recommended for EMA200 warm-up.")
    r, p = df.iloc[-1], df.iloc[-2]
    required = ["ema20","ema50","rsi","adx","atr","bb_upper","bb_lower"]
    if any(not math.isfinite(float(r[k])) for k in required):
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
    up = r["ema20"] > r["ema50"] and 52 <= r["rsi"] <= 68 and r["adx"] >= adx_trend and r["close"] > r["ema20"]
    dn = r["ema20"] < r["ema50"] and 32 <= r["rsi"] <= 48 and r["adx"] >= adx_trend and r["close"] < r["ema20"]
    if up and higher_bull is not False:
        score = 70 + (10 if r["close"] > r["ema200"] else 0) + (10 if r["plus_di"] > r["minus_di"] else 0) + (10 if r["adx"] >= 25 else 0)
        engines.append({"Engine":"VWAP/EMA Momentum","Direction":"UP","Score":min(score,100),"Conditions":"EMA alignment, RSI band, ADX, close above EMA20"})
    elif dn and higher_bear is not False:
        score = 70 + (10 if r["close"] < r["ema200"] else 0) + (10 if r["minus_di"] > r["plus_di"] else 0) + (10 if r["adx"] >= 25 else 0)
        engines.append({"Engine":"VWAP/EMA Momentum","Direction":"DOWN","Score":min(score,85),"Conditions":"EMA alignment, RSI band, ADX, close below EMA20"})
    else:
        engines.append({"Engine":"VWAP/EMA Momentum","Direction":"NONE","Score":0,"Conditions":"Momentum requirements not met"})

    sh, sl = r["prev_swing_high"], r["prev_swing_low"]
    sweep_up = bool(sl == sl and r["low"] < sl and r["close"] > sl)
    sweep_dn = bool(sh == sh and r["high"] > sh and r["close"] < sh)
    if sweep_up and r["close"] > p["high"] and r["close"] > r["open"] and higher_bull is not False:
        engines.append({"Engine":"SMC structure proxy","Direction":"UP","Score":85,"Conditions":"Confirmed swing sweep + close beyond prior candle high"})
    elif sweep_dn and r["close"] < p["low"] and r["close"] < r["open"] and higher_bear is not False:
        engines.append({"Engine":"SMC structure proxy","Direction":"DOWN","Score":85,"Conditions":"Confirmed swing sweep + close beyond prior candle low"})
    else:
        engines.append({"Engine":"SMC structure proxy","Direction":"NONE","Score":0,"Conditions":"No complete sweep/structure trigger"})

    rev_up = r["adx"] < adx_range and r["low"] <= r["bb_lower"] and r["close"] > r["bb_lower"] and r["rsi"] < 30 and r["close"] > r["open"]
    rev_dn = r["adx"] < adx_range and r["high"] >= r["bb_upper"] and r["close"] < r["bb_upper"] and r["rsi"] > 70 and r["close"] < r["open"]
    if rev_up:
        engines.append({"Engine":"BB + RSI Reversal","Direction":"UP","Score":85,"Conditions":"Range regime, lower-band reclaim, RSI below 30"})
    elif rev_dn:
        engines.append({"Engine":"BB + RSI Reversal","Direction":"DOWN","Score":85,"Conditions":"Range regime, upper-band rejection, RSI above 70"})
    else:
        engines.append({"Engine":"BB + RSI Reversal","Direction":"NONE","Score":0,"Conditions":"No range reversal trigger"})

    eligible = sorted([e for e in engines if e["Direction"] != "NONE"], key=lambda x:x["Score"], reverse=True)
    best = eligible[0] if eligible else None
    atr_mean = df["atr"].rolling(20).mean().iloc[-1]
    extreme = bool(atr_mean == atr_mean and r["atr"] > 1.8*atr_mean)
    decision, explanation = "WAIT", f"Regime: {regime}. WAIT is the default."
    if regime == "UNCERTAIN" or extreme:
        explanation = "No candidate: uncertain regime or extreme volatility filter."
    elif best and best["Score"] >= min_score:
        decision = best["Direction"] + " CANDIDATE"
        explanation = f'{best["Engine"]} produced a candidate. This is not a validated edge or an instruction to trade.'
    elif best:
        explanation = f'Best setup is {best["Engine"]} at {best["Score"]}/100, below threshold {min_score}.'
    return {"regime":regime,"engine":best["Engine"] if best else "NONE",
            "score":int(best["Score"]) if best else 0,"decision":decision,
            "explanation":explanation,"engines":engines}
