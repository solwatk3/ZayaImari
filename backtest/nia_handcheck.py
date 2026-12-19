"""
nia_handcheck.py

Step 2 of the Nia 2.0 build plan: hand-check a handful of days BEFORE any
full run. This is not the test. It only shows, day by day, what the code saw
and did, so Sol and J can check it against the rulebook.

Which days (fixed rule, decided before looking at any result):
  - Two windows of three months: 2016-03-01 to 2016-05-31 (older, smaller
    prices) and 2024-03-01 to 2024-05-31 (recent). (First tried two weeks each:
    no trades at all, because the 1-hour trend was chop most of the time.)
  - About 30 days before each window are loaded only to warm up the ATR and
    the 1-hour trend.
  - In each window, charts are drawn for: the first 3 days with a trade, the
    first day with a setup skipped by the cost filter, and the first day with
    an armed level that never became a trade. A day can count for more than one.
  - Every day in both windows is in log.csv; picked days are also in handcheck.md.

Output folder: backtest/results/nia-handcheck/
  - one chart picture per picked day (charts/)
  - handcheck.md: the picked days with their charts and step-by-step log
  - log.csv, trades.csv, skipped.csv: everything, for checking numbers

Run on the Mac:  cd backtest  then  uv run python nia_handcheck.py
"""
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")                       # draw to files only, no window
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

import nia_strategy as ns

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results", "nia-handcheck")

# (warm-up start, first day checked, last day checked)
WINDOWS = [("2016-02-01", "2016-03-01", "2016-05-31"),
           ("2024-02-01", "2024-03-01", "2024-05-31")]

# Colors: candles green/red (price up/down). Green / red otherwise only for
# profit / loss (target and stop). Trend band: blue = up, orange = down.
UP, DOWN, GOLD, NAVY = "#1E7B45", "#B3261E", "#C9A227", "#0A2E7A"
TREND_COLOR = {"up": "#257de0", "down": "#f47230", "chop": "#9A9A9A", "none": "#E6E1DA"}
LEVEL = "#6a4ce2"                           # violet for swing levels


def pick_days(trades, skipped, log, first, last):
    """Applies the fixed picking rule to one window and returns the days, in order,
    each with the reasons it was picked."""
    inside = lambda days: sorted(d for d in set(days) if first <= d <= last)
    picks = {}
    for d in inside(trades["day"] if len(trades) else [])[:3]:
        picks.setdefault(d, []).append("trade")
    for d in inside(skipped.loc[skipped["reason"] == "cost", "day"] if len(skipped) else [])[:1]:
        picks.setdefault(d, []).append("cost-filter skip")
    for d in inside(skipped.loc[skipped["reason"] == "slope", "day"] if len(skipped) else [])[:1]:
        picks.setdefault(d, []).append("slope-filter stop")
    armed = set(log.loc[log["kind"] == "armed", "day"])
    traded = set(trades["day"]) if len(trades) else set()
    skipd = set(skipped["day"]) if len(skipped) else set()
    for d in inside(armed - traded - skipd)[:1]:
        picks.setdefault(d, []).append("armed, no trade")
    return dict(sorted(picks.items()))


