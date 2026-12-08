# US Stock Signals 美股訊號燈

Daily signal lights for every S&P 500 stock, plus a paper portfolio that trades the
signals with a fixed $10,000 pot, plus a 2-year backtest of the same rules.
Replaces the old Stage 1–4 monitoring system.

## What it does each weekday after the US close
1. Downloads ~3 years of daily prices for the S&P 500 (Yahoo Finance via `yfinance`).
2. Labels each stock: 買進 Buy / 觀望 Watch / 避開 Avoid / 抄底觀察 Bottom-watch.
3. Runs the paper portfolio from `LIVE_START` (8 Dec 2026) to today.
4. Replays the same rules over the last 2 years (backtest) and compares with SPY.
5. Writes `docs/index.html` (phone-friendly page) and CSVs of labels, holdings and trades.

## Files
| File | Purpose |
|---|---|
| `signals/config.py` | Every setting (thresholds, pot size, stop loss, start date) |
| `signals/rules.py` | The signal-light rules |
| `signals/portfolio.py` | Paper trading + statistics |
| `signals/report.py` | Builds the web page |
| `run.py` | Runs everything |
| `.github/workflows/daily.yml` | Runs it automatically on GitHub |

## Setup on GitHub (one time)
1. Create a new repo and upload these files.
2. Settings → Pages → Source: "Deploy from a branch", branch `main`, folder `/docs`.
3. Actions tab → "Daily signals" → "Run workflow" to create the first page.
4. Your page is at `https://<username>.github.io/<repo>/`.

## Run on your PC
```
pip install -r requirements.txt
python run.py              # real data
python run.py --synthetic  # fake data, offline test
```

## Design decisions
- Signals are read at the close; paper trades happen at the **next day's open**, so no
  trade uses a price that couldn't have been traded. 0.1% cost per trade.
- Bottom-watch stocks are never auto-bought — they are a watch list only.
- The live portfolio is recalculated from `LIVE_START` every day, so it needs no saved state.
  Changing a rule therefore changes the live history too. Write down any rule change and its date.
- The backtest uses today's S&P 500 list, so companies that dropped out are missing.
  That makes results look slightly better than reality.
- Summer time: the cron runs at 22:30 UTC, which is 22:30 UK time in winter and 23:30 in summer.
  Both are after the US close.
