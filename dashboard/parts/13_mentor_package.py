# Part 13 of the dashboard server: Mentor package (PDF + images + data, zipped).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Mentor package (PDF + images + data, zipped) ====================

PACKAGES_DIR = os.path.join(PROJECT_DIR, "mentor-packages")   # gitignored
MAX_PACKAGE_STARS = 20               # starred trade charts per package (each one takes a moment)
PACKAGE_BODY_LIMIT = 40_000_000      # chart images are big, so this one action may send up to 40 MB
PNG_RE = re.compile(r"data:image/png;base64,([A-Za-z0-9+/=]+)")
IMAGE_NAME_RE = re.compile(r"[a-z0-9-]{1,40}")
last_package = {}                    # paths of the newest package, for the Open buttons
PACKAGE_INDEX = os.path.join(DASH_DIR, "packages.json")   # gitignored: every package made, and its run

# Brand colors for the PDF (same as the dashboard), as (red, green, blue).
INK = (17, 17, 17)
GOLD = (201, 162, 39)
MUTED = (107, 107, 107)
SOFT = (250, 248, 245)
WIN_RGB = (30, 123, 69)
LOSS_RGB = (179, 38, 30)


def save_png(data_url, path):
    """Checks that a chart image from the page really is a PNG, then saves it."""
    m = PNG_RE.fullmatch(str(data_url or ""))
    if not m:
        raise ValueError("A chart image was not a PNG picture.")
    with open(path, "wb") as f:
        f.write(base64.b64decode(m.group(1)))


def pdf_text(value):
    """The PDF's built-in font only knows basic Western letters, so any other
    character (curly quotes, emoji) becomes a plain one or a ?."""
    text = str(value).replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return text.replace("\u2013", "-").replace("\u2014", "-").encode("latin-1", "replace").decode("latin-1")


def money_text(n):
    """-1234.5 -> '-$1,234.50'."""
    return ("-" if n < 0 else "") + f"${abs(n):,.2f}"


SAMPLE_COUNT = 10    # sample trades picked for the mentor in every package

# How many of each kind of trade to pick, best mix for checking the rules.
# Each entry: (how many, why it was picked, test on one trade row).
SAMPLE_PLAN = {
    "ema": [
        (3, "a trade that hit the starting stop (a loss)", lambda t: t["reason"] == "initial stop hit"),
        (2, "a trade that hit the trailing stop", lambda t: t["reason"] == "trailing hit"),
        (2, "a winner closed at the profit target", lambda t: t["reason"].startswith("profit target")),
        (1, "a trade stopped at entry after reaching +1R", lambda t: t["reason"] == "breakeven hit"),
        (2, "a trade closed at 2:55 PM", lambda t: t["reason"].startswith("end of day")),
    ],
    "sd": [
        (4, "a trade that hit the stop (a full loss)", lambda t: t["r"] <= -0.9),
        (3, "a trade that hit only the first target", lambda t: t["hitT1"] and 0.05 < t["r"] < 1.2),
        (3, "a winner that hit both targets", lambda t: t["r"] >= 1.2),
    ],
}


def best_move(t):
    """' (best move +1.4R)' from the trade's own record, so each sample says
    how far price really went in our favor. Empty if not recorded."""
    return f" (best move {t['mfeR']:+.1f}R)" if t.get("mfeR") is not None else ""


def sample_trades(st, res):
    """Picks SAMPLE_COUNT trades for the mentor to check against the chart:
    a fixed mix of winners, losers and each way a trade can end, spread
    evenly across the whole test (no randomness, so the same results always
    give the same picks). Returns [{key, why}] in date order."""
    rows = res["trades"]                     # already in date order
    picked, used = [], set()

    def spread(pool, k):
        """k trades evenly spaced through pool: the middle of each equal slice,
        so picks land across the whole test instead of bunching at the ends."""
        if k <= 0 or not pool:
            return []
        if len(pool) <= k:
            return pool
        return [pool[int((j + 0.5) * len(pool) / k)] for j in range(k)]

    for k, why, test in SAMPLE_PLAN.get(st["key"], []):
        pool = [t for t in rows if t["key"] not in used and test(t)]
        for t in spread(pool, k):
            picked.append({"key": t["key"], "why": why + best_move(t)})
            used.add(t["key"])
    # Not enough of some kind: fill up with trades spread across the test.
    rest = [t for t in rows if t["key"] not in used]
    for t in spread(rest, SAMPLE_COUNT - len(picked)):
        picked.append({"key": t["key"], "why": "a trade from another part of the test" + best_move(t)})
    order = {t["key"]: i for i, t in enumerate(rows)}
    return sorted(picked[:SAMPLE_COUNT], key=lambda p: order[p["key"]])


