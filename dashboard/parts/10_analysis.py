# Part 10 of the dashboard server: Written analysis ("What the results say").
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Written analysis ("What the results say") ====================

# Plain words for the EMA test's exit reasons.
ENDING_WORDS = {
    "initial stop hit": "hit the starting stop",
    "breakeven hit": "were stopped at entry after reaching +1R",
    "locked +1R hit": "were stopped at the locked +1R",
    "trailing hit": "hit the trailing stop",            # when the trail starts depends on the run's settings
    "end of day (2:55 PM close)": "were closed at 2:55 PM",
    "end of day (market closed early)": "were closed early on a short market day",
}


def ending_words(reason):
    """Plain words for one exit reason. Profit-target reasons carry their
    own R level (for example "profit target (+2R) hit")."""
    if reason.startswith("profit target"):
        return "closed at the " + reason.replace(" hit", "")
    return ENDING_WORDS.get(reason, reason)


def hour_label(hour):
    """13 -> '1 PM'."""
    return f"{(hour - 1) % 12 + 1} {'AM' if hour < 12 else 'PM'}"


def headline_numbers(res):
    """The few numbers per symbol kept in the run history."""
    return {sym: {k: s[k] for k in ("trades", "winRate", "avgR", "profitFactor", "returnPct", "drawdown")}
            for sym, s in res["symbols"].items()}


