"""Fixed-pot paper portfolio driven by the signal lights.

Day t close: signals are read.  Day t+1 open: trades happen (avoids using
a price you couldn't actually have traded at).

Buy:  label == BUY and a slot is free. If more candidates than slots, take the
      strongest 3-month performers. Size = current equity / MAX_POSITIONS,
      capped by available cash. No new money is ever added.
Sell: label turns AVOID, or close drops below the 50-day MA, or close is
      STOP_LOSS_PCT below entry.
"""
from dataclasses import dataclass, field

import pandas as pd

from . import config
from .rules import AVOID, BUY


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame            # closed trades
    open_positions: pd.DataFrame    # still held
    pending: dict = field(default_factory=dict)


def simulate(prices: dict, ind: dict, labels: pd.DataFrame, start, end=None) -> Result:
    o, c = prices["open"], prices["close"]
    dates = c.loc[start:end].index
    cash, pos, closed, eq = config.STARTING_POT, {}, [], {}
    to_buy, to_sell = [], {}

    for d in dates:
        # 1) execute yesterday's decisions at today's open
        for t, why in to_sell.items():
            px = o.at[d, t]
            if pd.isna(px):
                continue
            p = pos.pop(t)
            cash += p["shares"] * px * (1 - config.COST_PCT)
            closed.append({**p, "exit_date": d, "exit_price": px, "reason": why,
                           "return_pct": (px / p["entry_price"] - 1) * 100})
        equity_open = cash + sum(p["shares"] * o.at[d, t] for t, p in pos.items()
                                 if pd.notna(o.at[d, t]))
        for t in to_buy:
            if len(pos) >= config.MAX_POSITIONS:
                break
            px = o.at[d, t]
            size = min(equity_open / config.MAX_POSITIONS, cash)
            if pd.isna(px) or size < 50:
                continue
            shares = size * (1 - config.COST_PCT) / px
            cash -= size
            pos[t] = {"ticker": t, "entry_date": d, "entry_price": px, "shares": shares}
        to_buy, to_sell = [], {}

        # 2) mark to market at close
        eq[d] = cash + sum(p["shares"] * (c.at[d, t] if pd.notna(c.at[d, t]) else p["entry_price"])
                           for t, p in pos.items())

        # 3) read today's signals, decide for tomorrow
        lab = labels.loc[d]
        for t, p in pos.items():
            px = c.at[d, t]
            if lab.get(t) == AVOID:
                to_sell[t] = "Turned Avoid"
            elif px < ind["sma_f"].at[d, t]:
                to_sell[t] = "Below 50-day MA"
            elif px < p["entry_price"] * (1 - config.STOP_LOSS_PCT):
                to_sell[t] = f"Stop loss -{config.STOP_LOSS_PCT:.0%}"
        free = config.MAX_POSITIONS - len(pos) + len(to_sell)
        cands = [t for t in lab.index[lab == BUY] if t not in pos]
        cands.sort(key=lambda t: -(ind["ret63"].at[d, t] if pd.notna(ind["ret63"].at[d, t]) else -9))
        to_buy = cands[:max(free, 0)]

    last = dates[-1]
    open_rows = [{**p, "last_price": c.at[last, t],
                  "return_pct": (c.at[last, t] / p["entry_price"] - 1) * 100,
                  "exit_signal": to_sell.get(t, "")} for t, p in pos.items()]
    return Result(pd.Series(eq), pd.DataFrame(closed), pd.DataFrame(open_rows),
                  {"buy_tomorrow": to_buy, "sell_tomorrow": to_sell})


def stats(res: Result, bench: pd.Series) -> dict:
    eq = res.equity
    b = bench.loc[eq.index[0]:eq.index[-1]].dropna()
    tr = res.trades
    dd = (eq / eq.cummax() - 1).min()
    return {
        "start": eq.index[0].date(), "end": eq.index[-1].date(),
        "total_return": (eq.iloc[-1] / config.STARTING_POT - 1) * 100,
        "bench_return": (b.iloc[-1] / b.iloc[0] - 1) * 100,
        "max_drawdown": dd * 100,
        "bench_drawdown": (b / b.cummax() - 1).min() * 100,
        "n_trades": len(tr),
        "win_rate": (tr["return_pct"] > 0).mean() * 100 if len(tr) else 0,
        "avg_win": tr.loc[tr["return_pct"] > 0, "return_pct"].mean() if len(tr) else 0,
        "avg_loss": tr.loc[tr["return_pct"] <= 0, "return_pct"].mean() if len(tr) else 0,
        "avg_days": (tr["exit_date"] - tr["entry_date"]).dt.days.mean() if len(tr) else 0,
    }