def make_report_class():
    """The PDF layout: a thin header line and page numbers on every page.
    Made inside a function so the dashboard still starts if fpdf2 is missing."""
    from fpdf import FPDF

    class Report(FPDF):
        title_text = ""

        def header(self):
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*MUTED)
            self.cell(0, 6, pdf_text(self.title_text), new_x="LMARGIN", new_y="NEXT")
            self.ln(2)

        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*MUTED)
            self.cell(0, 6, f"Page {self.page_no()}  |  Past results do not guarantee future results.", align="C")

    return Report


def heading(pdf, text, size=16):
    """A section title in the brand ink color with a gold rule under it."""
    pdf.set_font("Helvetica", "B", size)
    pdf.set_text_color(*INK)
    pdf.cell(0, size * 0.55, pdf_text(text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*GOLD)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + 40, pdf.get_y() + 1)
    pdf.ln(4)


def body_text(pdf, text, size=10, color=INK, bold=False):
    """A wrapped paragraph."""
    pdf.set_font("Helvetica", "B" if bold else "", size)
    pdf.set_text_color(*color)
    pdf.multi_cell(0, size * 0.5, pdf_text(text), new_x="LMARGIN", new_y="NEXT")


def fit_image(pdf, path, max_h):
    """Places an image at the current spot, as wide as the page allows but
    no taller than max_h (mm), keeping its shape. Moves below it."""
    from PIL import Image
    with Image.open(path) as im:
        w_px, h_px = im.size
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    w = min(max_w, max_h * w_px / h_px)
    h = w * h_px / w_px
    pdf.image(path, x=pdf.l_margin + (max_w - w) / 2, y=pdf.get_y(), w=w, h=h)
    pdf.set_y(pdf.get_y() + h + 4)


def simple_table(pdf, rows, widths, font_size=9):
    """A table with a dark heading row. rows[0] is the heading."""
    from fpdf.fonts import FontFace
    pdf.set_font("Helvetica", "", font_size)
    pdf.set_text_color(*INK)
    head = FontFace(emphasis="BOLD", color=GOLD, fill_color=INK)
    with pdf.table(col_widths=widths, headings_style=head, line_height=font_size * 0.6,
                   cell_fill_color=SOFT, cell_fill_mode="ROWS", borders_layout="HORIZONTAL_LINES") as table:
        for row in rows:
            r = table.row()
            for cell in row:
                r.cell(pdf_text(cell))
    pdf.ln(4)


