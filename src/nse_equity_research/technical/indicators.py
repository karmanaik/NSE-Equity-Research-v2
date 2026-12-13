import numpy as np
import pandas as pd


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    result = result.mask((avg_loss == 0) & (avg_gain > 0), 100)
    result = result.mask((avg_loss == 0) & (avg_gain == 0), 50)
    return result


def calculate_indicators(prices: pd.DataFrame) -> pd.DataFrame:
    required = {"Open", "High", "Low", "Close", "Volume"}
    missing = required - set(prices.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {sorted(missing)}")
    if prices.empty:
        return prices.copy()

    frame = prices.copy().sort_index()
    close = pd.to_numeric(frame["Close"], errors="coerce")
    high = pd.to_numeric(frame["High"], errors="coerce")
    low = pd.to_numeric(frame["Low"], errors="coerce")
    volume = pd.to_numeric(frame["Volume"], errors="coerce")

    for window in (20, 50, 100, 200):
        frame[f"sma_{window}"] = close.rolling(window, min_periods=window).mean()
    frame["ema_9"] = close.ewm(span=9, adjust=False, min_periods=9).mean()
    frame["ema_21"] = close.ewm(span=21, adjust=False, min_periods=21).mean()
    frame["rsi_14"] = _rsi(close, 14)

    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    frame["macd"] = ema12 - ema26
    frame["macd_signal"] = frame["macd"].ewm(
        span=9, adjust=False, min_periods=9
    ).mean()
    frame["macd_histogram"] = frame["macd"] - frame["macd_signal"]

    previous_close = close.shift(1)
    true_range = pd.concat(
        [(high - low), (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    frame["atr_14"] = true_range.ewm(
        alpha=1 / 14, min_periods=14, adjust=False
    ).mean()
    frame["atr_pct"] = frame["atr_14"] / close.replace(0, np.nan) * 100

    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr_for_dmi = true_range.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean() / atr_for_dmi
    minus_di = 100 * minus_dm.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean() / atr_for_dmi
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    frame["plus_di_14"] = plus_di
    frame["minus_di_14"] = minus_di
    frame["adx_14"] = dx.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()

    middle = close.rolling(20, min_periods=20).mean()
    std = close.rolling(20, min_periods=20).std(ddof=0)
    frame["bb_upper_20"] = middle + 2 * std
    frame["bb_middle_20"] = middle
    frame["bb_lower_20"] = middle - 2 * std
    frame["bb_width_pct"] = (
        (frame["bb_upper_20"] - frame["bb_lower_20"])
        / frame["bb_middle_20"].replace(0, np.nan) * 100
    )
    frame["bb_width_percentile_126"] = frame["bb_width_pct"].rolling(126, min_periods=63).apply(
        lambda values: 100.0 * (values <= values[-1]).sum() / len(values), raw=True
    )

    frame["avg_volume_20"] = volume.rolling(20, min_periods=20).mean()
    frame["relative_volume_20"] = volume / frame["avg_volume_20"].replace(0, np.nan)

    for days in (21, 63, 126, 252):
        frame[f"return_{days}d_pct"] = close.pct_change(days) * 100

    frame["prior_20d_high"] = high.shift(1).rolling(20, min_periods=20).max()
    frame["prior_55d_high"] = high.shift(1).rolling(55, min_periods=55).max()
    frame["prior_20d_low"] = low.shift(1).rolling(20, min_periods=20).min()
    return frame
