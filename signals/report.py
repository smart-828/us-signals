"""Builds one self-contained, phone-friendly HTML page."""
import html
import json

import pandas as pd

from . import config
from .rules import AVOID, BOTTOM, BUY, LABELS, WATCH

COLORS = {BUY: "#1a9850", WATCH: "#8a8f98", AVOID: "#d73027", BOTTOM: "#2b6cb0"}


def esc(x):
    return html.escape(str(x))


def pct(x, d=1):
    return "–" if pd.isna(x) else f"{x:+.{d}f}%"


def line_chart(series: dict, w=640, h=220) -> str:
    """series: {name: (pd.Series, colour)} -> inline SVG, each rebased to 100."""
    rebased = {k: (s / s.iloc[0] * 100, col) for k, (s, col) in series.items() if len(s) > 1}
    if not rebased:
        return ""
    lo = min(s.min() for s, _ in rebased.values())
    hi = max(s.max() for s, _ in rebased.values())
    pad, rng = 30, (hi - lo) or 1
    out = [f'<svg viewBox="0 0 {w} {h}" class="chart" role="img">']
    for v in (lo, 100, hi):
        y = h - pad - (v - lo) / rng * (h - 2 * pad)
        out.append(f'<line x1="{pad}" x2="{w-5}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e3e5e8"/>'
                   f'<text x="2" y="{y+4:.1f}" font-size="10" fill="#777">{v:.0f}</text>')
    for name, (s, col) in rebased.items():
        n = len(s)
        pts = " ".join(f"{pad + i/(n-1)*(w-pad-5):.1f},{h - pad - (v-lo)/rng*(h-2*pad):.1f}"
                       for i, v in enumerate(s.values))
        out.append(f'<polyline fill="none" stroke="{col}" stroke-width="2" points="{pts}"/>')
    legend = " ".join(f'<span style="color:{c}">■ {esc(k)}</span>' for k, (_, c) in rebased.items())
    out.append("</svg>")
    return "".join(out) + f'<div class="legend">{legend}</div>'