def trade_page(pdf, label, t, trade_images, why):
    """One PDF page for one trade: what happened, Sol's note, why it was
    picked (sample trades), and its candle chart."""
    pdf.add_page()
    won = t["profit"] > 0
    heading(pdf, f"{label}: {t['symbol']} {'buy (long)' if t['side'] == 'long' else 'sell (short)'}, {t['entry']} CT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*(WIN_RGB if won else LOSS_RGB))
    pdf.cell(0, 7, pdf_text(f"{'Made' if won else 'Lost'} {money_text(abs(t['profit']))} ({t['r']:+.2f} R)"),
             new_x="LMARGIN", new_y="NEXT")
    facts = f"Entry {t['entryPrice']:.2f}  |  Stop {t['stopPrice']:.2f}  |  Exit {t['exitPrice']:.2f} at {t['exit']}"
    if t.get("reason"):
        facts += f"  |  Ended: {t['reason']}"
    if t.get("mfeR") is not None:
        facts += f"  |  Best move: {t['mfeR']:+.2f} R"
    body_text(pdf, facts, 10)
    if why:
        body_text(pdf, "Picked as an example of " + why + ".", 10, MUTED)
    if t.get("note"):
        pdf.set_fill_color(248, 232, 238)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*INK)
        pdf.multi_cell(0, 6, pdf_text("Sol's note: " + t["note"]), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    if t["key"] in trade_images:
        fit_image(pdf, trade_images[t["key"]], 145)


def build_pdf(path, st, res, last_run, starred, trade_images, chart_images, settings_list, analysis=None, samples=None,
              package_title=""):
    """Writes the mentor report PDF."""
    Report = make_report_class()
    pdf = Report(orientation="L", format="Letter")
    pdf.title_text = (f"ZayaImari backtest report  |  {package_title or st['name']}  |  {st['name']} ({st['detail']})"
                      f"  |  made {datetime.now():%b %d, %Y}")
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(14, 10, 14)

    # ---- Page 1: summary ----
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 26)
    pdf.set_text_color(*INK)
    pdf.cell(0, 13, pdf_text(f"Backtest report: {st['name']}"), new_x="LMARGIN", new_y="NEXT")
    if package_title:
        body_text(pdf, package_title, 15, INK, bold=True)
    body_text(pdf, f"{st['detail']}. Results last updated {res['lastRun']}.", 11, MUTED)
    pdf.ln(4)

    heading(pdf, "Headline numbers")
    is_ema = st["key"] == "ema"
    names = ["Symbol", "Dates", "Trades", "Win rate", "Avg per trade", "Profit factor", "Net profit", "Return", "Worst drop"]
    if is_ema:
        names += ["Avg win", "Avg loss", "Costs"]
    rows = [names]
    # Relative column widths, so dates and trade counts fit on one line.
    widths = (12, 34, 22, 13, 15, 14, 19, 13, 15) + ((16, 16, 16) if is_ema else ())
    for sym, s in res["symbols"].items():
        row = [sym, f"{s['first']} to {s['last']}", f"{s['trades']} ({s['wins']} won)", f"{s['winRate']}%",
               f"{s['avgR']:+.2f} R", "n/a" if s["profitFactor"] is None else f"{s['profitFactor']:.2f}",
               money_text(s["profit"]), f"{s['returnPct']:+.1f}%", f"{s['drawdown']}%"]
        if is_ema:
            row += [money_text(s["avgWin"]), money_text(-s["avgLoss"]), money_text(s["costs"] or 0)]
        rows.append(row)
    simple_table(pdf, rows, widths, 8)
    body_text(pdf, "Profit factor above 1.00 means it made money. R = the amount risked on a trade "
                   "(for example +2.00 R = made twice what was risked).", 9, MUTED)
    pdf.ln(4)

    if analysis and analysis.get("verdict"):
        heading(pdf, "What the results say")
        v = analysis["verdict"]
        body_text(pdf, v["headline"], 13, LOSS_RGB if v["tone"] == "bad" else WIN_RGB if v["tone"] == "good" else INK, bold=True)
        body_text(pdf, v["sub"] + (".  " + v["change"] if v["change"] else ""), 9.5, MUTED)
        pdf.ln(2)
        for a in analysis["findings"]:
            body_text(pdf, a["headline"], 10, INK, bold=True)
            body_text(pdf, a["text"], 9.5)
            pdf.ln(1.5)
        pdf.ln(2)

    heading(pdf, "This run")
    if last_run:
        body_text(pdf, f"Run on {last_run['when']}. Variation: {last_run.get('variation') or '(none)'}. "
                       f"Why: {last_run.get('note') or '(no note)'}", 10)
        changed = last_run.get("changed") or {}
        if changed:
            body_text(pdf, "Settings changed since the run before: " +
                      "; ".join(f"{k}: {v[0]} -> {v[1]}" for k, v in changed.items()), 10)
        elif not last_run.get("first"):
            body_text(pdf, "No settings changed since the run before.", 10)
    else:
        body_text(pdf, "This run was started outside the dashboard, so there is no run note.", 10)
    pdf.ln(2)
    body_text(pdf, f"Starred for your review: {len(starred)} trade(s), plus {len(samples or [])} sample trades picked "
                   "by the dashboard, each with its own chart page below. "
                   "The full settings list is on the last page. The data/ folder in the package has every trade "
                   "as a spreadsheet (CSV).", 10)

    # ---- Results charts ----
    money = [p for n, p in chart_images if n.startswith("money")]
    others = [p for n, p in chart_images if not n.startswith("money")]
    if money:
        pdf.add_page()
        heading(pdf, "Did the money grow?")
        body_text(pdf, "Money made or lost since the start. Above the dashed line = making money, below = losing.", 9, MUTED)
        pdf.ln(2)
        for p in money:
            fit_image(pdf, p, 150 / max(len(money), 1))
    if others:
        pdf.add_page()
        heading(pdf, "When trades won and how they ended")
        for p in others:
            fit_image(pdf, p, 78)

    # ---- One page per starred trade, then one per sample trade ----
    for i, t in enumerate(starred, 1):
        trade_page(pdf, f"Starred trade {i} of {len(starred)}", t, trade_images, None)
    if samples:
        pdf.add_page()
        heading(pdf, f"{len(samples)} sample trades, picked by the dashboard")
        body_text(pdf, "A fixed mix of winners, losers and each way a trade can end, spread across the whole test. "
                       "For each one: would you have taken this trade? Did the bot read the chart the way you would?", 10)
        pdf.ln(2)
        by_key = {t["key"]: t for t in res["trades"]}
        rows = [["#", "Trade (CT)", "Side", "Result", "Why it was picked"]]
        for i, smp in enumerate(samples, 1):
            t = by_key[smp["key"]]
            rows.append([str(i), t["entry"], t["side"], f"{money_text(t['profit'])} ({t['r']:+.2f} R)", smp["why"]])
        simple_table(pdf, rows, (6, 30, 12, 26, 90), 9)
        for i, smp in enumerate(samples, 1):
            trade_page(pdf, f"Sample trade {i} of {len(samples)}", by_key[smp["key"]], trade_images, smp["why"])

    # ---- Settings appendix ----
    pdf.add_page()
    heading(pdf, f"Settings used ({os.path.basename(st['settings'])})")
    rows = [["Setting", "Value", "What it does"]]
    for s in settings_list:
        value = "empty" if s["value"] is None else (", ".join(s["value"]) if isinstance(s["value"], list) else s["value"])
        rows.append([s["name"], str(value), s["help"]])
    simple_table(pdf, rows, (55, 30, 165), 8)

    pdf.output(path)


