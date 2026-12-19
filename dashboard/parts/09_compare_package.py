# Part 9 of the dashboard server: Comparison package (for the mentor).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Comparison package (for the mentor) ====================

# The numbers in a comparison: label, stats name, how to show it, and
# whether higher ("high") or lower ("low") is better. Matches the Compare tab.
COMPARE_ROWS = [
    ("Net profit after costs", "net", "money", "high"),
    ("Total return (% of start)", "returnPct", "pct", "high"),
    ("Profit before costs", "gross", "money", "high"),
    ("Commissions + slippage", "costs", "money", "low"),
    ("Win rate", "winRate", "pct", "high"),
    ("Profit factor", "profitFactor", "num", "high"),
    ("Max drawdown", "drawdown", "money", "low"),
    ("Max drawdown (% of start)", "drawdownPct", "pct", "low"),
    ("Average win", "avgWin", "money", "high"),
    ("Average loss", "avgLoss", "money", "low"),
    ("Avg win / avg loss", "winLossRatio", "num", "high"),
    ("Average R per trade", "avgR", "num", "high"),
    ("Trades", "trades", "int", None),
    # One-item rows are section headings.
    ("Longs vs shorts",),
    ("Longs: net profit", "longNet", "money", "high"),
    ("Longs: trades", "longTrades", "int", None),
    ("Longs: profit factor", "longPF", "num", "high"),
    ("Shorts: net profit", "shortNet", "money", "high"),
    ("Shorts: trades", "shortTrades", "int", None),
    ("Shorts: profit factor", "shortPF", "num", "high"),
    ("Risk",),
    ("Largest single loss", "largestLoss", "money", "high"),
    ("Longest losing streak (trades)", "losingStreak", "int", "low"),
    ("Typical stop distance (points)", "typicalStop", "num", None),
    ("Typical risk per trade", "typicalRisk", "money", None),
    ("Largest risk on one trade", "maxRisk", "money", "low"),
    ("Accounts and costs (same trades, same size, wiped out = under $100)",),
    ("Starting with $1,000", "acct1000", "text", None),
    ("Starting with $2,500", "acct2500", "text", None),
    ("Starting with $5,000", "acct5000", "text", None),
    ("Net at $0.95 commission per side", "costCheckNet", "money", "high"),
]

# Dollar rows: not marked "best" when the runs are from different strategies.
DOLLAR_KEYS = {"net", "gross", "costs", "drawdown", "drawdownPct", "avgWin", "avgLoss", "longNet", "shortNet",
               "largestLoss", "typicalRisk", "maxRisk", "costCheckNet"}


def compare_rows_for(cols):
    """COMPARE_ROWS for these columns, plus signals skipped (when recorded)
    and one net-profit row per year. Year values are added to each stats."""
    rows = list(COMPARE_ROWS)
    if any(c["stats"].get("skipped") for c in cols):
        at = [r[1] if len(r) > 1 else None for r in rows].index("trades") + 1
        rows.insert(at, ("Signals skipped", "skippedTotal", "int", None))
        for c in cols:
            c["stats"]["skippedTotal"] = c["stats"]["skipped"]["total"] if c["stats"].get("skipped") else None
    years = sorted({y for c in cols for y in (c["stats"].get("byYear") or {})})
    if years:
        rows.append(("Year by year (net profit after costs)",))
        for y in years:
            for c in cols:
                c["stats"]["year" + y] = (c["stats"].get("byYear") or {}).get(y)
            rows.append((y, "year" + y, "money", "high"))
    # Same years as return %: profit / balance at the start of that year.
    pyears = sorted({y for c in cols for y in (c["stats"].get("byYearPct") or {})})
    if pyears:
        rows.append(("Year by year (return % of balance at start of year)",))
        for y in pyears:
            for c in cols:
                c["stats"]["yearPct" + y] = (c["stats"].get("byYearPct") or {}).get(y)
            rows.append((y + " %", "yearPct" + y, "pct", "high"))
    return rows


COMPARE_CHART_TRADES = 6     # same-date trades charted in a comparison package