def table(rows, cols, empty="None"):
    if not rows:
        return f'<p class="muted">{empty}</p>'
    head = "".join(f"<th>{esc(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def tag(label):
    return f'<span class="tag" style="background:{COLORS[label]}">{LABELS[label]}</span>'


def stats_block(s):
    return table([
        ["Total return 總回報", f"<b>{pct(s['total_return'])}</b>", pct(s["bench_return"])],
        ["Worst drop 最大回撤", pct(s["max_drawdown"]), pct(s["bench_drawdown"])],
        ["Closed trades 已平倉", s["n_trades"], ""],
        ["Win rate 勝率", f"{s['win_rate']:.0f}%", ""],
        ["Avg win / loss", f"{pct(s['avg_win'])} / {pct(s['avg_loss'])}", ""],
        ["Avg days held", f"{s['avg_days']:.0f}", ""],
    ], ["", "System", "S&P 500 (SPY)"])


def build(universe, prices, ind, labels, live, live_stats, bt, bt_stats, out_path):
    day = labels.index[-1]
    today, prev = labels.iloc[-1], labels.iloc[-2]
    name = lambda t: esc(universe["name"].get(t, t))
    sector = lambda t: esc(universe["sector"].get(t, ""))
    c = prices["close"]
    chg1 = (c.iloc[-1] / c.iloc[-2] - 1) * 100

    counts = today.value_counts()
    summary = " ".join(f'{tag(k)} <b>{counts.get(k, 0)}</b>' for k in (BUY, BOTTOM, WATCH, AVOID))

    def sig_rows(label, only_new=False):
        ts = [t for t in today.index[today == label] if t in universe.index]
        if only_new:
            ts = [t for t in ts if prev.get(t) != label]
        ts.sort(key=lambda t: -(ind["ret63"].at[day, t] if pd.notna(ind["ret63"].at[day, t]) else -9))
        return [[f"<b>{esc(t)}</b>" + (" 🆕" if prev.get(t) != label else ""), name(t), sector(t),
                 f"{c.at[day, t]:.2f}", pct(chg1[t]), f"{ind['rsi'].at[day, t]:.0f}",
                 f"{ind['vol_ratio'].at[day, t]:.1f}x", pct(ind['ret63'].at[day, t] * 100, 0)]
                for t in ts]

    sig_cols = ["Ticker", "Name", "Sector", "Close", "Day", "RSI", "Vol", "3-mth"]

    # ---- live paper portfolio ----
    bench = c[config.BENCHMARK]
    if live is None:
        live_html = f'<p class="muted">Live paper trading starts on {config.LIVE_START}. ' \
                    f'Until then, see the 2-year backtest tab.</p>'
    else:
        eq = live.equity
        hold = [[f"<b>{esc(r.ticker)}</b>", name(r.ticker), r.entry_date.strftime("%d %b"),
                 f"{r.entry_price:.2f}", f"{r.last_price:.2f}", f"<b>{pct(r.return_pct)}</b>",
                 esc(r.exit_signal) or "Hold"]
                for r in live.open_positions.sort_values("return_pct", ascending=False).itertuples()] \
            if len(live.open_positions) else []
        closed = [[f"<b>{esc(r.ticker)}</b>", r.entry_date.strftime("%d %b"), r.exit_date.strftime("%d %b"),
                   f"<b>{pct(r.return_pct)}</b>", esc(r.reason)]
                  for r in live.trades.sort_values("exit_date", ascending=False).itertuples()] \
            if len(live.trades) else []
        nxt = live.pending
        plan = ""
        if nxt["sell_tomorrow"]:
            plan += "<p>Sell at next open: " + ", ".join(f"<b>{esc(t)}</b> ({esc(w)})"
                                                          for t, w in nxt["sell_tomorrow"].items()) + "</p>"
        if nxt["buy_tomorrow"]:
            plan += "<p>Buy at next open: " + ", ".join(f"<b>{esc(t)}</b>" for t in nxt["buy_tomorrow"]) + "</p>"
        live_html = (
            f'<div class="big">${eq.iloc[-1]:,.0f} <small>{pct(live_stats["total_return"])} since '
            f'{live_stats["start"]:%d %b %Y} · SPY {pct(live_stats["bench_return"])}</small></div>'
            + line_chart({"Paper portfolio": (eq, "#1a9850"),
                          "S&P 500": (bench.loc[eq.index[0]:], "#8a8f98")})
            + (plan or '<p class="muted">No trades planned for next open.</p>')
            + "<h3>Holdings 目前持股</h3>"
            + table(hold, ["Ticker", "Name", "Bought", "Cost", "Last", "Gain", "Next"], "No holdings yet.")
            + "<h3>Closed trades 已平倉</h3>"
            + table(closed, ["Ticker", "In", "Out", "Result", "Why sold"], "None yet.")
            + stats_block(live_stats))

    # ---- backtest ----
    bt_rows = [[f"<b>{esc(r.ticker)}</b>", r.entry_date.strftime("%d %b %y"),
                r.exit_date.strftime("%d %b %y"), pct(r.return_pct), esc(r.reason)]
               for r in bt.trades.sort_values("return_pct", ascending=False).itertuples()] \
        if len(bt.trades) else []
    bt_html = (
        f'<p class="muted">Same rules replayed over {bt_stats["start"]} → {bt_stats["end"]}, '
        f'starting with ${config.STARTING_POT:,.0f}. Uses today\'s S&P 500 list, '
        f'which flatters results slightly (firms that dropped out are missing).</p>'
        + line_chart({"Backtest": (bt.equity, "#1a9850"),
                      "S&P 500": (bench.loc[bt.equity.index[0]:], "#8a8f98")})
        + stats_block(bt_stats)
        + "<details><summary>All backtest trades (best first)</summary>"
        + table(bt_rows, ["Ticker", "In", "Out", "Result", "Why sold"]) + "</details>")

    lookup = {t: [LABELS.get(today[t], "–"), universe["name"].get(t, ""), round(float(c.at[day, t]), 2)]
              for t in today.index if t in universe.index and pd.notna(today[t])}

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>US Stock Signals 美股訊號</title>
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,"PingFang HK","Microsoft JhengHei",sans-serif;margin:0;background:#f6f7f9;color:#1d2125}}
header{{background:#1d2125;color:#fff;padding:14px 16px}} header h1{{font-size:18px;margin:0}}
header p{{margin:4px 0 0;font-size:13px;color:#c8ccd2}}
main{{max-width:900px;margin:auto;padding:12px}}
.card{{background:#fff;border-radius:10px;padding:14px;margin-bottom:12px;box-shadow:0 1px 2px #0001}}
.tag{{color:#fff;border-radius:4px;padding:2px 6px;font-size:12px;white-space:nowrap}}
.tabs{{display:flex;gap:6px;margin-bottom:10px;overflow-x:auto}}
.tabs button{{border:0;background:#e3e5e8;padding:8px 12px;border-radius:18px;font-size:14px;white-space:nowrap}}
.tabs button.on{{background:#1d2125;color:#fff}}
.pane{{display:none}} .pane.on{{display:block}}
.tw{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{text-align:left;padding:6px;border-bottom:1px solid #eee;white-space:nowrap}}
th{{color:#666;font-weight:500}} .muted{{color:#777;font-size:13px}}
.big{{font-size:26px;font-weight:600}} .big small{{font-size:13px;color:#666;font-weight:400}}
.chart{{width:100%;height:auto}} .legend{{font-size:12px;margin-bottom:8px}}
input{{width:100%;padding:10px;font-size:16px;border:1px solid #ccc;border-radius:8px;box-sizing:border-box}}
h2{{font-size:16px;margin:4px 0 8px}} h3{{font-size:14px;margin:14px 0 6px}}
</style></head><body>
<header><h1>US Stock Signals 美股訊號燈</h1>
<p>Close of {day:%a %d %b %Y} · S&P 500 · auto-updated after US close</p></header>
<main>
<div class="card">{summary}<p class="muted">🆕 = label changed today</p>
<input id="q" placeholder="Look up a ticker, e.g. NVDA" autocapitalize="characters"><div id="qr"></div></div>
<div class="tabs">
<button class="on" data-p="sig">Signals 訊號</button>
<button data-p="live">Paper portfolio 模擬倉位</button>
<button data-p="bt">2-year backtest 回測</button>
<button data-p="rules">Rules 規則</button></div>

<div class="pane on" id="sig">
<div class="card"><h2>{tag(BUY)} Buy signals</h2>{table(sig_rows(BUY), sig_cols)}</div>
<div class="card"><h2>{tag(BOTTOM)} Bottom-watch (not auto-bought)</h2>{table(sig_rows(BOTTOM), sig_cols)}</div>
<div class="card"><h2>{tag(AVOID)} Newly turned Avoid today</h2>{table(sig_rows(AVOID, True), sig_cols)}</div>
</div>
<div class="pane" id="live"><div class="card">{live_html}</div></div>
<div class="pane" id="bt"><div class="card">{bt_html}</div></div>
<div class="pane" id="rules"><div class="card">
<h2>How labels are set (daily close)</h2>
<p>{tag(BUY)} Price above 50-day avg, 50-day above 200-day; MACD turned positive in last {config.MACD_CROSS_LOOKBACK} days;
RSI {config.BUY_RSI_MIN}–{config.BUY_RSI_MAX}; volume ≥ {config.BUY_VOL_RATIO}× its 20-day average.</p>
<p>{tag(BOTTOM)} Below 200-day avg, near 52-week low or RSI &lt; {config.BOTTOM_RSI_MAX}, and RSI rising 2 days in a row.</p>
<p>{tag(AVOID)} Price below 50-day avg, 50-day below 200-day, MACD negative.</p>
<p>{tag(WATCH)} Everything else.</p>
<h2>Paper portfolio</h2>
<p>Starts with ${config.STARTING_POT:,.0f}, no new money. Up to {config.MAX_POSITIONS} holdings, each about 1/{config.MAX_POSITIONS} of current value.
Signals read at close, trades at next day's open, {config.COST_PCT:.1%} cost per trade.
Sells when a stock turns Avoid, closes below its 50-day average, or falls {config.STOP_LOSS_PCT:.0%} below cost.
If more Buy signals than free slots, the strongest 3-month performers go first.</p>
<p class="muted">Rule-based experiment, not advice. Past results do not predict future ones.</p>
</div></div>
</main>
<script>
const L={json.dumps(lookup)};
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{{
 document.querySelectorAll('.tabs button,.pane').forEach(e=>e.classList.remove('on'));
 b.classList.add('on');document.getElementById(b.dataset.p).classList.add('on');}});
document.getElementById('q').oninput=e=>{{const t=e.target.value.trim().toUpperCase().replace('.','-');
 const r=L[t];document.getElementById('qr').innerHTML=!t?'':r?`<p><b>${{t}}</b> ${{r[1]}} · ${{r[2]}} → <b>${{r[0]}}</b></p>`:'<p class="muted">Not found</p>';}};
</script></body></html>"""
    out_path.write_text(page, encoding="utf-8")