def new_html_report(title, subtitle):
    """An empty one-file HTML report (backtest/html_report.py), in the dashboard's colors."""
    if BACKTEST_DIR not in sys.path:
        sys.path.insert(0, BACKTEST_DIR)
    from html_report import HTMLReport
    return HTMLReport(title, subtitle=subtitle, brand="ZayaImari",
                      footer="Past results do not guarantee future results.")


def html_trade(doc, label, t, trade_images, why):
    """The HTML version of trade_page(): what happened, Sol's note, why it was picked, the chart."""
    won = t["profit"] > 0
    doc.heading(f"{label}: {t['symbol']} {'buy (long)' if t['side'] == 'long' else 'sell (short)'}, {t['entry']} CT")
    doc.text(f"{'Made' if won else 'Lost'} {money_text(abs(t['profit']))} ({t['r']:+.2f} R)", bold=True)
    facts = f"Entry {t['entryPrice']:.2f}  |  Stop {t['stopPrice']:.2f}  |  Exit {t['exitPrice']:.2f} at {t['exit']}"
    if t.get("reason"):
        facts += f"  |  Ended: {t['reason']}"
    if t.get("mfeR") is not None:
        facts += f"  |  Best move: {t['mfeR']:+.2f} R"
    doc.text(facts)
    if why:
        doc.note("Picked as an example of " + why + ".")
    if t.get("note"):
        doc.verdict("Sol's note: " + t["note"], passed=True)
    if t["key"] in trade_images:
        doc.image(trade_images[t["key"]])


