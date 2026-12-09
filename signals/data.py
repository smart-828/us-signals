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

    def get(tks, threads):
        raw = yf.download(tks, period=config.HISTORY_PERIOD, auto_adjust=True,
                          progress=False, threads=threads, group_by="column")
        return {k: raw[k.capitalize()] for k in ("open", "close", "volume")}

    out = get(tickers + [config.BENCHMARK], True)
    # retry any ticker whose download failed (Yahoo sometimes drops a few)
    failed = [t for t in out["close"].columns if out["close"][t].notna().sum() == 0]
    if failed:
        print(f"Retrying {len(failed)} failed downloads")
        again = get(failed, False)
        for k in out:
            out[k] = out[k].drop(columns=failed).join(again[k], how="left")

    # Yahoo is often slow to post the newest day for some stocks in a bulk
    # download. Ask again for just those stocks, one at a time.
    close = out["close"].sort_index()
    last = close.index[-1]
    gaps = [t for t in close.columns if pd.isna(close.at[last, t])]
    if gaps and len(gaps) < 0.5 * len(close.columns):
        print(f"Refetching newest day for {len(gaps)} stocks")
        raw = yf.download(gaps, period="5d", auto_adjust=True, progress=False,
                          threads=False, group_by="column")
        for k in out:
            patch = raw[k.capitalize()]
            if isinstance(patch, pd.Series):
                patch = patch.to_frame(gaps[0])
            out[k] = out[k].sort_index()
            out[k].update(patch.reindex(index=out[k].index, columns=out[k].columns), overwrite=False)
        close = out["close"].sort_index()
    for d in close.index[-3:]:
        row = close.loc[d]
        print(f"Diag {d}: {int(row.notna().sum())} of {len(row)} have a close; "
              f"missing e.g. {list(row.index[row.isna()][:8])}")
    # drop incomplete days (e.g. a part-filled row for a day still trading)
    full = close.notna().mean(axis=1) >= 0.9
    print(f"Dropping {int((~full).sum())} incomplete day(s): {list(close.index[~full].date)[-3:]}")
    out = {k: v.sort_index().loc[full] for k, v in out.items()}
    out["close"] = out["close"].ffill(limit=5)
    out["open"] = out["open"].fillna(out["close"])
    out["volume"] = out["volume"].fillna(0)
    good = out["close"].columns[out["close"].notna().sum() > 260]
    print(f"Prices: {len(good)} tickers, last day {out['close'].index[-1].date()}")
    return {k: v[good] for k, v in out.items()}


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
