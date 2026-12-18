"""Sample trade charts for mentor reports, all drawn the same easy-to-read way.

One function, draw_trade_chart(), makes one chart picture of one trade:
- 5-minute candles for the trade's day, a bit lighter so the lines stand out
- the 9 / 21 / 50 EMAs and VWAP, each with a colored name tag at its right end
  (slower line = thicker line; VWAP is black and dashed)
- labeled entry (BUY / SELL) and exit boxes with price, time and result; a navy arrow under each
  buy and a red arrow over each sell, just outside the candle so nothing covers it
- the starting stop (red), +1R and +2R (green) as labeled lines while the trade was open
- light gold shading for the time in the trade, and an optional striped window
  (for example the 10:00-12:00 midday skip)
- the legend below the chart, never on top of the candles

Color rule: green only means profit and red only means loss. The candles are the
one exception (green = price went up, red = went down), the same as TradingView.

Needs matplotlib, which is not part of the bot itself. Report scripts that make
mentor packages import this file.

Example:
    from sample_chart import draw_trade_chart
    draw_trade_chart(day_candles, trade, "Best trade of 2016-2020 (highest R)",
                     "images/sample-1.png", shade=("10:00", "12:00", "Midday skip 10:00-12:00 (no new entries)"))
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")                      # draw to files only, no window
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

# Price up / down for the candles, and the same green / red for profit / loss everywhere else.
UP, DOWN = "#1E7B45", "#B3261E"
GOLD = "#C9A227"
BUY = "#0A2E7A"                            # navy buy arrows (the 9 EMA is a brighter blue)

# The indicator lines: (column in the candle table, color, name, line style, width).
# Blue, orange, purple and black, never green or red.
LINES = [("ema_fast", "#1F6FEB", "9 EMA", "-", 2.0),
         ("ema_mid", "#E08A00", "21 EMA", "-", 2.2),
         ("ema_slow", "#7A3CC2", "50 EMA", "-", 2.6),
         ("vwap", "#111111", "VWAP", "--", 1.8)]


def _get(trade, name, default=None):
    """Reads one field from a trade (a dict or a pandas row); blank values count as missing."""
    v = trade.get(name, default) if hasattr(trade, "get") else default
    try:
        if v is None or pd.isna(v):
            return default
    except (TypeError, ValueError):
        pass
    return v


def draw_trade_chart(day_candles, trade, title, out_path, shade=None, bar_minutes=5, dpi=150):
    """Draws one trade on its day's candles and saves the picture to out_path.

    day_candles: one day's candles with columns timestamp, open, high, low, close,
                 ema_fast, ema_mid, ema_slow, vwap (as made by ema_strategy.add_indicators).
    trade:       one row of a trades file (side, entry_time, exit_time, entry_price,
                 stop_price, avg_exit_price, target_1, target_2, profit, initial_risk,
                 exit_reason, stop_points; swing_price and swing_time are optional).
    title:       the headline, for example "Largest dollar loss of 2016-2020".
    shade:       optional (start "HH:MM", end "HH:MM", label) striped window.
    """
    d = day_candles.reset_index(drop=True)
    xs = np.arange(len(d))
    hm = d["timestamp"].dt.strftime("%H:%M")

    # The candle a time falls in (the last candle that starts at or before it).
    def idx(ts):
        return int(d.index[d["timestamp"] <= pd.Timestamp(ts)][-1])

    long = _get(trade, "side") == "long"
    entry_px, exit_px, stop_px = float(_get(trade, "entry_price")), float(_get(trade, "avg_exit_price")), float(_get(trade, "stop_price"))
    t1, t2 = _get(trade, "target_1"), _get(trade, "target_2")
    profit = float(_get(trade, "profit", 0.0))
    risk = _get(trade, "initial_risk")
    r = _get(trade, "R", profit / float(risk) if risk else 0.0)
    i1, x1 = idx(_get(trade, "entry_time")), idx(_get(trade, "exit_time"))
    result_color = UP if profit > 0 else DOWN

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": "#EEEEEE", "axes.axisbelow": True})
    fig, ax = plt.subplots(figsize=(13, 6.6))

    # Price range: every candle plus every marked level, with a little room.
    levels = [entry_px, exit_px, stop_px] + [float(v) for v in (t1, t2) if v is not None]
    lo, hi = min(d["low"].min(), *levels), max(d["high"].max(), *levels)
    pad = (hi - lo) * 0.08
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_xlim(-1, len(d) - 0.5)

    # Optional striped window (for example the midday skip), labeled along the bottom.
    if shade:
        win = d.index[(hm >= shade[0]) & (hm < shade[1])]
        if len(win):
            ax.axvspan(win.min() - 0.5, win.max() + 0.5, facecolor="none", edgecolor="#D8D2C6", hatch="///", lw=0, zorder=0)
            ax.text((win.min() + win.max()) / 2, lo - pad * 0.55, shade[2], fontsize=8.5, color="#8A8170", ha="center",
                    va="center", bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))

    # Light gold shading for the time in the trade.
    ax.axvspan(i1 - 0.5, x1 + 0.5, color=GOLD, alpha=0.08, lw=0, zorder=0)

    # Candles, a bit lighter so the indicator lines stand out on top.
    for j, c in d.iterrows():
        col = UP if c["close"] >= c["open"] else DOWN
        ax.vlines(j, c["low"], c["high"], color=col, lw=0.8, alpha=0.55, zorder=1)
        ax.add_patch(plt.Rectangle((j - 0.32, min(c["open"], c["close"])), 0.64,
                                   max(abs(c["close"] - c["open"]), 0.25), color=col, alpha=0.55, zorder=1))

    # Indicator lines.
    for col, color, name, style, width in LINES:
        ax.plot(xs, d[col], color=color, lw=width, ls=style, label=name, zorder=3)

    # Starting stop, +1R and +2R: a strong dotted line while the trade was open, a faint guide line
    # back to the left edge, and a label with the price at the left edge (spaced so labels never overlap).
    marks = [(stop_px, DOWN, f"Starting stop {stop_px:,.2f}")]
    if t1 is not None:
        marks.append((float(t1), UP, f"+1R {float(t1):,.2f}"))
    if t2 is not None:
        marks.append((float(t2), UP, f"+2R {float(t2):,.2f}"))
    marks.append((entry_px, "#111111", f"Entry {entry_px:,.2f}"))
    label_gap, label_ys = (hi - lo + 2 * pad) * 0.04, []
    for price, color, text in sorted(marks):
        if color != "#111111":
            ax.hlines(price, i1, x1, color=color, lw=1.6, ls=":", zorder=2)
        ax.hlines(price, -0.5, i1, color=color, lw=0.8, ls=":", alpha=0.35, zorder=2)
        y = max(price, label_ys[-1] + label_gap) if label_ys else price
        label_ys.append(y)
        ax.text(-0.3, y, text, color=color, fontsize=8.5, va="center", ha="left", fontweight="bold", zorder=7,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))

    # The swing the starting stop came from (if the trade file has it).
    swing_px, swing_t = _get(trade, "swing_price"), _get(trade, "swing_time")
    if swing_px is not None and swing_t is not None:
        try:
            si = idx(swing_t)
            sc = d.iloc[si]
            sy = sc["low"] - (hi - lo + 2 * pad) * 0.02 if long else sc["high"] + (hi - lo + 2 * pad) * 0.02
            ax.scatter([si], [sy], marker="^" if long else "v", s=55, color="#4A4E8C", zorder=5)
            ax.annotate("Swing", (si, sy), xytext=(0, -12 if long else 10), textcoords="offset points",
                        ha="center", va="center", fontsize=8, color="#4A4E8C")
        except IndexError:
            pass                            # swing was before the first candle shown

    # Indicator name tags at the right end of each line, pushed apart so they never overlap.
    ends = sorted([(float(d[col].iloc[-1]), color, name) for col, color, name, _, _ in LINES if pd.notna(d[col].iloc[-1])])
    gap, placed = (hi - lo + 2 * pad) * 0.045, []
    for v, color, name in ends:
        y = max(v, placed[-1] + gap) if placed else v
        placed.append(y)
        ax.annotate(name, xy=(len(d) - 1, v), xytext=(len(d) + 1.2, y), color="white", fontsize=9, fontweight="bold",
                    va="center", bbox=dict(boxstyle="round,pad=0.3", fc=color, ec="none"),
                    arrowprops=dict(arrowstyle="-", color=color, lw=1), annotation_clip=False)

    # Entry and exit marks sit just OUTSIDE their candle so they never cover it (TradingView style):
    # buys are marked below the candle, sells above. A short black tick beside the candle shows the exact price.
    entry_t, exit_t = str(_get(trade, "entry_time"))[11:16], str(_get(trade, "exit_time"))[11:16]
    off = (hi - lo + 2 * pad) * 0.025

    def mark(i, price, buy, text, edge, text_color):
        # Navy arrow under a buy (pointing up at the candle), red arrow over a sell (pointing down).
        c = d.iloc[i]
        base = c["low"] if buy else c["high"]
        sign = -1 if buy else 1
        tip, tail = base + sign * off * 0.4, base + sign * off * 2.4
        ax.hlines(price, i + 0.4, i + 1.0, color="#111111", lw=2.2, zorder=6)
        ax.annotate("", xy=(i, tip), xytext=(i, tail), zorder=6,
                    arrowprops=dict(arrowstyle="-|>", color=BUY if buy else DOWN, lw=3, mutation_scale=20, shrinkA=0, shrinkB=0))
        ax.annotate(text, (i, tail), xytext=(0, -24 if buy else 22), textcoords="offset points", ha="center", va="center",
                    fontsize=9, fontweight="bold", color=text_color, zorder=7, bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=edge))

    mark(i1, entry_px, long, f"{'BUY' if long else 'SELL'} {entry_px:,.2f}\n{entry_t}", "#111", "#111")
    mark(x1, exit_px, not long, f"EXIT {exit_px:,.2f}\n{exit_t}  {r:+.2f}R", result_color, result_color)

    # Time axis every 30 minutes.
    step = max(1, 30 // bar_minutes)
    ax.set_xticks(xs[::step])
    ax.set_xticklabels(hm[::step], fontsize=9)
    ax.set_ylabel("MNQ price")

    # Headline, then one smaller line with the facts.
    day = pd.Timestamp(str(_get(trade, "entry_time"))[:10])
    reason = str(_get(trade, "exit_reason", ""))
    reason = reason[:1].upper() + reason[1:]          # first letter only, so "+2R" keeps its capital R
    money = f"{'+' if profit >= 0 else '-'}${abs(profit):,.2f}"
    stop_pts = _get(trade, "stop_points")
    facts = [day.strftime("%a %b %d, %Y"), "Long" if long else "Short", reason, f"{r:+.2f}R ({money})"]
    if stop_pts is not None:
        facts.append(f"stop {float(stop_pts):g} pts")
    facts.append(f"{bar_minutes}-min bars, Central Time")
    fig.suptitle(title, x=0.06, ha="left", fontweight="bold", fontsize=13)
    ax.set_title("  |  ".join(facts).replace("$", r"\$"), loc="left", fontsize=9.5, color="#555")

    # Legend below the chart.
    handles, names = ax.get_legend_handles_labels()
    handles.append(Patch(fc=GOLD, alpha=0.25))
    names.append("In the trade")
    if shade:
        handles.append(Patch(fc="none", ec="#D8D2C6", hatch="///"))
        names.append(shade[2].split(" (")[0])
    ax.legend(handles, names, frameon=False, fontsize=9, ncol=6, loc="upper center", bbox_to_anchor=(0.5, -0.07))

    fig.tight_layout(rect=(0, 0, 0.93, 1))
    fig.savefig(out_path, dpi=dpi)
    plt.close(fig)
    return out_path