def build_html(path, st, res, last_run, starred, trade_images, chart_images, settings_list, analysis=None,
               samples=None, package_title=""):
    """Writes the one-file HTML version of the mentor package (same content as
    build_pdf, one tab per part). Works on an iPad with no internet."""
    doc = new_html_report(f"Backtest report: {st['name']}",
                          f"{package_title or st['name']}  |  {st['detail']}  |  made {datetime.now():%b %d, %Y}")
    # ---- Summary tab ----
    doc.section("Summary")
    doc.text(f"{st['detail']}. Results last updated {res['lastRun']}.")
    if analysis and analysis.get("verdict"):
        v = analysis["verdict"]
        doc.verdict(v["headline"], passed=v["tone"] == "good", detail=v["sub"] + (".  " + v["change"] if v["change"] else ""))
    doc.heading("Headline numbers")
    is_ema = st["key"] == "ema"
    names = ["Symbol", "Dates", "Trades", "Win rate", "Avg per trade", "Profit factor", "Net profit", "Return", "Worst drop"]
    if is_ema:
        names += ["Avg win", "Avg loss", "Costs"]
    rows = [names]
    for sym, s_ in res["symbols"].items():
        row = [sym, f"{s_['first']} to {s_['last']}", f"{s_['trades']} ({s_['wins']} won)", f"{s_['winRate']}%",
               f"{s_['avgR']:+.2f} R", "n/a" if s_["profitFactor"] is None else f"{s_['profitFactor']:.2f}",
               money_text(s_["profit"]), f"{s_['returnPct']:+.1f}%", f"{s_['drawdown']}%"]
        if is_ema:
            row += [money_text(s_["avgWin"]), money_text(-s_["avgLoss"]), money_text(s_["costs"] or 0)]
        rows.append(row)
    # Flipped (one row per number, one column per symbol) so it fits an iPad screen.
    doc.table([list(col) for col in zip(*rows)], name="headline-numbers")
    doc.note("Profit factor above 1.00 means it made money. R = the amount risked on a trade "
             "(for example +2.00 R = made twice what was risked).")
    if analysis and analysis.get("findings"):
        doc.heading("What the results say")
        for a in analysis["findings"]:
            doc.text(a["headline"], bold=True)
            doc.text(a["text"])
    doc.heading("This run")
    if last_run:
        doc.text(f"Run on {last_run['when']}. Variation: {last_run.get('variation') or '(none)'}. "
                 f"Why: {last_run.get('note') or '(no note)'}")
        changed = last_run.get("changed") or {}
        if changed:
            doc.text("Settings changed since the run before: " +
                     "; ".join(f"{k}: {v[0]} -> {v[1]}" for k, v in changed.items()))
        elif not last_run.get("first"):
            doc.text("No settings changed since the run before.")
    else:
        doc.text("This run was started outside the dashboard, so there is no run note.")
    doc.note(f"Starred for your review: {len(starred)} trade(s), plus {len(samples or [])} sample trades picked by the "
             "dashboard. The data/ folder in the package has every trade as a spreadsheet (CSV).")
    # ---- Chart tabs (the pictures drawn on the dashboard page) ----
    money = [p_ for n_, p_ in chart_images if n_.startswith("money")]
    others = [p_ for n_, p_ in chart_images if not n_.startswith("money")]
    if money:
        doc.section("Did the money grow?")
        doc.note("Money made or lost since the start. Above the dashed line = making money, below = losing.")
        for p_ in money:
            doc.image(p_)
    if others:
        doc.section("When trades won")
        for p_ in others:
            doc.image(p_)
    # ---- Trade tabs ----
    if starred:
        doc.section("Starred trades")
        for i, t in enumerate(starred, 1):
            html_trade(doc, f"Starred trade {i} of {len(starred)}", t, trade_images, None)
    if samples:
        doc.section("Sample trades")
        doc.text("A fixed mix of winners, losers and each way a trade can end, spread across the whole test. "
                 "For each one: would you have taken this trade? Did the bot read the chart the way you would?")
        by_key = {t["key"]: t for t in res["trades"]}
        rows = [["#", "Trade (CT)", "Side", "Result", "Why it was picked"]]
        for i, smp in enumerate(samples, 1):
            t = by_key[smp["key"]]
            rows.append([str(i), t["entry"], t["side"], f"{money_text(t['profit'])} ({t['r']:+.2f} R)", smp["why"]])
        doc.table(rows, name="sample-trades")
        for i, smp in enumerate(samples, 1):
            html_trade(doc, f"Sample trade {i} of {len(samples)}", by_key[smp["key"]], trade_images, smp["why"])
    # ---- Settings tab ----
    doc.section("Settings used")
    rows = [["Setting", "Value", "What it does"]]
    for s_ in settings_list:
        value = "empty" if s_["value"] is None else (", ".join(s_["value"]) if isinstance(s_["value"], list) else s_["value"])
        rows.append([s_["name"], str(value), s_["help"]])
    doc.table(rows, name="settings")
    doc.save(path)


def package_name(raw):
    """Cleans the name typed for a package so it is a safe file name:
    letters, numbers, spaces, - _ and . only, at most 60 characters."""
    name = str(raw or "").replace("&", " and ")          # "S&D" reads "S and D", not "S D"
    name = re.sub(r"[^A-Za-z0-9 ._-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .-_")[:60].strip()
    return name or "Mentor package"