def analyze(st, res, prev_run, changed):
    """Writes a short plain-English analysis of one strategy's results.
    Every finding is a fixed check worked out from the numbers (no guessing).
    prev_run = the run to compare with (or None), changed = settings changed
    since that run.
    Returns {"verdict": {tone, headline, sub}, "findings": [...]}, where each
    finding is {kind, tone, headline, title, text}:
      tone     - "bad" (a problem), "watch", "good" or "info"
      headline - a few punchy words for the top-3 cards
      title    - a plain label, text - the full sentence(s)
    The page shows the verdict as a banner and the 3 most important findings."""
    trades = load_trades(st)
    if trades.empty:
        return {"verdict": None, "findings": []}
    out = []

    def add(kind, tone, headline, title, text):
        out.append({"kind": kind, "tone": tone, "headline": headline, "title": title, "text": text})

    syms = res["symbols"]
    scope = "" if len(syms) == 1 else " (all symbols together)"
    n = len(trades)
    wins, losses = trades[trades["profit"] > 0], trades[trades["profit"] < 0]

    # ---- The verdict banner: all trades together ----
    total = trades["profit"].sum()
    gross_win, gross_loss = wins["profit"].sum(), -losses["profit"].sum()
    pf = gross_win / gross_loss if gross_loss > 0 else None
    if pf is None:
        tone, headline = "watch", "Never lost a trade: too good to be true"
    elif pf < 0.9:
        tone, headline = "bad", "Losing money: no edge"
    elif pf < 1.1:
        tone, headline = "watch", "Roughly break-even: no real edge yet"
    elif pf < 1.5:
        tone, headline = "good", "Small edge: worth a closer look"
    else:
        tone, headline = "watch", "Strong edge: double-check it before trusting it"
    if len(syms) == 1:
        s = next(iter(syms.values()))
        sub = (f"{money_text(s['profit'])} over {s['trades']:,} trades ({s['returnPct']:+.1f}%), "
               f"profit factor {'n/a' if pf is None else f'{pf:.2f}'}")
    else:
        def pf_text(v):
            """Profit factor as text ('n/a' if there were no losses)."""
            return "n/a" if v is None else f"{v:.2f}"
        sub = "  |  ".join(f"{sym} {money_text(s['profit'])} (profit factor {pf_text(s['profitFactor'])})"
                           for sym, s in syms.items())
    if n < 30:
        tone, sub = "watch", sub + f". Only {n} trades: too few to trust either way"
    verdict = {"tone": tone, "headline": headline, "sub": sub, "change": ""}

    # Results per symbol, only when there is more than one (else the banner says it).
    if len(syms) > 1:
        for sym, s in syms.items():
            spf = s["profitFactor"]
            add("money" if s["profit"] >= 0 else "loss", "info",
                f"{sym}: {money_text(s['profit'])}", f"{sym} results",
                f"{money_text(s['profit'])} over {s['trades']} trades ({s['returnPct']:+.1f}%), "
                f"profit factor {'n/a' if spf is None else f'{spf:.2f}'}.")

    # ---- Win rate compared with the win rate it needs to break even ----
    if len(wins) and len(losses):
        avg_win, avg_loss = wins["profit"].mean(), -losses["profit"].mean()
        need = avg_loss / (avg_win + avg_loss) * 100
        have = len(wins) / n * 100
        gap = have - need
        if gap > 5:
            tone, head = "good", "Wins often enough to profit"
        elif gap > 0:
            tone, head = "watch", "Barely wins often enough"
        elif gap > -5:
            tone, head = "watch", "Just short of the win rate it needs"
        else:
            tone, head = "bad", "Doesn't win often enough"
        add("winrate", tone, head, "Win rate vs what it needs",
            f"Wins {have:.0f}% of trades and needs about {need:.0f}% to break even "
            f"(average win {money_text(avg_win)}, average loss {money_text(avg_loss)}){scope}.")

    # ---- Trading costs (only results that record them) ----
    if {"commission", "slippage_cost", "gross_profit"} <= set(trades.columns):
        gross = trades["gross_profit"].sum()
        costs = trades["commission"].sum() + trades["slippage_cost"].sum()
        if gross > 0 and total < 0:
            tone, head = "bad", "Costs flipped it to a loss"
            text = (f"Made {money_text(gross)} before costs. {money_text(costs)} in commissions and slippage "
                    f"(about {money_text(costs / n)} a trade) turned it into {money_text(total)}.")
        elif gross > 0:
            share = costs / gross * 100
            tone, head = ("watch", "Costs eat most of the profit") if share > 50 else ("good", "Costs are manageable")
            text = f"Costs ({money_text(costs)}, about {money_text(costs / n)} a trade) took {share:.0f}% of the {money_text(gross)} made before costs."
        else:
            tone, head = "bad", "Losing even before costs"
            text = f"Lost {money_text(gross)} before costs. Costs ({money_text(costs)}) made it worse, but they are not the main problem."
        add("costs", tone, head, "Trading costs", text)

    # ---- How trades ended ----
    if "exit_reason" in trades:
        shares = trades["exit_reason"].value_counts(normalize=True)
        stop = shares.get("initial stop hit", 0)
        eod = shares.get("end of day (2:55 PM close)", 0)
        text = "; ".join(f"{v * 100:.0f}% {ending_words(k)}" for k, v in shares.head(3).items()) + "."
        if stop >= 0.5:
            tone, head = "bad", "Most trades hit the starting stop"
        elif eod >= 0.2:
            tone, head = "watch", "Many trades just run out of time"
            text += f" {eod * 100:.0f}% never reached their stop or a profit step before 2:55 PM."
        else:
            tone, head = "info", "How trades ended"
        add("exits", tone, head, "How trades ended", text)
    else:
        stopped = (trades["r_multiple"] <= -0.9).mean() * 100
        both = (trades["r_multiple"] >= 1.2).mean() * 100
        first = (trades["hit_target_1"] & (trades["r_multiple"] > 0.05) & (trades["r_multiple"] < 1.2)).mean() * 100
        tone, head = ("bad", "Most trades hit the full stop") if stopped >= 50 else ("info", "How trades ended")
        add("exits", tone, head, "How trades ended",
            f"{stopped:.0f}% hit the stop for a full loss, {first:.0f}% hit only the first target, "
            f"and {both:.0f}% hit both targets{scope}.")

    # ---- Buys vs sells ----
    sides = trades.groupby("side")["profit"].agg(["count", "sum"])
    if len(sides) == 2:
        lo, sh = sides.loc["long"], sides.loc["short"]
        if lo["sum"] > 0 and sh["sum"] > 0:
            tone, head = "good", "Both buys and sells made money"
        elif lo["sum"] <= 0 and sh["sum"] <= 0:
            tone, head = "bad", "Both buys and sells lost"
        else:
            tone, head = "watch", f"Only {'buys' if lo['sum'] > sh['sum'] else 'sells'} made money"
        add("sides", tone, head, "Buys vs sells",
            f"Buys {money_text(lo['sum'])} over {int(lo['count']):,} trades. "
            f"Sells {money_text(sh['sum'])} over {int(sh['count']):,} trades{scope}.")

    # ---- Time of day ----
    hours = trades.groupby(trades["entry_time"].dt.hour)["profit"].agg(["count", "sum"])
    busy = hours[hours["count"] >= max(10, n * 0.05)]
    empty = [h for h, v in res["byHour"].items() if v["trades"] == 0]
    if len(busy) >= 2:
        best, worst = busy["sum"].idxmax(), busy["sum"].idxmin()
        best_word = "Best" if busy.loc[best, "sum"] > 0 else "Least bad"
        text = (f"{best_word} hour to start a trade: {hour_label(best)} ({money_text(busy.loc[best, 'sum'])}). "
                f"Worst: {hour_label(worst)} ({money_text(busy.loc[worst, 'sum'])}).")
        if empty:
            text += f" No trades at {', '.join(empty)}, even though the trading window allows it."
            add("hours", "watch", f"No trades at {', '.join(empty)}", "Time of day", text)
        else:
            add("hours", "info", f"Best {hour_label(best)}, worst {hour_label(worst)}", "Time of day", text)

    # ---- Stop distance (only results that record it) ----
    if "stop_points" in trades:
        med, big = trades["stop_points"].median(), trades["stop_points"].max()
        wide = int((trades["stop_points"] > 3 * med).sum())
        cap = next((x["value"] for x in read_settings(st) if x["name"] == "MAX_STOP_POINTS"), 0) or 0
        if wide:
            advice = (f"MAX_STOP_POINTS is already {cap:g}, so nothing bigger than that was taken." if cap
                      else "A max stop distance (MAX_STOP_POINTS) would skip those.")
            add("stops", "watch" if cap else "bad", "Some stops are huge", "Stop distance",
                f"Typical stop {med:.1f} points, but {wide} trades were over {3 * med:.0f} points "
                f"(biggest {big:,.0f}). " + advice)
        else:
            add("stops", "good", "Stop sizes look steady", "Stop distance",
                f"Typical stop {med:.1f} points, biggest {big:,.1f}.")

    # ---- Rough patches ----
    dd = max(s["drawdown"] for s in syms.values())
    streak = max(s["longestLosing"] for s in syms.values())
    tone, head = (("bad", "Deep drop from the high point") if dd >= 30 else
                  ("watch", "Noticeable drop from the high point") if dd >= 15 else
                  ("good", "Drops stay small"))
    add("drawdown", tone, head, "Rough patches",
        f"Worst drop {dd}% of the account. Longest losing streak {streak} trades in a row. "
        "Could you sit through that live?")

    # ---- Year by year ----
    years = trades.groupby(trades["entry_time"].dt.year)["profit"].sum()
    if len(years) >= 2:
        good = int((years > 0).sum())
        share = good / len(years)
        tone, head = (("good", "Made money most years") if share >= 0.7 else
                      ("watch", "Up and down year to year") if share >= 0.4 else
                      ("bad", "Lost money most years"))
        add("years", tone, head, "Year by year",
            f"Made money in {good} of {len(years)} years. Best {years.idxmax()} ({money_text(years.max())}), "
            f"worst {years.idxmin()} ({money_text(years.min())}).")

    # ---- Compared with the run before (also a short line in the banner) ----
    if prev_run:
        before, now = prev_run.get("results", {}), headline_numbers(res)
        lines, short = [], []
        for sym in now:
            if sym not in before:
                continue
            a, b = before[sym], now[sym]
            fmt = lambda v: "n/a" if v is None else f"{v:.2f}"
            lines.append(f"{sym}: win rate {a['winRate']}% -> {b['winRate']}%, profit factor "
                         f"{fmt(a['profitFactor'])} -> {fmt(b['profitFactor'])}, return {a['returnPct']:+.1f}% -> "
                         f"{b['returnPct']:+.1f}%, trades {a['trades']} -> {b['trades']}.")
            short.append((f"{sym} " if len(now) > 1 else "") + f"profit factor {fmt(a['profitFactor'])} -> {fmt(b['profitFactor'])}")
        if lines:
            what = ("Settings changed: " + "; ".join(f"{k} {v[0]} -> {v[1]}" for k, v in changed.items()) + "."
                    if changed else "No settings changed.")
            add("compare", "info", "Since the last run", f"Compared with the run on {prev_run['when']}",
                " ".join(lines) + " " + what)
            same = all(before.get(sym) == now[sym] for sym in now)
            verdict["change"] = "Since last run: same results" if same else "Since last run: " + ", ".join(short)

    # ---- Always last: the overfitting reminder ----
    add("note", "info", "Before you change anything", "Before you change anything",
        "These are past results. Check what stands out with your mentor first, and change one setting at a "
        "time. Tuning settings until the past looks good is overfitting, and it rarely holds up live.")
    return {"verdict": verdict, "findings": out}


def current_analysis(st, res):
    """The analysis for the results on screen. If the newest logged run IS
    these results, compare with the run before it; otherwise compare with
    the newest logged run."""
    runs = [r for r in read_history() if r.get("strategy", "sd") == st["key"]]
    if runs and runs[-1].get("results") == headline_numbers(res):
        return analyze(st, res, runs[-2] if len(runs) > 1 else None, runs[-1].get("changed") or {})
    prev = runs[-1] if runs else None
    changed = {}
    if prev:
        snap = settings_snapshot(st)
        changed = {k: [prev["settings"].get(k), v] for k, v in snap.items() if prev["settings"].get(k) != v}
    return analyze(st, res, prev, changed)


