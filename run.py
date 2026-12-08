"""Daily run: python run.py            (real data, needs internet)
Offline test:   python run.py --synthetic"""
import sys
from pathlib import Path

import pandas as pd

from signals import config, data, portfolio, report, rules

OUT = Path(__file__).parent / "docs"


def main(synthetic=False):
    if synthetic:
        universe, prices = data.synthetic_prices()
    else:
        universe = data.load_universe()
        prices = data.load_prices(universe.index.tolist())
    universe = universe.loc[universe.index.intersection(prices["close"].columns)]

    ind = rules.indicators(prices)
    labels = rules.classify(ind)
    bench = prices["close"][config.BENCHMARK]
    last = labels.index[-1]

    bt_start = last - pd.DateOffset(years=config.BACKTEST_YEARS)
    bt = portfolio.simulate(prices, ind, labels, bt_start)
    bt_stats = portfolio.stats(bt, bench)

    live = live_stats = None
    live_start = pd.Timestamp(config.LIVE_START) if not synthetic else last - pd.DateOffset(days=40)
    if last >= live_start:
        live = portfolio.simulate(prices, ind, labels, live_start)
        live_stats = portfolio.stats(live, bench)
        OUT.mkdir(exist_ok=True)
        if len(live.trades):
            live.trades.to_csv(OUT / "live_closed_trades.csv", index=False)
        if len(live.open_positions):
            live.open_positions.to_csv(OUT / "live_holdings.csv", index=False)

    OUT.mkdir(exist_ok=True)
    labels.iloc[-1].rename("label").to_csv(OUT / "today_labels.csv")
    report.build(universe, prices, ind, labels, live, live_stats, bt, bt_stats, OUT / "index.html")
    print(f"{last.date()}: {labels.iloc[-1].value_counts().to_dict()}")
    print(f"Backtest {bt_stats['start']}→{bt_stats['end']}: {bt_stats['total_return']:+.1f}% "
          f"vs SPY {bt_stats['bench_return']:+.1f}%, {bt_stats['n_trades']} trades, "
          f"win {bt_stats['win_rate']:.0f}%, max DD {bt_stats['max_drawdown']:.1f}%")


if __name__ == "__main__":
    main(synthetic="--synthetic" in sys.argv)
