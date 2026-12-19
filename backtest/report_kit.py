"""Report kit: the parts every mentor report repeats, in one place.

A mentor report script only writes its new analysis (its numbers, charts and
wording). This file does the rest:
- session_setup():   makes the code run in a session shell (system python3, stub dotenv)
- record_runs():     records test runs in the dashboard History, like the Run button does
- load_trades():     reads a trades file and adds R, year, month and day columns
- summary_stats(), cost_stats(), edge_vs_luck(): the standard numbers, judged in R
- day_candles():     the 5-minute candles (with EMAs and VWAP) for sample charts
- standard_samples(): the fixed sample-trade rule
- series_colors():   the fixed chart color for each variation (blue, orange, violet, pink)
- Report.line_chart() / Report.bar_chart(): one call makes the PDF picture AND the
                     drawn, tappable chart in the HTML, from the same numbers
- Report:            the package itself: folder layout, PDF pages and tables,
                     sample trade charts, data files, number checks, the zip,
                     and the headline line in dashboard/reports.json.
                     Every PDF piece is also added to <name>.html (one file,
                     works on iPad), built by the html_report folder here.

Example (the short version of a report script):
    import report_kit as rk
    rk.session_setup()
    rep = rk.Report("EMA Cross", "2026-12-18 Untested years 2016-2020",
                    "12 Rejection + EMA slope: the untested years 2016-2020",
                    data_note="Backtest on QQQ 5-minute data scaled to MNQ size, 2016-2020.")
    t = rk.load_trades("~/work/oos/off_trades.csv")
    ... analysis, rep.save_csv(...), rep.page(...), rep.table(...), rep.samples(...) ...
    rep.recount_summary(summary_df, {"Original": "~/work/oos/off_trades.csv"})
    rep.finish(headline="One line for the Reports tab.")

Needs fpdf2, pandas and matplotlib (all in pyproject.toml).
"""
import csv
import datetime as dt
import json
import math
import os
import shutil
import sys
import zipfile
from pathlib import Path

import pandas as pd

BACKTEST_DIR = Path(__file__).resolve().parent
# html_report/ (folder) is a copy of Claude_Projects/_shared/html-report/html_report/
if str(BACKTEST_DIR) not in sys.path:
    sys.path.insert(0, str(BACKTEST_DIR))
from html_report import HTMLReport, check as check_html
REPO = BACKTEST_DIR.parent
PACKAGES = REPO / "mentor-packages"
REPORTS_JSON = REPO / "dashboard" / "reports.json"

# Brand colors for the PDF, the same as the dashboard PDFs, as (red, green, blue).
INK = (17, 17, 17)
GOLD = (201, 162, 39)
MUTED = (107, 107, 107)
SOFT = (250, 248, 245)
PASS_FILL = (234, 245, 236)     # light green box = passed
FAIL_FILL = (255, 244, 224)     # light amber box = did not pass