def spread_pick(pool, k):
    """k items evenly spaced through pool (already in date order), so the
    picks land across the whole test instead of bunching together."""
    if k <= 0 or not pool:
        return []
    if len(pool) <= k:
        return list(pool)
    return [pool[int((j + 0.5) * len(pool) / k)] for j in range(k)]


def outcome_text(row):
    """How one trade ended, in a few words: 'trailing hit, +0.80R, $45.10'."""
    how = row.get("exit_reason") if isinstance(row.get("exit_reason"), str) else ("won" if row["profit"] > 0 else "lost")
    return f"{how}, {row['r_multiple']:+.2f}R, {money_text(row['profit'])}"


def act_compare_trades(body):
    """Picks the trades to chart in a comparison package, ON THE SAME DATES
    in every run so the charts can be compared:
      - Same strategy: trades that EVERY run entered at the same time
        (same entry), preferring ones where the runs ended differently,
        spread across the test.
      - Different strategies (entries differ): the same DAYS, using each
        run's first trade that day.
    Returns {"kind", "groups": [{"title", "why", "trades": [...one per run]}]}."""
    d = act_compare(body)                 # also checks the picks
    picks = body["runs"]
    tables = []
    for p in picks:
        st = get_strategy({"strategy": p["strategy"]})
        tr = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], str(p["id"])))
        tr["key"] = [trade_key(s, e) for s, e in zip(tr["symbol"], tr["entry_time"])]
        tr["day"] = tr["entry_time"].dt.strftime("%Y-%m-%d")
        tables.append((p, tr))

    def item(i, row):
        """One run's trade in a group."""
        p = tables[i][0]
        return {"strategy": p["strategy"], "run": str(p["id"]), "key": row["key"],
                "label": f"{i + 1}. {d['runLabels'][i]}", "outcome": outcome_text(row),
                # Entry and exit clock times, so the page can give every chart the same time span.
                "entry": row["entry_time"].strftime("%H:%M"), "exit": row["exit_time"].strftime("%H:%M")}

    groups = []
    common = set.intersection(*[set(tr["key"]) for _, tr in tables]) if not d["mixedStrategies"] else set()
    if common:
        kind = "same entry"
        by_key = [tr.set_index("key") for _, tr in tables]
        differ, same = [], []
        for k in sorted(common, key=lambda k: k[-16:]):          # date order (key ends in date and time)
            rows = [bk.loc[k] for bk in by_key]
            ends = {r.get("exit_reason", "") for r in rows}
            rs = [float(r["r_multiple"]) for r in rows]
            (differ if len(ends) > 1 or max(rs) - min(rs) > 0.25 else same).append(k)
        chosen = spread_pick(differ, COMPARE_CHART_TRADES)
        chosen += spread_pick(same, COMPARE_CHART_TRADES - len(chosen))
        for k in sorted(chosen, key=lambda k: k[-16:]):
            rows = [bk.loc[k].to_dict() | {"key": k} for bk in by_key]
            ended_differently = k in differ
            groups.append({"title": f"Same entry: {k}",
                           "why": ("Every run took this exact trade, and they ended differently." if ended_differently
                                   else "Every run took this exact trade, and they ended the same way."),
                           "trades": [item(i, r) for i, r in enumerate(rows)]})
    else:
        kind = "same day"
        days = sorted(set.intersection(*[set(tr["day"]) for _, tr in tables]))
        for day in spread_pick(days, COMPARE_CHART_TRADES):
            rows = [tr[tr["day"] == day].iloc[0].to_dict() for _, tr in tables]
            groups.append({"title": f"Same day: {day}",
                           "why": "These runs do not take the same entries, so this shows each run's first trade on the same day.",
                           "trades": [item(i, r) for i, r in enumerate(rows)]})
    return {"kind": kind, "groups": groups}


def compare_value_text(v, how):
    """One number as text for the PDF and CSV."""
    if v is None:
        return "-"
    if how == "text":
        return str(v)
    if how == "money":
        return money_text(v)
    if how == "pct":
        return f"{v:.1f}%"
    if how == "int":
        return f"{int(v):,}"
    return f"{v:.2f}"


