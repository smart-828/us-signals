"""Load the S&P 500 list and daily prices."""
import io
import urllib.request

import numpy as np
import pandas as pd

from . import config


def load_universe() -> pd.DataFrame:
    raw = urllib.request.urlopen(config.UNIVERSE_URL, timeout=30).read().decode()
    df = pd.read_csv(io.StringIO(raw))
    df = df.rename(columns={"Symbol": "ticker", "Security": "name", "GICS Sector": "sector"})
    df["ticker"] = df["ticker"].str.replace(".", "-", regex=False)  # BRK.B -> BRK-B for Yahoo
    return df[["ticker", "name", "sector"]].set_index("ticker")


def load_prices(tickers: list[str]) -> dict[str, pd.DataFrame]:
    """Returns wide frames (dates x tickers) for open, close, volume."""
    import yfinance as yf

    raw = yf.download(tickers + [config.BENCHMARK], period=config.HISTORY_PERIOD,
                      auto_adjust=True, progress=False, threads=True, group_by="column")
    out = {k: raw[k.capitalize()].copy() for k in ("open", "close", "volume")}
    # drop tickers with almost no data
    good = out["close"].columns[out["close"].notna().sum() > 260]
    return {k: v[good].sort_index() for k, v in out.items()}


def synthetic_prices(n_tickers: int = 60, days: int = 760, seed: int = 1):
    """Fake random-walk market for offline testing only."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(end="2026-12-04", periods=days)
    tickers = [f"T{i:03d}" for i in range(n_tickers)] + [config.BENCHMARK]
    drift = rng.normal(0.0003, 0.0004, len(tickers))
    vol = rng.uniform(0.01, 0.03, len(tickers))
    rets = rng.normal(drift, vol, (days, len(tickers)))
    close = pd.DataFrame(100 * np.exp(np.cumsum(rets, axis=0)), index=dates, columns=tickers)
    open_ = close.shift(1).fillna(close) * (1 + rng.normal(0, 0.003, close.shape))
    volume = pd.DataFrame(rng.lognormal(14, 0.4, close.shape), index=dates, columns=tickers)
    universe = pd.DataFrame({"name": [f"Test Co {t}" for t in tickers[:-1]],
                             "sector": rng.choice(["Tech", "Health", "Energy", "Industrials"], n_tickers)},
                            index=tickers[:-1])
    return universe, {"open": open_, "close": close, "volume": volume}