def run_settings(st, entry):
    """A past run's settings in the same shape as read_settings(), using
    the help text from today's settings file."""
    now = {item["name"]: item for item in read_settings(st)}
    out = []
    for name, value in (entry.get("settings") or {}).items():
        base = now.get(name, {"name": name, "section": "", "help": ""})
        out.append(dict(base, value=value))
    return out


def act_make_package(body):
    """Builds a mentor package for the strategy on screen:
    mentor-packages/<strategy>/<date> <name>/ with <date> <name>.pdf,
    images/ and data/, plus <date> <name>.zip (to send) in the same folder."""
    global last_package
    st, run_dir, run_entry = run_context(body)
    try:
        import fpdf  # noqa: F401  (only checking it is installed)
    except ImportError:
        raise ValueError("The PDF add-on is not installed on this Mac yet. In Terminal type: zaya  then  uv sync  "
                         "then quit and reopen Zaya.")
    res = results(st, run_dir)
    if not res["trades"]:
        raise ValueError("No results yet. Run the backtest first.")
    # Which logged run this package is from (the latest results count as the
    # newest run when its numbers match).
    if run_entry is None:
        runs = strategy_runs(st)
        if runs and runs[-1].get("results") == headline_numbers(res):
            run_entry = runs[-1]

    # A fresh folder in the strategy's own folder, named "<date> <your name>".
    # The date comes first so packages sort in date order. If that name is
    # already used today, " 2", " 3"... is added so nothing is overwritten.
    title = package_name(body.get("name"))
    strat_dir = os.path.join(PACKAGES_DIR, st["folder"])
    os.makedirs(strat_dir, exist_ok=True)
    base = f"{datetime.now():%Y-%m-%d} {title}"
    name, n = base, 2
    while os.path.exists(os.path.join(strat_dir, name)) or os.path.exists(os.path.join(strat_dir, name + ".zip")):
        name, n = f"{base} {n}", n + 1
    folder = os.path.join(strat_dir, name)
    img_dir, data_dir = os.path.join(folder, "images"), os.path.join(folder, "data")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(data_dir, exist_ok=True)

    # 1. Results chart images from the page.
    chart_images = []
    for img_name, data_url in (body.get("charts") or {}).items():
        if not IMAGE_NAME_RE.fullmatch(img_name):
            raise ValueError("Unexpected chart name.")
        path = os.path.join(img_dir, img_name + ".png")
        save_png(data_url, path)
        chart_images.append((img_name, path))

    # 2. Starred trades (capped) and their chart images.
    stars = read_json(st["stars"], {})
    starred = [t for t in res["trades"] if t["key"] in stars][:MAX_PACKAGE_STARS]
    samples = sample_trades(st, res)
    sample_keys = {smp["key"] for smp in samples}
    wanted = {t["key"] for t in starred} | sample_keys
    trade_images = {}
    for n, item in enumerate((body.get("trades") or [])[:MAX_PACKAGE_STARS + SAMPLE_COUNT], 1):
        key = str(item.get("key", ""))
        if key not in wanted or key in trade_images:
            continue
        kind = "starred" if key in stars else "sample"
        path = os.path.join(img_dir, f"{kind}-{n:02d}-" + re.sub(r"[^A-Za-z0-9]+", "-", key).strip("-").lower() + ".png")
        save_png(item.get("image"), path)
        trade_images[key] = path

    # 3. Data: every trade, the starred ones with notes, daily results, settings.
    trades = load_trades(st, run_dir)
    trades.to_csv(os.path.join(data_dir, "all-trades.csv"), index=False)
    keys = trades.apply(lambda r: trade_key(r["symbol"], r["entry_time"]), axis=1)
    star_keys = {t["key"] for t in starred}
    picked = trades[keys.isin(star_keys)].copy()
    picked.insert(0, "sol_note", keys[keys.isin(star_keys)].map(lambda k: stars.get(k, {}).get("note", "")))
    picked.to_csv(os.path.join(data_dir, "starred-trades.csv"), index=False)
    why = {smp["key"]: smp["why"] for smp in samples}
    sampled = trades[keys.isin(sample_keys)].copy()
    sampled.insert(0, "why_picked", keys[keys.isin(sample_keys)].map(why))
    sampled.to_csv(os.path.join(data_dir, "sample-trades.csv"), index=False)
    src = run_dir or RESULTS_DIR
    for f in os.listdir(src):
        if st["key"] == "ema" and f.startswith("ema_daily_") and f.endswith(".csv"):
            shutil.copy(os.path.join(src, f), os.path.join(data_dir, "daily-results.csv"))
    # The settings that run used. Saved as .txt so it opens on any phone or iPad.
    settings_list = run_settings(st, run_entry) if body.get("run") else read_settings(st)
    if body.get("run"):
        with open(os.path.join(data_dir, "settings-used.txt"), "w", encoding="utf-8") as f:
            f.write(f"# Settings used by the run on {run_entry['when']}\n")
            f.write(f"# Variation: {run_entry.get('variation') or '(none)'}\n")
            for item in settings_list:
                f.write(f"{item['name']} = {item['value']!r}\n")
    else:
        shutil.copy(st["settings"], os.path.join(data_dir, "settings-used.txt"))

    # 4. The PDF report: a past run uses the analysis saved with it.
    analysis = run_entry.get("analysis") if body.get("run") else current_analysis(st, res)
    if isinstance(analysis, list):                     # runs saved before verdicts existed
        analysis = {"verdict": None, "findings": analysis}
    # The PDF has the package's name, so it is easy to tell apart on an iPad or in Mail.
    pdf_path = os.path.join(folder, name + ".pdf")
    build_pdf(pdf_path, st, res, run_entry, starred, trade_images, chart_images, settings_list,
              analysis, samples, name)
    # The same report as one HTML file (tabs, works on an iPad), before the zip so the zip has it.
    html_path = os.path.join(folder, name + ".html")
    build_html(html_path, st, res, run_entry, starred, trade_images, chart_images, settings_list,
               analysis, samples, name)

    # 5. Zip the folder so it is one file to send.
    # The zip is built next to the folder first (so it cannot end up inside
    # itself), then moved INTO the folder: everything for one package in one place.
    built = shutil.make_archive(folder, "zip", strat_dir, name)
    zip_path = os.path.join(folder, name + ".zip")
    shutil.move(built, zip_path)
    last_package = {"zip": zip_path, "pdf": pdf_path, "html": html_path}
    # Remember it, so History can list it under its run.
    index = read_json(PACKAGE_INDEX, [])
    index.append({"strategy": st["key"], "run": run_id(run_entry) if run_entry else None, "name": name,
                  "zip": os.path.relpath(zip_path, PACKAGES_DIR), "pdf": os.path.relpath(pdf_path, PACKAGES_DIR),
                  "made": datetime.now().strftime("%Y-%m-%d %H:%M")})
    write_json(PACKAGE_INDEX, index)
    size_mb = os.path.getsize(zip_path) / 1_000_000
    note = f" Only the first {MAX_PACKAGE_STARS} starred trades fit in one package." if len(stars) > MAX_PACKAGE_STARS else ""
    where = f"mentor-packages/{st['folder']}/{name}/{name}.zip"
    return {"message": f"Package ready: {where} ({size_mb:.1f} MB).{note}",
            "name": name, "where": where, "sizeMb": round(size_mb, 1)}