def compare_summary(d):
    """A few plain-English lines on who won what."""
    cols = d["columns"]
    lines = []
    if d["mixedStrategies"]:
        lines.append("These runs are from different strategies that trade different sizes (QQQ/SPY shares vs "
                     "MNQ contracts), so compare win rate, profit factor, avg win / avg loss and average R, not dollars.")
    picks = [("profitFactor", "high", "Best profit factor"), ("winRate", "high", "Highest win rate"),
             ("winLossRatio", "high", "Best avg win / avg loss")]
    if not d["mixedStrategies"]:
        picks = [("net", "high", "Best net result after costs"), ("drawdown", "low", "Smallest max drawdown")] + picks
    how = {r[1]: r[2] for r in COMPARE_ROWS if len(r) > 1}
    for key, better, words in picks:
        vals = [(c["stats"].get(key), c["label"]) for c in cols if c["stats"].get(key) is not None]
        if len(vals) < 2:
            continue
        best = max(vals) if better == "high" else min(vals)
        others = "; ".join(f"{label} {compare_value_text(v, how[key])}" for v, label in vals if label != best[1])
        lines.append(f"{words}: {best[1]} ({compare_value_text(best[0], how[key])}). Others: {others}.")
    if all(c["stats"]["net"] < 0 for c in cols):
        lines.append("None of these runs made money after costs.")
    return lines


def report_findings(d, picks, split):
    """The mentor-report summary for a comparison: one row of checks per
    column, plain-English findings, and a verdict.
    picks: the runs picked (to re-read their trades for pick-then-check).
    split: the pick-then-check date ("" = skip that check)."""
    cols = d["columns"]
    # Pick-then-check needs each run's trades, split at the date.
    for c in cols:
        c["split"] = None
    if split:
        by_run = {}
        for p in picks:
            st = get_strategy({"strategy": p["strategy"]})
            by_run[(p["strategy"], p["id"])] = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], str(p["id"])))
        for c in cols:
            t = by_run.get((c["strategy"], c["id"]))
            if t is not None and not t.empty:
                t = t[t["symbol"] == c["symbol"]]
                days = t["entry_time"].dt.strftime("%Y-%m-%d")
                if len(t) and days.min() <= split < days.max():       # the run covers both periods
                    c["split"] = split_stats(t.reset_index(drop=True), split)

    rows, notes = [], []
    for i, c in enumerate(cols, 1):
        st_ = c["stats"]
        years = st_.get("byYear") or {}
        up_years = sum(v > 0 for v in years.values())
        best_year = max(years, key=years.get) if years else None
        # "Relies on one year": take away its best year and it loses money.
        one_year = bool(best_year) and st_["net"] > 0 and st_["net"] - years[best_year] <= 0
        sp = c["split"]
        checks = {
            "Made money": st_["net"] > 0,
            "Held up": sp["heldUp"] if sp else None,
            "$5k start OK": st_.get("acct5000Ok"),
            "OK at $0.95": (st_["costCheckNet"] > 0) if st_.get("costCheckNet") is not None else None,
            "Not 1 year": (not one_year) if st_["net"] > 0 else None,
        }
        c["checks"] = checks
        word = lambda v: "-" if v is None else ("Yes" if v else "NO")
        rows.append([f"{i}. {c['label']}", money_text(st_["net"]),
                     (f"{money_text(sp['pick']['net'])} / {money_text(sp['check']['net'])}" if sp else "-"),
                     f"{up_years} of {len(years)}", *[word(v) for v in checks.values()]])
        # Findings worth saying out loud.
        # Only worth saying when the losing side lost a real amount ($500+).
        if st_.get("longNet") is not None and st_.get("shortNet") is not None and (st_["longNet"] > 0) != (st_["shortNet"] > 0) \
                and min(st_["longNet"], st_["shortNet"]) <= -500:
            good, bad = ("longs", "shorts") if st_["longNet"] > 0 else ("shorts", "longs")
            notes.append(f"{c['label']}: the {good} made {money_text(st_[good[:-1] + 'Net'])} but the {bad} lost "
                         f"{money_text(abs(st_[bad[:-1] + 'Net']))}.")
        if one_year:
            notes.append(f"{c['label']}: most of the profit came from {best_year} ({money_text(years[best_year])}); "
                         f"without that year it would be {money_text(st_['net'] - years[best_year])}.")
        if st_.get("acct1000Ok") is False and st_.get("acct5000Ok"):
            notes.append(f"{c['label']}: survives from $5,000 but a $1,000 account is wiped out ({st_['acct1000'][10:]}).")

    # Pick-then-check: was the pick-period winner still good afterwards?
    with_split = [c for c in cols if c["split"]]
    if len(with_split) >= 2:
        best = max(with_split, key=lambda c: c["split"]["pick"]["net"])
        notes.insert(0, f"Best before {split} was {best['label']} ({money_text(best['split']['pick']['net'])}). After "
                        f"{split} it made {money_text(best['split']['check']['net'])}, so it "
                        f"{'held up' if best['split']['heldUp'] else 'did NOT hold up'}.")

    # Verdict: a run passes when every check that applies is a yes.
    passed = [c for c in cols if all(v is not False for v in c["checks"].values()) and c["checks"]["Made money"]]
    if passed:
        verdict = ("Worth a closer look: " + ", ".join(c["label"] for c in passed) +
                   ". It passed every check below. Still a backtest on QQQ data standing in for MNQ, so confirm on more data before risking money.")
    else:
        verdict = "None of these passed every check below, so none is ready to trade. The table shows which checks each one failed."
    head = ["Run", "Net", f"Before / after {split}" if split else "Pick / check", "Years up",
            *list(cols[0]["checks"].keys())]
    return {"verdict": verdict, "passed": bool(passed), "head": head, "rows": rows, "notes": notes}


