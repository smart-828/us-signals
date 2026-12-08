"""All tunable settings in one place. Change a number here, re-run, compare."""

# ---- Universe ----
UNIVERSE_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
BENCHMARK = "SPY"
HISTORY_PERIOD = "3y"          # enough for 200-day MA + 2-year backtest

# ---- Signal rules ----
SMA_FAST = 50
SMA_SLOW = 200
RSI_LEN = 14
VOL_AVG_LEN = 20
BUY_VOL_RATIO = 1.2            # volume must be >= 1.2x its 20-day average
BUY_RSI_MIN, BUY_RSI_MAX = 50, 70
MACD_CROSS_LOOKBACK = 3        # MACD histogram turned positive within last N days
BOTTOM_RSI_MAX = 35
BOTTOM_NEAR_LOW_PCT = 0.05     # within 5% of 52-week low

# ---- Paper portfolio (fixed starting pot, no new money) ----
STARTING_POT = 10_000.0        # in USD
MAX_POSITIONS = 10
STOP_LOSS_PCT = 0.08           # sell if close falls 8% below entry
COST_PCT = 0.001               # 0.1% per trade for spread/fees
LIVE_START = "2026-12-08"      # live paper portfolio starts trading from this date

# ---- Backtest ----
BACKTEST_YEARS = 2