def draw_day(day, c5d, c1h, day_log, day_trades, out_path, reasons):
    """Draws one day 8:30-11:35: 5-minute candles, the 1-hour trend band on top,
    confirmed swings, armed levels and what happened to each, and any trades
    (Test A exit as a box, Test B exit as a hollow marker)."""
    d5 = c5d[c5d["start"].dt.strftime("%H:%M") < "11:35"].reset_index(drop=True)
    xs = np.arange(len(d5))
    fig, ax = plt.subplots(figsize=(14, 7))
    plt.rcParams.update({"font.size": 9})
    ax.grid(color="#EEEEEE"); ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    # Price range from candles and trade levels.
    prices = list(d5["low"]) + list(d5["high"])
    for t in day_trades.itertuples():
        prices += [t.stop_price, t.target_price]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.10
    ax.set_ylim(lo - pad, hi + pad * 2.2)
    ax.set_xlim(-1, len(d5))

    # 1-hour trend band across the top (trend known at each candle's close).
    band_y = hi + pad * 1.4
    for i, row in d5.iterrows():
        tr = ns.trend_at(c1h, row["end"])
        ax.add_patch(plt.Rectangle((i - 0.5, band_y), 1, pad * 0.6, color=TREND_COLOR[tr], lw=0,
                                   hatch="///" if tr == "chop" else None, alpha=0.9))

    # Candles.
    for i, r in d5.iterrows():
        col = UP if r["close"] > r["open"] else DOWN if r["close"] < r["open"] else "#555555"
        ax.vlines(i, r["low"], r["high"], color=col, lw=0.9)
        ax.add_patch(plt.Rectangle((i - 0.32, min(r["open"], r["close"])), 0.64,
                                   max(abs(r["close"] - r["open"]), 0.1), color=col, alpha=0.75))

    lg = day_log[day_log["idx"] < len(d5)]
    # Confirmed swings: small violet triangles just past the wick tip, so they never sit on the candle.
    for r in lg[lg["kind"] == "swing"].itertuples():
        swing_i = int(r.idx) - 2
        ax.plot(swing_i, r.price + r.side * pad * 0.2, marker="v" if r.side > 0 else "^", color=LEVEL, ms=6,
                markeredgecolor="white", zorder=5)

    # Text never goes on the candles. Price labels go in a margin on the right,
    # trade details go in a line under the chart.
    margin = []                     # (price, text, color) for the right margin
    info = []                       # lines of trade details under the chart

    # Armed levels: a line from the break to where the level ended (label in the margin).
    for r in lg[lg["kind"] == "armed"].itertuples():
        later = lg[(lg["idx"] > r.idx) & (lg["price"] == r.price) & (lg["side"] == r.side)
                   & lg["kind"].isin(["expired", "skipped", "slope", "entry"])]
        end_i = int(later["idx"].iat[0]) if len(later) else len(d5) - 1
        how = later["kind"].iat[0] if len(later) else "open"
        ax.hlines(r.price, r.idx - 0.4, end_i + 0.4, color=LEVEL, lw=1.6,
                  linestyle="-" if how == "entry" else "--")
        label = {"expired": "expired", "skipped": "skipped (cost)", "slope": "ended (slope)", "entry": "entry", "open": ""}[how]
        margin.append((r.price, f"level {r.price:.2f} {label}".strip(), LEVEL))

    # Pullback candle: a navy outline around the whole candle (no letter on the level line).
    for r in lg[lg["kind"] == "pullback"].itertuples():
        i = int(r.idx)
        ax.add_patch(plt.Rectangle((i - 0.48, d5["low"].iat[i] - pad * 0.04), 0.96,
                                   d5["high"].iat[i] - d5["low"].iat[i] + pad * 0.08,
                                   fill=False, ec=NAVY, lw=1.4, ls="--", zorder=6))

    # Trades: entry, stop (red = loss level), target (green = profit level), exits.
    def ix(ts):
        """5-minute candle index that holds this time."""
        return int(d5.index[d5["start"] <= ts][-1]) if (d5["start"] <= ts).any() else 0
    for t in day_trades.itertuples():
        d = 1 if t.direction == "long" else -1
        i1, xa, xb = ix(t.entry_time), ix(t.A_exit_time), ix(t.B_exit_time)
        ax.axvspan(i1 - 0.5, xa + 0.5, color=GOLD, alpha=0.10, lw=0)
        ax.hlines(t.stop_price, i1 - 0.5, xa + 0.5, color=DOWN, lw=1.3)
        ax.hlines(t.target_price, i1 - 0.5, xa + 0.5, color=UP, lw=1.3)
        ax.hlines(t.entry_price, i1 - 0.5, xa + 0.5, color=NAVY, lw=1, linestyle=":")
        # Entry arrow starts outside the entry candle (below it for a buy, above for a sell).
        tip = d5["low"].iat[i1] if d > 0 else d5["high"].iat[i1]
        ax.annotate("", xy=(i1, tip - d * pad * 0.05), xytext=(i1, tip - d * pad * 0.6),
                    arrowprops=dict(arrowstyle="-|>", color=NAVY if d > 0 else DOWN, lw=2))
        # Exits: filled dot = Test A, hollow ring = Test B, both just right of the exit candle.
        ax.plot(xa + 0.75, t.A_exit_fill, marker="o", ms=7, color=UP if t.A_net_usd > 0 else DOWN, zorder=7)
        ax.plot(xb + 0.75, t.B_exit_fill, marker="o", ms=12, mfc="none", mec=UP if t.B_net_usd > 0 else DOWN,
                mew=1.6, zorder=7)
        margin += [(t.entry_price, f"{'BUY' if d > 0 else 'SELL'} {t.entry_price:.2f}", NAVY if d > 0 else DOWN),
                   (t.stop_price, f"stop {t.stop_price:.2f}", DOWN),
                   (t.target_price, f"2R target {t.target_price:.2f}", UP)]
        # Plain words for how each test ended. "\\$" keeps matplotlib from reading $ as math.
        how = {"target": "hit 2R target", "stop": "stopped out", "breakeven": "breakeven stop", "11:30": "closed"}
        info.append(f"{'BUY' if d > 0 else 'SELL'} {hhmm(t.entry_time)} at {t.entry_price:.2f}   |   "
                    f"Test A: {how[t.A_exit_reason]} at {hhmm(t.A_exit_time)}, {t.A_net_R:+.2f}R ({t.A_net_usd:+.2f} \\$)   |   "
                    f"Test B: {how[t.B_exit_reason]} at {hhmm(t.B_exit_time)}, {t.B_net_R:+.2f}R ({t.B_net_usd:+.2f} \\$)")

    # Right margin: room for labels, spread apart so none overlap.
    ax.set_xlim(-1, len(d5) + 7)
    ax.axvline(len(d5) - 0.3, color="#DDDDDD", lw=0.8)
    gap = (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.045
    placed = []
    for price, text, color in sorted(margin):
        y = max([price] + [p + gap for p in placed[-1:]])
        placed.append(y)
        ax.annotate(text, xy=(len(d5) - 0.3, price), xytext=(len(d5) + 0.2, y), fontsize=8, color=color,
                    va="center", ha="left", arrowprops=dict(arrowstyle="-", color=color, lw=0.6))
    if info:
        ax.text(0, -0.2, "\n".join(info), transform=ax.transAxes, fontsize=9, color="#222222", va="top",
                bbox=dict(boxstyle="round,pad=0.4", fc="#FAF8F5", ec="#E6E1DA"))

    step = 6
    ax.set_xticks(xs[::step])  # times along the bottom
    ax.set_xticklabels(d5["start"].dt.strftime("%H:%M").iloc[::step])
    ax.set_title(f"Nia 2.0 hand-check  {day}  (picked for: {', '.join(reasons)})", loc="left",
                 fontsize=12, fontweight="bold", pad=26)
    ax.text(0, 1.015, "5-minute candles, MNQ prices (QQQ x 41). Top band = 1-hour trend at each candle's close. "
            "Triangles = confirmed swings. Dashed navy box = pullback candle.", transform=ax.transAxes, fontsize=8.5,
            color="#555555")
    handles = [Patch(color=TREND_COLOR[k], label=f"1h {k}") for k in ("up", "down", "chop", "none")]
    handles += [plt.Line2D([], [], color=LEVEL, lw=1.6, label="level that became a trade"),
                plt.Line2D([], [], color=LEVEL, lw=1.6, ls="--", label="level that expired / was skipped"),
                plt.Line2D([], [], color=DOWN, lw=1.3, label="stop"),
                plt.Line2D([], [], color=UP, lw=1.3, label="2R target"),
                plt.Line2D([], [], marker="o", color="#555555", ls="", label="Test A exit"),
                plt.Line2D([], [], marker="o", mfc="none", mec="#555555", ms=9, ls="", label="Test B exit")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=6, frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=130, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def hhmm(ts):
    """A timestamp as "HH:MM" text."""
    return pd.Timestamp(ts).strftime("%H:%M")


def main():
    """Runs both windows, picks the days, writes charts, the log and handcheck.md."""
    os.makedirs(os.path.join(OUT, "charts"), exist_ok=True)
    all_t, all_s, all_l, md = [], [], [], []
    md.append("# Nia 2.0 - Hand-check days\n")
    md.append("Not the test. These days show what the code saw and did, to check it against "
              "`docs/nia-2-rulebook-v1.1.md` before the one full run.\n")
    md.append("Days picked by a fixed rule (see `backtest/nia_handcheck.py`). Times are Central. "
              "A log line's time is when the candle CLOSED; (candle HH:MM) is when it started.\n")

    for warm, first, last in WINDOWS:
        minutes = ns.load_minutes(warm, last)
        trades, skipped, log, c5, c1h = ns.run_test(minutes, first, last)
        all_t.append(trades); all_s.append(skipped); all_l.append(log)
        picks = pick_days(trades, skipped, log, first, last)
        md.append(f"\n## Window {first} to {last}\n")
        md.append(f"- Trades: {len(trades)} | skipped by cost filter: {(skipped['reason'] == 'cost').sum() if len(skipped) else 0} | "
                  f"ended by slope filter: {(skipped['reason'] == 'slope').sum() if len(skipped) else 0} | "
                  f"days picked: {len(picks)}\n")
        for day, reasons in picks.items():
            c5d = c5[c5["day"] == day]
            dl = log[log["day"] == day]
            dt = trades[trades["day"] == day] if len(trades) else trades
            name = f"{day}.png"
            draw_day(day, c5d, c1h, dl, dt, os.path.join(OUT, "charts", name), reasons)
            md.append(f"\n### {day} - {', '.join(reasons)}\n")
            md.append(f"![{day}](charts/{name})\n")
            md.append("| Closed | Candle | What happened |\n|---|---|---|\n")
            for r in dl.itertuples():
                md.append(f"| {r.time} | {r.candle} | {r.event} |\n")

    pd.concat(all_t).to_csv(os.path.join(OUT, "trades.csv"), index=False)
    pd.concat(all_s).to_csv(os.path.join(OUT, "skipped.csv"), index=False)
    pd.concat(all_l).drop(columns=["idx"]).to_csv(os.path.join(OUT, "log.csv"), index=False)
    with open(os.path.join(OUT, "handcheck.md"), "w") as f:
        f.write("".join(md))
    print(f"Hand-check written to {OUT}")


if __name__ == "__main__":
    main()