def report_page(pdf, f):
    """The mentor-report summary page: a verdict box, the checks table and findings."""
    pdf.add_page()
    heading(pdf, "Summary for review")
    # Verdict box: green when something passed every check, amber when not.
    fill = (234, 245, 236) if f["passed"] else (255, 244, 224)
    pdf.set_fill_color(*fill)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 6.5, pdf_text("Verdict: " + f["verdict"]), fill=True, padding=3, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    heading(pdf, "Checks", 13)
    body_text(pdf, "Made money = net after costs above $0. Held up = made money both before and after the split date "
                   "(pick-then-check). $5k start OK = the same trades replayed from $5,000 never fell under $100. "
                   "OK at $0.95 = net still above $0 at $0.95 commission per side. Not 1 year = the profit does not "
                   "vanish without the best year. \"-\" = does not apply.", 8.5, MUTED)
    pdf.ln(2)
    n = len(f["head"]) - 4
    simple_table(pdf, [f["head"], *f["rows"]], (70, 24, 44, 18, *[(251 - 156) / n] * n), 8.5)
    if f["notes"]:
        heading(pdf, "Worth knowing", 13)
        for line in f["notes"]:
            body_text(pdf, "- " + line, 10)
            pdf.ln(1)


def build_compare_pdf(path, d, chart_path, title, trade_groups=None, findings=None):
    """Writes the comparison report PDF (landscape, like the other packages)."""
    Report = make_report_class()
    pdf = Report(orientation="L", format="Letter")
    pdf.title_text = f"ZayaImari comparison  |  {title}  |  made {datetime.now():%b %d, %Y}"
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(14, 10, 14)
    cols = d["columns"]

    # ---- Page 1: what was compared and the summary ----
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(*INK)
    pdf.cell(0, 12, "Backtest comparison", new_x="LMARGIN", new_y="NEXT")
    body_text(pdf, title, 14, INK, bold=True)
    pdf.ln(3)

    heading(pdf, "Runs compared")
    rows = [["#", "Name", "Strategy", "Symbol", "Test dates", "Run on", "Why"]]
    for i, c in enumerate(cols, 1):
        why = c["note"] if c["note"] and c["note"] != c["label"] else "-"     # skip it when it is the name
        rows.append([str(i), c["label"], c["strategyName"], c["symbol"], c["window"], c["when"], why])
    simple_table(pdf, rows, (6, 56, 24, 12, 44, 26, 52), 9)
    if not d["sameWindow"]:
        body_text(pdf, "Warning: these runs did not use the same test dates, so the comparison is not exact.",
                  10, LOSS_RGB, bold=True)
        pdf.ln(2)

    if findings:
        report_page(pdf, findings)
        pdf.add_page()
    heading(pdf, "What the numbers say")
    for line in compare_summary(d):
        body_text(pdf, "- " + line, 10)
        pdf.ln(1)
    body_text(pdf, "Profit factor above 1.00 means it made money. R = the amount risked on a trade. "
                   "Dollar figures are after commissions and slippage unless marked before costs.", 9, MUTED)

    # ---- Page 2: the side-by-side table ----
    pdf.add_page()
    heading(pdf, "Side by side")
    body_text(pdf, "* = best value in that row." + (" Dollar rows are not marked because these runs are from "
                   "different strategies." if d["mixedStrategies"] else ""), 9, MUTED)
    pdf.ln(2)
    dollars = DOLLAR_KEYS | {k for k in cols[0]["stats"] if k.startswith("year")}
    header = ["", *[f"{i}. {c['label']}" for i, c in enumerate(cols, 1)]]
    widths = (46, *[200 / max(len(cols), 1)] * len(cols))
    font = 8.5 if len(cols) <= 4 else 7.5
    rows, more = [header], None
    main_rows = rows
    for row in compare_rows_for(cols):
        if len(row) == 1:                    # a section heading
            if more is None:
                # The main numbers end here: finish that table, then put the
                # extra sections (sides, risk, years) on their own page.
                rows.append(["Period", *[f"{c['stats']['first']} to {c['stats']['last']}" for c in cols]])
                rows.append(["How trades ended", *["\n".join(f"{k}: {v}" for k, v in c["stats"]["endings"].items())
                                                    or "-" for c in cols]])
                more = rows = [header]
            rows.append([row[0].split(" (")[0].upper(), *[""] * len(cols)])
            continue
        label, key, how, better = row
        vals = [c["stats"].get(key) for c in cols]
        real = [v for v in vals if v is not None]
        best = None
        # Mark the best only when there is a real winner (and not dollars across strategies).
        if better and len(real) >= 2 and not (d["mixedStrategies"] and key in dollars):
            best = max(real) if better == "high" else min(real)
            if all(v == best for v in real):
                best = None
        rows.append([label, *[compare_value_text(v, how) + (" *" if best is not None and v == best else "")
                              for v in vals]])
        if more is None:
            main_rows = rows
    simple_table(pdf, main_rows, widths, font)
    if more:
        pdf.add_page()
        heading(pdf, "Longs vs shorts, risk and year by year")
        body_text(pdf, "* = best value in that row. Accounts: the same trades at the same size replayed from a "
                       "smaller start; wiped out = the balance fell under $100. Year rows are net profit after "
                       "costs for trades in that year.", 9, MUTED)
        pdf.ln(2)
        simple_table(pdf, more, widths, font)

    # ---- Page 3: profit over time ----
    if chart_path:
        pdf.add_page()
        heading(pdf, "Profit over time (after costs)")
        body_text(pdf, "Each line is one run's total profit or loss, trade by trade. A steady line is easier "
                       "to trust than one that jumps around, even when both end in the same place.", 9.5, MUTED)
        pdf.ln(2)
        fit_image(pdf, chart_path, 150)

    # ---- Same-date trade charts: one page per trade (or day), each run side by side ----
    for g in trade_groups or []:
        pdf.add_page()
        heading(pdf, g["title"])
        body_text(pdf, g["why"], 9.5, MUTED)
        pdf.ln(2)
        n = len(g["trades"])
        per_row = 1 if n == 1 else 2 if n <= 4 else 3   # 5 or 6 runs fit 3 to a row
        gap = 6
        w = (pdf.w - pdf.l_margin - pdf.r_margin - gap * (per_row - 1)) / per_row
        y0 = pdf.get_y()
        row_h = 0
        for i, tr in enumerate(g["trades"]):
            col = i % per_row
            if col == 0 and i:
                y0 += row_h + 4                     # next row below the tallest chart in this row
                row_h = 0
            x = pdf.l_margin + col * (w + gap)
            pdf.set_xy(x, y0)
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*INK)
            label = pdf_text(tr["label"])
            # Shorten long names so they don't run into the next chart's title
            while len(label) > 4 and pdf.get_string_width(label) > w - 2:
                label = label[:-4] + "..."
            pdf.cell(w, 5, label, new_x="LEFT", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(*MUTED)
            pdf.cell(w, 4.5, pdf_text(tr["outcome"]), new_x="LEFT", new_y="NEXT")
            h = 9.5
            if tr.get("image"):
                from PIL import Image
                with Image.open(tr["image"]) as im:
                    w_px, h_px = im.size
                ih = w * h_px / w_px
                pdf.image(tr["image"], x=x, y=y0 + 10, w=w, h=ih)
                h += ih
            row_h = max(row_h, h)

    # ---- Last page: settings that differ ----
    pdf.add_page()
    heading(pdf, "What's different (settings)")
    if not d["settingsDiffer"]:
        body_text(pdf, "Every setting was the same, so any difference comes from the data or the code.", 10)
    else:
        body_text(pdf, "Only settings that are not the same in every run are listed. \"-\" = that run did not have the setting.", 9.5, MUTED)
        pdf.ln(2)
        rows = [["Setting", *[f"{i}. {lbl}" for i, lbl in enumerate(d["runLabels"], 1)]]]
        rows += [[s["name"], *[str(v) for v in s["values"]]] for s in d["settingsDiffer"]]
        simple_table(pdf, rows, (40, *[60 / max(len(d["runLabels"]), 1) * 3] * len(d["runLabels"])), 9)
    pdf.output(path)


def build_compare_html(path, d, chart_path, title, trade_groups=None, findings=None):
    """Writes the one-file HTML version of a comparison package (same content
    as build_compare_pdf, one tab per part). Works on an iPad with no internet."""
    doc = new_html_report("Backtest comparison", f"{title}  |  made {datetime.now():%b %d, %Y}")
    cols = d["columns"]
    # ---- Runs compared ----
    doc.section("Runs compared")
    rows = [["#", "Name", "Strategy", "Symbol", "Test dates", "Run on", "Why"]]
    for i, c in enumerate(cols, 1):
        why = c["note"] if c["note"] and c["note"] != c["label"] else "-"
        rows.append([str(i), c["label"], c["strategyName"], c["symbol"], c["window"], c["when"], why])
    doc.table(rows, name="runs-compared")
    if not d["sameWindow"]:
        doc.verdict("These runs did not use the same test dates, so the comparison is not exact.", passed=False)
    # ---- Summary for review (mentor report) ----
    if findings:
        doc.section("Summary for review")
        doc.verdict("Verdict: " + findings["verdict"], passed=bool(findings["passed"]))
        doc.heading("Checks")
        doc.note("Made money = net after costs above $0. Held up = made money both before and after the split date "
                 "(pick-then-check). $5k start OK = the same trades replayed from $5,000 never fell under $100. "
                 "OK at $0.95 = net still above $0 at $0.95 commission per side. Not 1 year = the profit does not "
                 "vanish without the best year. \"-\" = does not apply.")
        doc.table([findings["head"], *findings["rows"]], name="checks")
        if findings["notes"]:
            doc.heading("Worth knowing")
            doc.bullets(findings["notes"])
    doc.section("What the numbers say")
    doc.bullets(compare_summary(d))
    doc.note("Profit factor above 1.00 means it made money. R = the amount risked on a trade. "
             "Dollar figures are after commissions and slippage unless marked before costs.")
    # ---- Side by side (same rows and best-value stars as the PDF) ----
    doc.section("Side by side")
    doc.note("* = best value in that row." + (" Dollar rows are not marked because these runs are from "
             "different strategies." if d["mixedStrategies"] else ""))
    dollars = DOLLAR_KEYS | {k for k in cols[0]["stats"] if k.startswith("year")}
    header = ["", *[f"{i}. {c['label']}" for i, c in enumerate(cols, 1)]]
    rows, more = [header], None
    main_rows = rows
    for row in compare_rows_for(cols):
        if len(row) == 1:
            if more is None:
                rows.append(["Period", *[f"{c['stats']['first']} to {c['stats']['last']}" for c in cols]])
                rows.append(["How trades ended", *["; ".join(f"{k}: {v}" for k, v in c["stats"]["endings"].items())
                                                    or "-" for c in cols]])
                more = rows = [header]
            rows.append([row[0].split(" (")[0].upper(), *[""] * len(cols)])
            continue
        label, key, how, better = row
        vals = [c["stats"].get(key) for c in cols]
        real = [v for v in vals if v is not None]
        best = None
        if better and len(real) >= 2 and not (d["mixedStrategies"] and key in dollars):
            best = max(real) if better == "high" else min(real)
            if all(v == best for v in real):
                best = None
        rows.append([label, *[compare_value_text(v, how) + (" *" if best is not None and v == best else "")
                              for v in vals]])
        if more is None:
            main_rows = rows
    doc.table(main_rows, name="side-by-side")
    if more:
        doc.section("Longs, shorts, risk, years")
        doc.note("* = best value in that row. Accounts: the same trades at the same size replayed from a smaller "
                 "start; wiped out = the balance fell under $100. Year rows are net profit after costs.")
        doc.table(more, name="more-numbers")
    # ---- Profit over time ----
    if chart_path:
        doc.section("Profit over time")
        doc.note("Each line is one run's total profit or loss, trade by trade. A steady line is easier to trust "
                 "than one that jumps around, even when both end in the same place.")
        doc.image(chart_path)
    # ---- Same-date trade charts ----
    if trade_groups:
        doc.section("Same-date trades")
        for g in trade_groups:
            doc.heading(g["title"])
            doc.note(g["why"])
            for tr in g["trades"]:
                if tr.get("image"):
                    doc.image(tr["image"], caption=f"{tr['label']}: {tr['outcome']}")
                else:
                    doc.text(f"{tr['label']}: {tr['outcome']}")
    # ---- Settings that differ ----
    doc.section("What's different")
    if not d["settingsDiffer"]:
        doc.text("Every setting was the same, so any difference comes from the data or the code.")
    else:
        doc.note("Only settings that are not the same in every run are listed. \"-\" = that run did not have the setting.")
        rows = [["Setting", *[f"{i}. {lbl}" for i, lbl in enumerate(d["runLabels"], 1)]]]
        rows += [[s_["name"], *[str(v) for v in s_["values"]]] for s_ in d["settingsDiffer"]]
        doc.table(rows, name="settings-differences")
    doc.save(path)


def act_make_compare_package(body):
    """Builds a comparison package from the runs picked on the Compare tab:
    mentor-packages/Comparisons/<date> <name>/ with <date> <name>.pdf,
    images/, data/, and <date> <name>.zip (to send) in the same folder."""
    global last_package
    try:
        import fpdf  # noqa: F401  (only checking it is installed)
    except ImportError:
        raise ValueError("The PDF add-on is not installed on this Mac yet. In Terminal type: zaya  then  uv sync  "
                         "then quit and reopen Zaya.")
    d = act_compare(body)       # same numbers as the Compare tab (also checks the picks)

    # A fresh "<date> <name>" folder; " 2", " 3"... if the name is used today.
    title = package_name(body.get("name"))
    cmp_dir = os.path.join(PACKAGES_DIR, "Comparisons")
    os.makedirs(cmp_dir, exist_ok=True)
    base = f"{datetime.now():%Y-%m-%d} {title}"
    name, n = base, 2
    while os.path.exists(os.path.join(cmp_dir, name)):
        name, n = f"{base} {n}", n + 1
    folder = os.path.join(cmp_dir, name)
    img_dir, data_dir = os.path.join(folder, "images"), os.path.join(folder, "data")
    os.makedirs(img_dir)
    os.makedirs(data_dir)

    # 1. The profit-over-time chart drawn on the page.
    chart_path = None
    if body.get("chart"):
        chart_path = os.path.join(img_dir, "profit-over-time.png")
        save_png(body["chart"], chart_path)

    # 1b. Same-date trade charts drawn on the page. The groups are worked out
    #     again here, so only pictures for those exact trades are accepted.
    trade_groups = []
    images = body.get("tradeCharts") or []
    if images:
        picked = act_compare_trades(body)["groups"]
        for gi, g in enumerate(picked):
            for ri, tr in enumerate(g["trades"]):
                img = next((x.get("image") for x in images if x.get("group") == gi and x.get("run") == ri), None)
                if img:
                    path = os.path.join(img_dir, f"trade-{gi + 1:02d}-run-{ri + 1}.png")
                    save_png(img, path)
                    tr["image"] = path
        trade_groups = picked

    # 2. Data: the side-by-side table, the settings that differ, and every run's trades.
    cols = d["columns"]
    numbered = [r for r in compare_rows_for(cols) if len(r) > 1]       # skip section headings
    table = pd.DataFrame({f"{i}. {c['label']}": [compare_value_text(c["stats"].get(key), how)
                                                 for _, key, how, _ in numbered]
                          for i, c in enumerate(cols, 1)}, index=[label for label, _, _, _ in numbered])
    table.to_csv(os.path.join(data_dir, "comparison.csv"), index_label="Number")
    diff = pd.DataFrame([[s["name"], *s["values"]] for s in d["settingsDiffer"]],
                        columns=["Setting", *[f"{i}. {lbl}" for i, lbl in enumerate(d["runLabels"], 1)]])
    diff.to_csv(os.path.join(data_dir, "settings-differences.csv"), index=False)
    for i, p in enumerate(body["runs"], 1):
        st = get_strategy({"strategy": p["strategy"]})
        trades = load_trades(st, os.path.join(ARCHIVE_DIR, st["key"], str(p["id"])))
        safe = re.sub(r"[^A-Za-z0-9]+", "-", d["runLabels"][i - 1]).strip("-").lower()[:50]
        trades.to_csv(os.path.join(data_dir, f"run-{i}-{safe}-trades.csv"), index=False)

    # 3. The PDF, named like the package so it is easy to find on an iPad.
    pdf_path = os.path.join(folder, name + ".pdf")
    # Mentor report: a summary page with a verdict and checks, after the run list.
    findings = None
    if body.get("report"):
        findings = report_findings(d, body["runs"], check_split(body, {"start": "", "end": ""}) if body.get("split") else "")
    build_compare_pdf(pdf_path, d, chart_path, name, trade_groups, findings)
    # The same report as one HTML file (tabs, works on an iPad), before the zip so the zip has it.
    html_path = os.path.join(folder, name + ".html")
    build_compare_html(html_path, d, chart_path, name, trade_groups, findings)

    # 4. Zip it (built next to the folder, then moved inside, like the other packages).
    built = shutil.make_archive(folder, "zip", cmp_dir, name)
    zip_path = os.path.join(folder, name + ".zip")
    shutil.move(built, zip_path)
    last_package = {"zip": zip_path, "pdf": pdf_path, "html": html_path}
    index = read_json(PACKAGE_INDEX, [])
    index.append({"strategy": "compare", "run": None, "runs": body["runs"], "name": name,
                  "zip": os.path.relpath(zip_path, PACKAGES_DIR), "pdf": os.path.relpath(pdf_path, PACKAGES_DIR),
                  "made": datetime.now().strftime("%Y-%m-%d %H:%M")})
    write_json(PACKAGE_INDEX, index)
    size_mb = os.path.getsize(zip_path) / 1_000_000
    where = f"mentor-packages/Comparisons/{name}/{name}.zip"
    return {"message": f"Comparison package ready: {where} ({size_mb:.1f} MB).", "name": name, "where": where}


