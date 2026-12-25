"""Descriptive multi-indicator intraday observations; never emits trade instructions."""
import numpy as np
import pandas as pd


def _number(value, digits=2):
    return round(float(value), digits) if pd.notna(value) and np.isfinite(float(value)) else None


def build_signal(symbol: str, df: pd.DataFrame, timeframe: str = "5m"):
    d = df.copy()
    required = {"open", "high", "low", "close", "volume"}
    if not required.issubset(d.columns) or len(d) < 25:
        raise ValueError("At least 25 OHLCV candles are required")
    for col in ("open", "high", "low", "close", "volume"):
        d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
    if len(d) < 25 or (d[["high", "low", "close"]] <= 0).any().any():
        raise ValueError("At least 25 valid positive-price OHLCV candles are required")
    volume = d.volume.fillna(0).clip(lower=0)
    close, high, low = d.close, d.high, d.low

    for span in (9, 20, 50, 200):
        d[f"ema{span}"] = close.ewm(span=span, adjust=False, min_periods=span).mean()
    typical = (high + low + close) / 3
    if "time" in d.columns:
        stamps = pd.to_datetime(d.time, errors="coerce")
    else:
        stamps = pd.to_datetime(df.index[:len(d)], errors="coerce")
    session = stamps.dt.date if hasattr(stamps, "dt") else pd.Series(stamps).dt.date
    pv = typical * volume
    d["vwap"] = pv.groupby(session).cumsum() / volume.groupby(session).cumsum().replace(0, np.nan)

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = -delta.clip(upper=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0, np.nan)
    d["rsi"] = 100 - 100 / (1 + rs)
    d.loc[(loss == 0) & (gain > 0), "rsi"] = 100
    d.loc[(loss == 0) & (gain == 0), "rsi"] = 50

    prev_close = close.shift()
    tr = pd.concat([high-low, (high-prev_close).abs(), (low-prev_close).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    plus_dm = high.diff().where((high.diff() > -low.diff()) & (high.diff() > 0), 0.0)
    minus_dm = (-low.diff()).where((-low.diff() > high.diff()) & (-low.diff() > 0), 0.0)
    plus_di = 100 * plus_dm.ewm(alpha=1/14, adjust=False, min_periods=14).mean() / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1/14, adjust=False, min_periods=14).mean() / atr.replace(0, np.nan)
    dx = 100 * (plus_di-minus_di).abs() / (plus_di+minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1/14, adjust=False, min_periods=14).mean()

    macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std(ddof=0)
    bb_upper, bb_lower = bb_mid + 2*bb_std, bb_mid - 2*bb_std
    rsi_low, rsi_high = d.rsi.rolling(14).min(), d.rsi.rolling(14).max()
    stoch_rsi = 100 * (d.rsi-rsi_low) / (rsi_high-rsi_low).replace(0, np.nan)
    avg_volume = volume.rolling(20).mean()
    relvol = volume / avg_volume.replace(0, np.nan)

    # Supertrend using a conventional ATR band and recursive final bands.
    mid = (high + low) / 2
    basic_upper, basic_lower = mid + 3*atr, mid - 3*atr
    final_upper, final_lower = basic_upper.copy(), basic_lower.copy()
    for i in range(1, len(d)):
        if pd.isna(final_upper.iloc[i-1]):
            continue
        final_upper.iloc[i] = basic_upper.iloc[i] if basic_upper.iloc[i] < final_upper.iloc[i-1] or close.iloc[i-1] > final_upper.iloc[i-1] else final_upper.iloc[i-1]
        final_lower.iloc[i] = basic_lower.iloc[i] if basic_lower.iloc[i] > final_lower.iloc[i-1] or close.iloc[i-1] < final_lower.iloc[i-1] else final_lower.iloc[i-1]
    st_dir = pd.Series(index=d.index, dtype="object")
    for i in range(len(d)):
        if pd.isna(atr.iloc[i]):
            st_dir.iloc[i] = "unavailable"
        elif i == 0 or st_dir.iloc[i-1] == "unavailable":
            st_dir.iloc[i] = "up" if close.iloc[i] >= mid.iloc[i] else "down"
        elif st_dir.iloc[i-1] == "down":
            st_dir.iloc[i] = "up" if close.iloc[i] > final_upper.iloc[i] else "down"
        else:
            st_dir.iloc[i] = "down" if close.iloc[i] < final_lower.iloc[i] else "up"

    last, prev = d.iloc[-1], d.iloc[-2]
    prior_high = float(high.iloc[-21:-1].max())
    prior_low = float(low.iloc[-21:-1].min())
    trend = "uptrend" if last.ema9 > last.ema20 else "downtrend" if last.ema9 < last.ema20 else "mixed"
    vwap_state = "above_vwap" if pd.notna(last.vwap) and last.close > last.vwap else "below_vwap" if pd.notna(last.vwap) else "unavailable"
    rsi = _number(last.rsi, 1)
    momentum = "stronger_momentum" if rsi is not None and rsi >= 60 else "weaker_momentum" if rsi is not None and rsi <= 40 else "neutral_momentum"
    breakout = "above_20_bar_high" if last.close > prior_high else "below_20_bar_low" if last.close < prior_low else "inside_20_bar_range"
    candle_range = max(float(last.high-last.low), 1e-9)
    body = abs(float(last.close-last.open))
    if body/candle_range <= .10: candle_pattern = "doji_like_small_body"
    elif last.close > last.open and prev.close < prev.open and last.open <= prev.close and last.close >= prev.open: candle_pattern = "bullish_engulfing_like"
    elif last.close < last.open and prev.close > prev.open and last.open >= prev.close and last.close <= prev.open: candle_pattern = "bearish_engulfing_like"
    else: candle_pattern = "no_basic_pattern_detected"

    adx_value = _number(adx.iloc[-1], 1)
    pdi, mdi = _number(plus_di.iloc[-1], 1), _number(minus_di.iloc[-1], 1)
    macd_state = "bullish_macd" if macd_line.iloc[-1] > macd_signal.iloc[-1] else "bearish_macd"
    ema_stack = "bullish_stack" if last.ema9 > last.ema20 > last.ema50 else "bearish_stack" if last.ema9 < last.ema20 < last.ema50 else "mixed_stack"
    volume_ratio = _number(relvol.iloc[-1], 2)
    volume_state = "elevated_volume" if volume_ratio is not None and volume_ratio >= 1.5 else "below_average_volume" if volume_ratio is not None and volume_ratio < .8 else "normal_or_unavailable_volume"
    adx_state = "strong_trend" if adx_value is not None and adx_value >= 25 else "weak_or_range_bound" if adx_value is not None else "unavailable"
    bb_state = "above_upper_band" if last.close > bb_upper.iloc[-1] else "below_lower_band" if last.close < bb_lower.iloc[-1] else "inside_bands"
    supertrend = str(st_dir.iloc[-1])
    observations = {"trend":trend,"ema_structure":ema_stack,"vwap":vwap_state,"momentum":momentum,
        "macd":macd_state,"supertrend":supertrend,"adx_strength":adx_state,
        "directional_movement":"buyers_dominant" if pdi is not None and mdi is not None and pdi > mdi else "sellers_dominant" if pdi is not None and mdi is not None else "unavailable",
        "range_position":breakout,"volume_confirmation":volume_state,"bollinger_position":bb_state,
        "candle_pattern":candle_pattern}
    bullish = sum([trend=="uptrend",ema_stack=="bullish_stack",vwap_state=="above_vwap",momentum=="stronger_momentum",macd_state=="bullish_macd",supertrend=="up",pdi is not None and mdi is not None and pdi>mdi,breakout=="above_20_bar_high"])
    bearish = sum([trend=="downtrend",ema_stack=="bearish_stack",vwap_state=="below_vwap",momentum=="weaker_momentum",macd_state=="bearish_macd",supertrend=="down",pdi is not None and mdi is not None and mdi>pdi,breakout=="below_20_bar_low"])
    alignment = "bullish_conditions_aligned" if bullish >= 5 else "bearish_conditions_aligned" if bearish >= 5 else "mixed_conditions"
    # Confirm volume separately: confluence does not become a validated entry signal.
    vol_confirmed = volume_ratio is not None and volume_ratio >= 1.5
    # Local swing levels: recent 5-bar fractal pivots, not guaranteed support/resistance.
    supports, resistances = [], []
    for i in range(2, len(d)-2):
        if low.iloc[i] <= low.iloc[i-2:i+3].min(): supports.append(float(low.iloc[i]))
        if high.iloc[i] >= high.iloc[i-2:i+3].max(): resistances.append(float(high.iloc[i]))
    support = max((x for x in supports if x <= float(last.close)), default=float(low.iloc[-20:].min()))
    resistance = min((x for x in resistances if x >= float(last.close)), default=float(high.iloc[-20:].max()))
    # Previous completed candle's classic pivot and CPR.
    pp = (float(prev.high)+float(prev.low)+float(prev.close))/3
    bc = (float(prev.high)+float(prev.low))/2
    tc = 2*pp-bc
    stamp = str(last.get("time", d.index[-1]))
    indicator_values = {
        "ema9":_number(last.ema9),"ema20":_number(last.ema20),"ema50":_number(last.ema50),"ema200":_number(last.ema200),
        "session_vwap":_number(last.vwap),"rsi14":rsi,"macd":_number(macd_line.iloc[-1],4),
        "macd_signal":_number(macd_signal.iloc[-1],4),"atr14":_number(atr.iloc[-1]),
        "adx14":adx_value,"plus_di14":pdi,"minus_di14":mdi,"supertrend_direction":supertrend,
        "bollinger_upper":_number(bb_upper.iloc[-1]),"bollinger_middle":_number(bb_mid.iloc[-1]),
        "bollinger_lower":_number(bb_lower.iloc[-1]),"stochastic_rsi":_number(stoch_rsi.iloc[-1],1),
        "relative_volume20":volume_ratio}
    return {"symbol":symbol,"timeframe":timeframe,"classification":alignment,"confluence":{"bullish_components":int(bullish),"bearish_components":int(bearish),"components_scored":8,"volume_confirmed":bool(vol_confirmed),"note":"Descriptive component count, not a probability or validated trading edge."},
        "observations":observations,"last_price":_number(last.close),"timestamp":stamp,"indicators":indicator_values,
        "reference_levels":{"prior_20_bar_high":_number(prior_high),"prior_20_bar_low":_number(prior_low),
            "support_estimate":_number(support),"resistance_estimate":_number(resistance),
            "previous_pivot":_number(pp),"cpr_top":_number(max(bc,tc)),"cpr_bottom":_number(min(bc,tc))},
        "market_structure":{"recent_swing_high":_number(max(resistances[-3:]) if resistances else np.nan),
            "recent_swing_low":_number(min(supports[-3:]) if supports else np.nan),
            "higher_high_lower_low_context":"higher_highs_higher_lows" if len(supports)>=2 and len(resistances)>=2 and resistances[-1]>resistances[-2] and supports[-1]>supports[-2] else "lower_highs_lower_lows" if len(supports)>=2 and len(resistances)>=2 and resistances[-1]<resistances[-2] and supports[-1]<supports[-2] else "mixed_or_insufficient_swings"},
        "explanation":"AI-ready technical context: compare EMA structure, VWAP, RSI/MACD momentum, Supertrend, ADX/DI, Bollinger location, volume and swing levels. Strong alignment is not predictive; check higher timeframes, data freshness, liquidity, costs and invalidation. Levels are heuristic estimates.",
        "data_status":"PROVIDER_DATA_REQUIRES_VERIFICATION"}