# Chart colors for strategy variations, always in this order: the 1st variation
# is blue, the 2nd orange, the 3rd violet, the 4th pink. Checked as a set so
# colorblind readers can tell them apart too. Green and red are left out on
# purpose: in Zaya they only ever mean profit and loss. Yellow is left out
# because it shades the untested years.
SERIES_COLORS = ["#257de0", "#f47230", "#6a4ce2", "#ee7fac"]
BEFORE_COSTS_ALPHA = 0.55       # before-costs lines: same color, dashed, this see-through
# The look of every PDF chart made by Report.line_chart / Report.bar_chart.
_CHART_STYLE = {"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                "axes.grid": True, "grid.color": "#e6e6e6", "axes.axisbelow": True}


def series_colors(names):
    """Gives each variation its color, in the fixed order above:
    series_colors(["Original", "1A"]) -> {"Original": "#257de0", "1A": "#f47230"}.
    Draw after-costs lines solid (lw=2) and before-costs lines in the SAME color,
    dashed (ls="--", lw=1.2, alpha=BEFORE_COSTS_ALPHA). Keep the legend on.
    More than 4 variations do not fit one chart: split it into smaller charts."""
    names = list(names)
    if len(names) > len(SERIES_COLORS):
        raise ValueError(f"{len(names)} variations is too many for one chart (max {len(SERIES_COLORS)}). Split the chart.")
    return dict(zip(names, SERIES_COLORS))


# ---------------------------------------------------------------- session setup

def session_setup():
    """Gets the bot's code ready to import in a session shell.
    The shell uses the system python3 (never uv run), which does not have
    python-dotenv, so a do-nothing stand-in is written to ~/work/shim.
    Safe to call more than once. On the Mac (uv run) it changes nothing that matters."""
    shim = Path("~/work/shim").expanduser()
    shim.mkdir(parents=True, exist_ok=True)
    stub = shim / "dotenv.py"
    if not stub.exists():
        stub.write_text("def load_dotenv(*a, **k):\n    return False\n")
    for p in (str(BACKTEST_DIR), str(shim)):
        if p not in sys.path:
            sys.path.insert(0, p)


def record_runs(names, note, window, backfill=False):
    """Records test runs in the dashboard History, exactly like the Run button.
    names:    variation names (they must already exist in the dashboard)
    note:     the reason shown in History
    window:   {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
    backfill: True only for re-runs of tests first run outside the dashboard
              (those do not count toward the weekly tweak warning).
    The active variation is put back at the end, even if a run fails."""
    import subprocess
    session_setup()
    sys.path.insert(0, str(REPO / "dashboard"))
    import server
    st = server.get_strategy({"strategy": "ema"})
    active = server.read_variations(st)["active"]
    env = dict(os.environ, **server.window_env(window))
    env["PYTHONPATH"] = os.pathsep.join([str(Path("~/work/shim").expanduser()), env.get("PYTHONPATH", "")])
    try:
        for name in names:
            server.apply_variation(st, name)
            subprocess.run([sys.executable, st["script"]], cwd=str(BACKTEST_DIR), env=env, check=True)
            server.add_history(note, st, window, backfill=backfill)
            print("Recorded in History:", name)
    finally:
        server.apply_variation(st, active)


# ---------------------------------------------------------------- trades and numbers

def load_trades(path):
    """Reads a trades file (as written by ema_backtest) and adds:
    R (after costs), Rg (before costs), exit_ts, year (of entry), month and day (of exit).
    Rows are sorted by exit time, the order money actually came in."""
    t = pd.read_csv(os.path.expanduser(str(path)))
    t["exit_ts"] = pd.to_datetime(t.exit_time, utc=True)
    t = t.sort_values("exit_ts").reset_index(drop=True)
    t["R"] = t.profit / t.initial_risk
    t["Rg"] = t.gross_profit / t.initial_risk
    t["year"] = t.entry_time.str[:4].astype(int)
    t["month"] = t.exit_time.str[:7]
    t["day"] = t.exit_time.str[:10]
    return t


def _pf(values):
    """Profit factor: total wins / total losses (both positive). None if no losses."""
    neg = -values[values < 0].sum()
    return values[values > 0].sum() / neg if neg else None


def summary_stats(name, t, years, start_balance=10000):
    """The standard summary of one version, judged in R. years = the calendar
    years to report one by one (for example range(2016, 2021)). start_balance = the
    starting balance, used for the return % numbers (returnPct, pct<year>)."""
    cr = t.R.cumsum()
    pk = cr.cummax().clip(lower=0)
    dd = pk - cr
    # Longest time from an R high until the R curve got back above it (calendar days).
    longest, start, rng, sday = 0, None, ("", ""), ""
    for ts, d, under in zip(t.exit_ts, t.day, cr < pk):
        if under and start is None:
            start, sday = ts, d
        if not under and start is not None:
            if (ts - start).days > longest:
                longest, rng = (ts - start).days, (sday, d)
            start = None
    if start is not None and (t.exit_ts.iloc[-1] - start).days > longest:
        longest, rng = (t.exit_ts.iloc[-1] - start).days, (sday, "still below at end")
    yr = t.groupby("year").R.sum().reindex(years, fill_value=0)
    mon = t.groupby("month").R.sum()
    best = t.R.sort_values(ascending=False)
    total = t.R.sum()
    # Return % per year: that year's profit / balance at the start of that year.
    usd_yr = t.groupby("year").profit.sum().reindex(years, fill_value=0)
    bal_before = start_balance + usd_yr.cumsum() - usd_yr
    pct_yr = usd_yr / bal_before * 100
    return dict(version=name, trades=len(t), totalR=round(total, 2), avgR=round(t.R.mean(), 4),
                pfR=round(_pf(t.R), 3), pfDollars=round(_pf(t.profit), 3),
                winRate=round((t.R > 0).mean() * 100, 1), maxDDR=round(dd.max(), 2), dollars1c=round(t.profit.sum(), 2),
                returnPct=round(t.profit.sum() / start_balance * 100, 1),
                profitableYearsR=int((yr > 0).sum()), bestYear=int(yr.idxmax()), bestYearR=round(yr.max(), 2),
                bestYearShare=round(yr.max() / total * 100, 1) if total > 0 else None,
                best10R=round(best.head(10).sum(), 2), best20R=round(best.head(20).sum(), 2),
                losingMonths=int((mon < 0).sum()), months=len(mon),
                longestRecoveryDays=longest, longestRecoveryFrom=rng[0], longestRecoveryTo=rng[1],
                hit2R=round(t.exit_reason.str.contains("target").mean() * 100, 1),
                fullStop=round(t.exit_reason.str.startswith("initial").mean() * 100, 1),
                longR=round(t[t.side == "long"].R.sum(), 2), shortR=round(t[t.side == "short"].R.sum(), 2),
                **{f"R{y}": round(float(yr[y]), 2) for y in years},
                **{f"usd{y}": round(float(t[t.year == y].profit.sum()), 2) for y in years},
                **{f"pct{y}": round(float(pct_yr[y]), 1) for y in years})


def cost_stats(t):
    """Before vs after costs for a group of trades, in R.
    Costs = commission + slippage, so costR = before costs - after costs."""
    return dict(trades=len(t), netR=round(t.R.sum(), 2), pfNetR=round(_pf(t.R), 3),
                grossR=round(t.Rg.sum(), 2), pfGrossR=round(_pf(t.Rg), 3),
                costR=round((t.Rg - t.R).sum(), 2),
                avgGrossR=round(t.Rg.mean(), 4), avgNetR=round(t.R.mean(), 4))


def edge_vs_luck(R):
    """How far an average R per trade is from zero, in standard errors (t),
    and how many trades it would take to reach t = 2 at the same average and spread."""
    n, avg, sd = len(R), R.mean(), R.std()
    tstat = avg / (sd / math.sqrt(n))
    need = round((2 * sd / avg) ** 2) if avg > 0 else ""     # "" = blank in the csv (no edge to prove)
    return dict(trades=n, avgR=round(avg, 4), sdR=round(sd, 3), tStat=round(tstat, 2), tradesNeededForT2=need)


# ---------------------------------------------------------------- sample trades

def day_candles(start, data_end, symbol="QQQ", minutes=5):
    """Loads the saved candle file (start .. data_end), adds the EMAs and VWAP
    at MNQ prices, and returns a function: day "YYYY-MM-DD" -> that day's candles.
    data_end must match a saved file in backtest/data, so nothing downloads."""
    session_setup()
    import data_loader
    from ema_strategy import add_indicators, to_mnq_prices
    c = add_indicators(to_mnq_prices(data_loader.load_candles(symbol, minutes, start, data_end)))
    c["day"] = c.timestamp.dt.strftime("%Y-%m-%d")
    return lambda day: c[c.day == day].reset_index(drop=True)


def standard_samples(t, period, recent_year):
    """The fixed sample-trade rule (write it in the report BEFORE the run):
    the best trade (highest R), the largest dollar loss, and the most recent
    trades in recent_year that hit the 2R target and that hit the full stop.
    Ties go to the earliest trade. Returns [(label, trade row), ...]."""
    a = t.sort_values("entry_time")
    recent = a[a.year == recent_year]
    return [(f"Best trade of {period} (highest R)", a.sort_values(["R", "entry_time"], ascending=[False, True]).iloc[0]),
            (f"Largest dollar loss of {period}", a.sort_values(["profit", "entry_time"]).iloc[0]),
            (f"Most recent {recent_year} trade that hit 2R", recent[recent.exit_reason.str.contains("target")].iloc[-1]),
            (f"Most recent {recent_year} trade that hit the full stop", recent[recent.exit_reason.str.startswith("initial")].iloc[-1])]


# ---------------------------------------------------------------- small text helpers

def pdf_text(value):
    """The PDF's built-in font only knows basic Western letters: swap curly
    quotes and long dashes for plain ones; anything else unknown becomes a ?."""
    text = str(value).replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return text.replace("\u2013", "-").replace("\u2014", "-").encode("latin-1", "replace").decode("latin-1")


def money(n, decimals=2):
    """-1234.5 -> '-$1,234.50' (decimals=0 -> '-$1,235')."""
    return ("-" if n < 0 else "") + f"${abs(n):,.{decimals}f}"


def r_text(n, decimals=1):
    """3.456 -> '+3.5R', -2 -> '-2.0R'."""
    return f"{n:+.{decimals}f}R"


# ---------------------------------------------------------------- the report

class Report:
    """One mentor package: mentor-packages/<strategy>/<name>/ with
    <name>.pdf, data/, images/, method/ and <name>.zip.

    strategy:  the strategy folder, for example "EMA Cross"
    name:      the package folder name, "YYYY-MM-DD Short title"
    title:     the line in the PDF header after the strategy name
    data_note: the footer line on every page (what data, which dates)
    test_dir:  build somewhere else instead (for trials); then reports.json is never touched
    overwrite: allow rebuilding a real package that already has a PDF
    made:      the date in the header (default today)"""

    def __init__(self, strategy, name, title, data_note, test_dir=None, overwrite=False, made=None):
        from fpdf import FPDF
        self.name, self.test = name, test_dir is not None
        self.folder = Path(os.path.expanduser(str(test_dir))) / name if self.test else PACKAGES / strategy / name
        if not self.test and (self.folder / f"{name}.pdf").exists() and not overwrite:
            raise SystemExit(f"{self.folder} already has a PDF. Use test_dir=... or overwrite=True.")
        for sub in ("data", "images", "method"):
            (self.folder / sub).mkdir(parents=True, exist_ok=True)
        self.checks = []          # (label, passed, detail)
        self.text_log = []        # every bit of text put in the PDF, for check_text()
        made = made or dt.date.today()
        header = f"ZayaImari | {strategy}: {title} | made {made:%b} {made.day}, {made.year}"
        footer = f"{data_note} Past results do not guarantee future results."

        class _PDF(FPDF):
            # A thin header line and a page footer on every page.
            def header(self):
                self.set_font("Helvetica", "", 8)
                self.set_text_color(*MUTED)
                self.cell(0, 6, pdf_text(header), new_x="LMARGIN", new_y="NEXT")
                self.ln(2)

            def footer(self):
                self.set_y(-12)
                self.set_font("Helvetica", "", 8)
                self.set_text_color(*MUTED)
                self.cell(0, 6, pdf_text(f"Page {self.page_no()}  |  {footer}"), align="C")

        self.pdf = _PDF(orientation="L", format="Letter")
        # The same report as one HTML file; every piece below is added to both.
        self.html = HTMLReport(f"{strategy}: {title}", subtitle=f"Made {made:%b} {made.day}, {made.year}",
                               footer=footer, brand="ZayaImari")
        self._html_quiet = False  # True while bullets() draws its lines, so they are not added twice
        self.pdf.set_auto_page_break(True, margin=16)
        self.pdf.set_margins(14, 10, 14)

    # ---- files

    def path(self, *parts):
        """A path inside the package folder, for example rep.path("images", "x.png")."""
        return self.folder.joinpath(*parts)

    def save_csv(self, df, name, index=False):
        """Saves a table to data/<name>.csv and returns it."""
        df.to_csv(self.path("data", f"{name}.csv"), index=index)
        return df

    def save_chart(self, fig, name, dpi=150):
        """Saves a matplotlib figure to images/<name>.png, closes it, returns the path."""
        import matplotlib.pyplot as plt
        out = self.path("images", f"{name}.png")
        fig.tight_layout()
        fig.savefig(out, dpi=dpi)
        plt.close(fig)
        return out

    # ---- PDF building blocks

    def page(self, heading=None, size=16):
        """Starts a new page, with a section heading if given."""
        self.pdf.add_page()
        if heading:
            self.html.section(heading)
            self.heading(heading, size)

    def heading(self, text, size=13):
        """A section title with a gold rule under it."""
        p = self.pdf
        self.text_log.append(text)
        last = self.html.sections[-1] if self.html.sections else None
        if not (last and last["title"] == text and not last["blocks"]):
            self.html.heading(text)
        p.set_font("Helvetica", "B", size)
        p.set_text_color(*INK)
        p.cell(0, size * 0.55, pdf_text(text), new_x="LMARGIN", new_y="NEXT")
        p.set_draw_color(*GOLD)
        p.set_line_width(0.6)
        p.line(p.l_margin, p.get_y() + 1, p.l_margin + 40, p.get_y() + 1)
        p.ln(4)

    def text(self, text, size=10, color=INK, bold=False, gap=1):
        """A wrapped paragraph."""
        self.text_log.append(text)
        if not self._html_quiet:
            if color == MUTED:
                self.html.note(text)
            else:
                self.html.text(text, bold=bold)
        self.pdf.set_font("Helvetica", "B" if bold else "", size)
        self.pdf.set_text_color(*color)
        self.pdf.multi_cell(0, size * 0.5, pdf_text(text), new_x="LMARGIN", new_y="NEXT")
        self.pdf.ln(gap)

    def note(self, text):
        """A small grey explanation line (for under a heading or a table)."""
        self.text(text, 8.5, MUTED, gap=2)

    def bullets(self, lines, size=10):
        """A bullet list, one paragraph per item."""
        self.html.bullets(lines)
        self._html_quiet = True
        for line in lines:
            self.text("-  " + line, size)
        self._html_quiet = False

    def verdict(self, text, passed, detail=None):
        """The headline box: light green if passed, light amber if not."""
        p = self.pdf
        self.text_log.extend([text, detail or ""])
        self.html.verdict(text, passed, detail)
        p.set_fill_color(*(PASS_FILL if passed else FAIL_FILL))
        p.set_text_color(*INK)
        p.set_font("Helvetica", "B", 11)
        p.multi_cell(0, 6.5, pdf_text(text), fill=True, padding=(3, 3, 1 if detail else 3), new_x="LMARGIN", new_y="NEXT")
        if detail:
            p.set_font("Helvetica", "", 9.5)
            p.multi_cell(0, 5, pdf_text(detail), fill=True, padding=(0, 3, 3), new_x="LMARGIN", new_y="NEXT")
        p.ln(4)

    def table(self, rows, widths=None, size=8.5, link=None, keys=None):
        """A table with a dark heading row. rows[0] is the heading; every cell
        is shown as text. widths in mm (default: equal, full page width).
        link + keys (HTML only): tie the table to a bar_chart(link=...) so tapping
        a row lights up its bar. keys: one per data row, "series|category"."""
        from fpdf.fonts import FontFace
        p = self.pdf
        self.html.table([[str(c) for c in row] for row in rows], link=link, keys=keys)
        if widths is None:
            widths = [(p.w - p.l_margin - p.r_margin) / len(rows[0])] * len(rows[0])
        p.set_font("Helvetica", "", size)
        p.set_text_color(*INK)
        head = FontFace(emphasis="BOLD", color=GOLD, fill_color=INK)
        # min(): a full-width table can come out a hair wider than the page from rounding
        with p.table(col_widths=widths, headings_style=head, line_height=size * 0.6, width=min(sum(widths), p.epw), align="LEFT",
                     cell_fill_color=SOFT, cell_fill_mode="ROWS", borders_layout="HORIZONTAL_LINES") as tb:
            for row in rows:
                r = tb.row()
                for cell in row:
                    self.text_log.append(str(cell))
                    r.cell(pdf_text(cell))
        p.ln(4)

    def image(self, path, max_h=120, html=True):
        """Places a picture as wide as the page allows, no taller than max_h mm.
        html=False: PDF only (used when the HTML gets a drawn chart instead)."""
        from PIL import Image
        p = self.pdf
        if html:
            self.html.image(path)
        with Image.open(path) as im:
            w_px, h_px = im.size
        max_w = p.w - p.l_margin - p.r_margin
        w = min(max_w, max_h * w_px / h_px)
        h = w * h_px / w_px
        if p.get_y() + h > p.h - 16:
            p.add_page()
        p.image(str(path), x=p.l_margin + (max_w - w) / 2, y=p.get_y(), w=w, h=h)
        p.set_y(p.get_y() + h + 4)

    # ---- charts (PDF picture + drawn HTML chart from the same numbers)

    def line_chart(self, name, series, title=None, y_label="", shade=None, y_prefix="", y_suffix="",
                   decimals=1, note=None, max_h=120, figsize=(13, 4.8)):
        """A line chart, for example cumulative R over time.
        name:   file name for images/<name>.png (the PDF copy)
        series: [{"name": ..., "x": dates, "y": values, "color": "#hex", "dashed": False}, ...]
                Use series_colors() for the colors. Before-costs lines: same color, dashed=True
                (they are drawn see-through automatically).
        shade:  optional [(start date, end date, label), ...], for example the untested years.
        Returns the PNG path."""
        import matplotlib.pyplot as plt
        series = [dict(sr, opacity=BEFORE_COSTS_ALPHA if sr.get("dashed") else 1) for sr in series]
        with plt.rc_context(_CHART_STYLE):
            fig, ax = plt.subplots(figsize=figsize)
            for sr in series:
                xs = pd.to_datetime(pd.Series(list(sr["x"])), utc=True)
                ax.plot(xs, list(sr["y"]), color=sr["color"], lw=1.2 if sr.get("dashed") else 2,
                        ls="--" if sr.get("dashed") else "-", alpha=sr["opacity"], label=sr["name"])
            for a, b, label in shade or []:
                ax.axvspan(pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"), color="#f2a600", alpha=0.08, lw=0)
                ax.text(pd.Timestamp(a, tz="UTC"), ax.get_ylim()[1] * 0.92, "  " + label, fontsize=9, color="#8A5A00")
            ax.axhline(0, color="#333", lw=0.8)
            ax.set_ylabel(y_label)
            if title:
                ax.set_title(title, loc="left", fontweight="bold")
            ax.legend(frameon=False, fontsize=8.5, ncol=2, loc="best")
            out = self.save_chart(fig, name)
        self.image(out, max_h=max_h, html=False)
        self.html.line_chart([dict(sr, x=[str(v) for v in sr["x"]]) for sr in series], title=title, y_label=y_label,
                             shade=[(str(a), str(b), label) for a, b, label in shade or []],
                             y_prefix=y_prefix, y_suffix=y_suffix, decimals=decimals, note=note)
        return out

    def bar_chart(self, name, categories, series, title=None, y_label="", y_prefix="", y_suffix="", decimals=1,
                  colors=None, shade=None, link=None, note=None, max_h=110, figsize=(13, 4)):
        """A bar chart, for example R per year for each variation (bars side by side).
        name:       file name for images/<name>.png (the PDF copy)
        categories: labels along the bottom (years, months ...)
        series:     [{"name": ..., "values": [one per category], "color": "#hex"}, ...]
        colors:     one series only: a color per category (for example by period)
        shade:      optional (first index, last index, label), for example the untested years
        link:       ties the HTML chart to rep.table(..., link=same, keys=[...])
        Returns the PNG path."""
        import numpy as np
        import matplotlib.pyplot as plt
        cats = [str(c) for c in categories]
        with plt.rc_context(_CHART_STYLE):
            fig, ax = plt.subplots(figsize=figsize)
            w = 0.8 / len(series)
            for i, sr in enumerate(series):
                xs = np.arange(len(cats)) + (i - (len(series) - 1) / 2) * w
                fill = colors if (colors and len(series) == 1) else sr["color"]
                ax.bar(xs, list(sr["values"]), w * 0.92, color=fill, label=sr["name"])
            if shade:
                ax.axvspan(shade[0] - 0.5, shade[1] + 0.5, color="#f2a600", alpha=0.08, lw=0)
            ax.axhline(0, color="#333", lw=0.8)
            ax.set_xticks(range(len(cats)))
            ax.set_xticklabels(cats)
            ax.set_ylabel(y_label)
            if title:
                ax.set_title(title, loc="left", fontweight="bold")
            if len(series) > 1:
                ax.legend(frameon=False, loc="best")
            out = self.save_chart(fig, name)
        self.image(out, max_h=max_h, html=False)
        self.html.bar_chart(cats, series, title=title, y_label=y_label, y_prefix=y_prefix, y_suffix=y_suffix,
                            decimals=decimals, colors=colors, shade=shade, link=link, note=note)
        return out

    # ---- sample trades

    def samples(self, picks, candles_for, rule_text, shade=None, heading="Sample trades (rule set before the run)", per_page=2):
        """Draws each picked trade with sample_chart.py, saves images/sample-N.png
        and data/sample-trades.csv, and adds a table page plus the charts
        (per_page charts on each page: 2 = compact, 1 = bigger and easier to read).
        picks:       [(label, trade row), ...], usually from standard_samples()
        candles_for: function day -> candles, usually from day_candles()
        rule_text:   the pick rule in plain words (shown under the heading)
        shade:       optional ("HH:MM", "HH:MM", label) striped window on every chart"""
        from sample_chart import draw_trade_chart
        out = []
        for n, (label, tr) in enumerate(picks, 1):
            day = tr.entry_time[:10]
            img = self.path("images", f"sample-{n}.png")
            draw_trade_chart(candles_for(day), tr, label, str(img), shade=shade)
            out.append(dict(file=img.name, pick=label, day=day, side=tr.side, entryTime=tr.entry_time[11:16], exit=tr.exit_reason,
                            R=round(tr.R, 2), dollars=round(tr.profit, 2), stopPts=tr.stop_points,
                            costPctOfRisk=round((tr.commission + tr.slippage_cost) / tr.initial_risk * 100, 1)))
        df = self.save_csv(pd.DataFrame(out), "sample-trades")
        self.page(heading)
        self.note(rule_text)
        self.table([["Pick", "Date", "Entry", "Side", "How it ended", "R", "$", "Stop (pts)", "Costs % of risk"]] +
                   [[s["pick"], s["day"], s["entryTime"], s["side"], s["exit"], f"{s['R']:+.2f}", ("+" if s["dollars"] >= 0 else "") + money(s["dollars"]),
                     f"{s['stopPts']:g}", f"{s['costPctOfRisk']}%"] for s in out],
                   [72, 22, 14, 14, 46, 16, 24, 18, 25.4])
        # Height for each chart so per_page of them fit between the header and the footer.
        p = self.pdf
        max_h = (p.h - p.t_margin - 16 - 8 - 4 * per_page) / per_page
        for n, s in enumerate(out):
            if n % per_page == 0:
                p.add_page()
            self.image(self.path("images", s["file"]), max_h=max_h)
        return df

    # ---- number checks

    def check(self, label, shown, actual, tol=0.011):
        """Records one check: the number shown in the report vs a fresh count.
        Numbers pass within tol; anything else must be equal."""
        try:
            ok = abs(float(shown) - float(actual)) <= tol
        except (TypeError, ValueError):
            ok = str(shown) == str(actual)
        self.checks.append((label, ok, f"shown {shown}, recount {actual}"))
        return ok

    def recount_summary(self, summary, trade_files, start_balance=10000):
        """Re-counts the main numbers of a summary table straight from the raw
        trade files with plain loops (no pandas), so a mistake in the analysis
        code shows up here. summary: the summary table (indexed by version, as
        made by summary_stats); trade_files: {version: trades csv path}.
        Checks trades, totalR, pfR, maxDDR, dollars1c, profitableYearsR and every R<year>,
        plus returnPct and every pct<year> when the summary has them (start_balance = starting balance)."""
        years = [c[1:] for c in summary.columns if c[:1] == "R" and c[1:].isdigit()]
        for version, path in trade_files.items():
            rows = list(csv.DictReader(open(os.path.expanduser(str(path)))))
            rows.sort(key=lambda r: dt.datetime.fromisoformat(r["exit_time"]).astimezone(dt.timezone.utc))
            R = [float(r["profit"]) / float(r["initial_risk"]) for r in rows]
            cum = peak = worst = 0.0
            for x in R:
                cum += x
                peak = max(peak, cum)
                worst = max(worst, peak - cum)
            by_year = {}
            for r, x in zip(rows, R):
                by_year[r["entry_time"][:4]] = by_year.get(r["entry_time"][:4], 0) + x
            mine = dict(trades=len(rows), totalR=sum(R), maxDDR=worst, dollars1c=sum(float(r["profit"]) for r in rows),
                        pfR=sum(x for x in R if x > 0) / -sum(x for x in R if x < 0),
                        profitableYearsR=sum(by_year.get(y, 0) > 0 for y in years),
                        **{f"R{y}": by_year.get(y, 0) for y in years})
            if "returnPct" in summary.columns:
                usd = {}
                for r in rows:
                    usd[r["entry_time"][:4]] = usd.get(r["entry_time"][:4], 0) + float(r["profit"])
                bal = start_balance
                for y in years:
                    mine[f"pct{y}"] = usd.get(y, 0) / bal * 100
                    bal += usd.get(y, 0)
                mine["returnPct"] = mine["dollars1c"] / start_balance * 100
            row = summary.loc[version]
            for key, val in mine.items():
                self.check(f"{version}: {key}", row[key], val,
                           0.0015 if key == "pfR" else 0.051 if key.startswith(("pct", "returnPct")) else 0.011)

    def check_text(self, snippets):
        """Checks that each number written by hand in the wording (for example
        "-37.6R") really appears somewhere in the PDF text built from the data."""
        everything = "\n".join(self.text_log)
        for s in snippets:
            self.checks.append((f"text shows {s}", s in everything, ""))

    # ---- finish

    def finish(self, headline=None, method_files=None):
        """Runs out the checks, then writes the PDF, copies the method scripts,
        makes the zip and (real packages only) adds the Reports tab headline.
        Stops before writing anything final if any check failed.
        method_files: scripts to copy into method/ (default: the script that is running)."""
        bad = [c for c in self.checks if not c[1]]
        for label, ok, detail in bad:
            print("CHECK FAILED:", label, detail)
        print(f"Checks passed: {len(self.checks) - len(bad)} of {len(self.checks)}")
        if bad:
            raise SystemExit("Not packaged: fix the failed checks first.")
        pdf_path = self.path(f"{self.name}.pdf")
        self.pdf.output(str(pdf_path))
        if self.checks:
            self.html.checks(self.checks)
        html_path = self.html.save(self.path(f"{self.name}.html"))
        html_ok, _ = check_html(html_path, quiet=True)
        print("HTML report:", html_path.name, "ok" if html_ok else "has problems (run: python3 -m html_report --check <file>)")
        for f in method_files or [sys.argv[0]]:
            shutil.copy2(os.path.expanduser(str(f)), self.path("method"))
        zip_path = self.path(f"{self.name}.zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(self.folder.rglob("*")):
                rel = f.relative_to(self.folder)
                if f == zip_path or rel.parts[0].startswith("_"):
                    continue          # skip the zip itself and folders like _to_delete
                z.write(f, Path(self.name) / rel)
        if headline and not self.test:
            add_report_headline(self.name, headline)
        print("Package ready:", self.folder, f"({self.pdf.page_no()} pages)")
        return pdf_path


def add_report_headline(name, headline):
    """Adds or updates the one-line headline for a report in dashboard/reports.json
    (the Reports tab). Keeps the file's existing layout."""
    data = json.loads(REPORTS_JSON.read_text())
    data[name] = headline
    REPORTS_JSON.write_text(json.dumps(data, indent=1, ensure_ascii=False))