def act_sample_trades(body):
    """The sample trades the next package will include, so the page can
    draw their charts. With "run" given, from that past run."""
    st, run_dir, _ = run_context(body)
    return {"samples": sample_trades(st, results(st, run_dir))}


def act_run_results(body):
    """A past run's results and saved analysis, so the page can draw that
    run's charts for its package."""
    st, run_dir, entry = run_context(body)
    analysis = entry.get("analysis")
    if isinstance(analysis, list):
        analysis = {"verdict": None, "findings": analysis}
    return {"results": results(st, run_dir), "analysis": analysis}


def act_open_package(body):
    """Shows a package's zip in Finder, or opens its PDF. With "zip" given
    (a package listed in History) it opens that one, otherwise the newest."""
    which = body.get("which")
    if which not in ("zip", "pdf"):
        raise ValueError("Unknown button.")
    if body.get("zip"):
        # Only packages the dashboard made (listed in packages.json) can be opened.
        pkg = next((p for p in read_json(PACKAGE_INDEX, []) if p["zip"] == body["zip"]), None)
        if pkg is None:
            raise ValueError("That package is not on this Mac anymore.")
        path = os.path.join(PACKAGES_DIR, pkg[which])
    elif last_package:
        path = last_package[which]
    else:
        raise ValueError("Make a package first.")
    if not os.path.exists(path):
        raise ValueError("That package is not on this Mac anymore.")
    run(["open", "-R", path] if which == "zip" else ["open", path])
    return {"message": "Opened."}


