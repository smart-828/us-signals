"""Signal lights. Every rule uses only data up to that day's close (no peeking ahead).

BUY      買進     Uptrend (close > 50MA > 200MA) + MACD just turned positive
                  + RSI 50-70 (strong but not overheated) + volume >= 1.2x average
BOTTOM   抄底觀察 Below 200MA, near 52-week low or RSI < 35, and RSI rising 2 days
                  (a possible bounce - watch only, never auto-bought)
AVOID    避開     Downtrend (close < 50MA < 200MA) and MACD negative
WATCH    觀望     Everything else
"""
import pandas as pd

from . import config

BUY, WATCH, AVOID, BOTTOM = "BUY", "WATCH", "AVOID", "BOTTOM"
LABELS = {BUY: "買進 Buy", WATCH: "觀望 Watch", AVOID: "避開 Avoid", BOTTOM: "抄底觀察 Bottom-watch"}


def rsi(close: pd.DataFrame, n: int) -> pd.DataFrame:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def indicators(p: dict) -> dict:
    c, v = p["close"], p["volume"]
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    r = rsi(c, config.RSI_LEN)
    return {
        "close": c,
        "sma_f": c.rolling(config.SMA_FAST).mean(),
        "sma_s": c.rolling(config.SMA_SLOW).mean(),
        "rsi": r,
        "hist": hist,
        "vol_ratio": v / v.rolling(config.VOL_AVG_LEN).mean().shift(1),
        "low52": c.rolling(252, min_periods=200).min(),
        "ret63": c.pct_change(63),   # 3-month return, used to rank buys
    }


def classify(ind: dict) -> pd.DataFrame:
    c, f, s, r, h = ind["close"], ind["sma_f"], ind["sma_s"], ind["rsi"], ind["hist"]

    uptrend = (c > f) & (f > s)
    macd_cross = ((h > 0) & (h.shift(1) <= 0)).astype(int) \
        .rolling(config.MACD_CROSS_LOOKBACK).max().astype(bool) & (h > 0)
    buy = uptrend & macd_cross & (r >= config.BUY_RSI_MIN) & (r <= config.BUY_RSI_MAX) \
        & (ind["vol_ratio"] >= config.BUY_VOL_RATIO)

    avoid = (c < f) & (f < s) & (h < 0)

    near_low = c <= ind["low52"] * (1 + config.BOTTOM_NEAR_LOW_PCT)
    rising = (r > r.shift(1)) & (r.shift(1) > r.shift(2))
    bottom = (c < s) & (near_low | (r < config.BOTTOM_RSI_MAX)) & rising

    lab = pd.DataFrame(WATCH, index=c.index, columns=c.columns)
    lab = lab.mask(avoid, AVOID).mask(bottom, BOTTOM).mask(buy, BUY)
    return lab.where(s.notna())  # no label until 200 days of history
