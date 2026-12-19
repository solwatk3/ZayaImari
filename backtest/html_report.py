"""html_report.py - builds ONE self-contained HTML report file.

The finished file has everything inside it (styles, script, pictures), so it
opens by double-click (or tap) on a Mac, PC, iPad or phone, with no internet
and nothing to install. Same idea as a StepTrail HTML guide.

Master copy: Claude_Projects/_shared/html-report/html_report.py
Projects get their own COPY of this file (newproj does it for new projects).
If you improve it, change the master and bump __version__ below.

Quick example:
    from html_report import HTMLReport, check
    doc = HTMLReport("My report", subtitle="Made Dec 18, 2026",
                     footer="Data: ... ", layout="tabs")
    doc.section("Summary")
    doc.verdict("Passed: 3 of 3 goals met", passed=True, detail="One line why.")
    doc.text("A paragraph.")
    doc.table([["Name", "Score"], ["A", "1.5"], ["B", "-2"]])
    doc.image("chart.png", caption="What the chart shows")
    doc.section("Next part")
    ...
    path = doc.save("report.html")
    check(path)                       # prints a short pass/fail list

Pieces you can add: section, heading, text, note, bullets, verdict, table,
image, checks, line_chart, bar_chart. Every piece goes into the most recent
section. line_chart and bar_chart are drawn by this file (no picture needed):
they show even when scripts are blocked, and when scripts run, a tap shows
exact numbers. A bar_chart and a table with the same link= name are tied
together: tap a row to light up its bar, tap a bar to find its row.

Layouts:
    "tabs"   - (default) a left-hand menu (always on screen) with one
               section shown at a time, plus a "Full summary" button that
               shows every section together. The tabs work even when
               scripts are blocked (iPad quick previews in Files or Mail).
    "scroll" - every section on one long page with a jump menu at the top.

Themes: "ink-gold" (dashboard colors, default) or "tennessee" (orange + navy),
or pass your own dict with the same keys as THEMES["ink-gold"].

Needs only the Python standard library.
"""
__version__ = "1.2.0"

import base64
import html
import json
import math
import mimetypes
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

# Color sets. Keys become CSS variables (for example --dark).
THEMES = {
    "ink-gold": {
        "dark": "#111111", "accent": "#C9A227", "bg": "#FAF8F5", "card": "#FFFFFF",
        "muted": "#6B6B6B", "line": "#E6E1DA", "soft": "#F4F1EC",
        "pass": "#EAF5EC", "pass_ink": "#1E7B45", "fail": "#FFF4E0", "fail_ink": "#9A5B00",
    },
    "tennessee": {
        "dark": "#1F2A44", "accent": "#FF8200", "bg": "#F7F8FA", "card": "#FFFFFF",
        "muted": "#5F6B7A", "line": "#E1E5EB", "soft": "#EEF1F5",
        "pass": "#EAF5EC", "pass_ink": "#1E7B45", "fail": "#FFF4E0", "fail_ink": "#9A5B00",
    },
}


# Chart colors for series, always used in this order (blue, orange, violet, pink).
# Checked as a set so colorblind readers can tell them apart. Green and red are
# left out on purpose: keep them for good/bad (profit/loss).
SERIES_COLORS = ["#257de0", "#f47230", "#6a4ce2", "#ee7fac"]

# Size of the drawing area for charts (the chart then stretches to fit the screen).
CHART_W = 720


def _esc(value):
    """Makes any value safe to put inside HTML."""
    return html.escape(str(value), quote=True)


def _slug(text, n):
    """A short id for a section, used in links like report.html#s2-summary."""
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:40]
    return f"s{n}-{s}" if s else f"s{n}"


def _num(v, prefix="", suffix="", decimals=1):
    """Formats a number for a chart: -1234.5 -> "-$1,234.5" with prefix "$"."""
    sign = "-" if v < 0 else ""
    return f"{sign}{prefix}{abs(v):,.{decimals}f}{suffix}"


def _ticks(lo, hi, n=6):
    """Round-number axis ticks covering lo..hi (about n of them)."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start, end = math.floor(lo / step) * step, math.ceil(hi / step) * step
    count = int(round((end - start) / step))
    return [round(start + i * step, 10) for i in range(count + 1)], step


def _to_x(v, dates):
    """Turns an x value into a plain number: dates become days since 1970 (UTC)."""
    if not dates:
        return float(v)
    if isinstance(v, str):
        v = datetime.fromisoformat(v)
    if isinstance(v, date) and not isinstance(v, datetime):
        v = datetime(v.year, v.month, v.day, tzinfo=timezone.utc)
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.timestamp() / 86400


def _legend(items):
    """The color key above a chart. items: (name, color, kind, dashed, opacity)."""
    out = []
    for name, color, kind, dashed, opacity in items:
        if kind == "line":
            dash = ' stroke-dasharray="5 3"' if dashed else ""
            mark = (f'<svg width="24" height="10" aria-hidden="true"><line x1="0" y1="5" x2="24" y2="5" stroke="{color}" '
                    f'stroke-width="{1.6 if dashed else 2.5}"{dash} opacity="{opacity}"/></svg>')
        else:
            mark = f'<svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="2" fill="{color}"/></svg>'
        out.append(f'<span class="li">{mark}{_esc(name)}</span>')
    return f'<div class="legend">{"".join(out)}</div>'


class HTMLReport:
    """Collects the pieces of a report, then writes one HTML file with save()."""

    def __init__(self, title, subtitle="", footer="", brand="", theme="ink-gold", layout="tabs"):
        if layout not in ("tabs", "scroll"):
            raise ValueError('layout must be "tabs" or "scroll"')
        self.title, self.subtitle, self.footer, self.brand = title, subtitle, footer, brand
        self.theme = THEMES[theme] if isinstance(theme, str) else theme
        self.layout = layout
        self.sections = []        # each one: {"title": str, "id": str, "blocks": [html strings]}

    # ---- adding pieces

    def _add(self, block_html):
        """Puts one finished piece into the current section (makes one if needed)."""
        if not self.sections:
            self.section("Overview")
        self.sections[-1]["blocks"].append(block_html)

    def section(self, title):
        """Starts a new section. In "tabs" layout each section is one tab."""
        self.sections.append({"title": str(title), "id": _slug(title, len(self.sections) + 1), "blocks": []})

    def heading(self, text):
        """A smaller heading inside a section."""
        self._add(f'<h3>{_esc(text)}</h3>')

    def text(self, text, bold=False):
        """A paragraph. Line breaks in the text are kept."""
        cls = ' class="b"' if bold else ''
        self._add(f'<p{cls}>{_esc(text)}</p>')

    def note(self, text):
        """A small grey explanation line."""
        self._add(f'<p class="note">{_esc(text)}</p>')

    def bullets(self, lines):
        """A bullet list."""
        items = "".join(f"<li>{_esc(x)}</li>" for x in lines)
        self._add(f"<ul>{items}</ul>")

    def verdict(self, text, passed, detail=None):
        """The headline box: green if passed, amber if not."""
        cls = "pass" if passed else "fail"
        mark = "&#10003; " if passed else "&#9888; "
        extra = f'<div class="vd">{_esc(detail)}</div>' if detail else ""
        self._add(f'<div class="verdict {cls}"><div class="vt">{mark}{_esc(text)}</div>{extra}</div>')

    def table(self, rows, name=None, link=None, keys=None):
        """A table. rows[0] is the heading row. Tap a heading to sort.
        Tables with more than 8 rows get a filter box.
        name: used for the Download CSV file name (default: the section title).
        link + keys: ties the table to a bar_chart with the same link name.
        keys has one entry per data row, matching the bar's key:
        "series|category" (for example "1A|2019"), or just "category" when the
        chart has one series. Tapping the row then lights up that bar."""
        if not rows:
            return
        if keys is not None and len(keys) != len(rows) - 1:
            raise ValueError("keys needs one entry per data row")
        head = "".join(f'<th scope="col">{_esc(c)}</th>' for c in rows[0])
        body = "".join((f'<tr data-key="{_esc(keys[i])}">' if keys else "<tr>") +
                       "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>" for i, r in enumerate(rows[1:]))
        label = name or (self.sections[-1]["title"] if self.sections else self.title)
        big = " big" if len(rows) - 1 > 8 else ""
        linked = f' data-link="{_esc(link)}"' if link else ""
        self._add(f'<div class="tbl{big}" data-name="{_esc(label)}"{linked}><div class="scroll">'
                  f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></div>')

    def image(self, path, caption=None):
        """A picture, built into the file. Tap it to see it full screen."""
        p = Path(path).expanduser()
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        cap = f"<figcaption>{_esc(caption)}</figcaption>" if caption else ""
        alt = _esc(caption or p.stem)
        self._add(f'<figure><img src="data:{mime};base64,{data}" alt="{alt}" loading="lazy">{cap}</figure>')

    def line_chart(self, series, title=None, y_label="", shade=None, y_prefix="", y_suffix="",
                   decimals=1, zero=True, dates=True, height=330, note=None):
        """A line chart drawn into the page. Drag or tap on it to read every line's value.
        series: [{"name": ..., "x": [...], "y": [...], "color": "#hex" (optional),
                  "dashed": False, "opacity": 1}, ...]
                x can be dates (datetime, date or "YYYY-MM-DD..." text) or plain numbers (dates=False).
                With no color, series take SERIES_COLORS in order (max 4).
        shade:  optional [(x start, x end, label), ...] tinted bands, like untested years.
        y_prefix / y_suffix / decimals: how numbers show ("$", "R", "%" ...).
        zero:   always include 0 on the y axis (and draw the zero line)."""
        W, H, L, R, T, B = CHART_W, height, 62, 16, 16, 34
        lines = []
        for i, sr in enumerate(series):
            color = sr.get("color")
            if not color:
                if i >= len(SERIES_COLORS):
                    raise ValueError("More than 4 lines without colors: give colors or split the chart.")
                color = SERIES_COLORS[i]
            pts = sorted(zip((_to_x(v, dates) for v in sr["x"]), (float(v) for v in sr["y"])))
            lines.append(dict(n=str(sr["name"]), c=color, d=bool(sr.get("dashed")), o=float(sr.get("opacity", 1)),
                              x=[p[0] for p in pts], y=[p[1] for p in pts]))
        xs = [x for ln in lines for x in ln["x"]]
        ys = [y for ln in lines for y in ln["y"]] + ([0.0] if zero else [])
        x0, x1 = min(xs), max(xs)
        if x1 == x0:
            x1 = x0 + 1
        yt, ystep = _ticks(min(ys), max(ys))
        y0, y1 = yt[0], yt[-1]
        tdec = 0 if ystep >= 1 else min(decimals, 2)
        sx = lambda x: L + (x - x0) / (x1 - x0) * (W - L - R)
        sy = lambda y: T + (y1 - y) / (y1 - y0) * (H - T - B)
        g = []
        for a, b, label in shade or []:
            xa, xb = sx(max(_to_x(a, dates), x0)), sx(min(_to_x(b, dates), x1))
            g.append(f'<rect class="shade" x="{xa:.1f}" y="{T}" width="{max(xb - xa, 0):.1f}" height="{H - T - B}"/>'
                     f'<text class="shade-t" x="{xa + 6:.1f}" y="{T + 16}">{_esc(label)}</text>')
        for v in yt:
            g.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{sy(v):.1f}" y2="{sy(v):.1f}"/>'
                     f'<text x="{L - 8}" y="{sy(v) + 4:.1f}" text-anchor="end">{_num(v, y_prefix, y_suffix, tdec)}</text>')
        if dates:
            ya = datetime.fromtimestamp(x0 * 86400, tz=timezone.utc).year
            yb = datetime.fromtimestamp(x1 * 86400, tz=timezone.utc).year
            every = max(1, math.ceil((yb - ya + 1) / 7))
            for yr in range(ya, yb + 2, every):
                xv = datetime(yr, 1, 1, tzinfo=timezone.utc).timestamp() / 86400
                if x0 <= xv <= x1:
                    g.append(f'<line class="tick" x1="{sx(xv):.1f}" x2="{sx(xv):.1f}" y1="{H - B}" y2="{H - B + 5}"/>'
                             f'<text x="{sx(xv):.1f}" y="{H - B + 20}" text-anchor="middle">{yr}</text>')
        else:
            for v in _ticks(x0, x1, 6)[0]:
                if x0 <= v <= x1:
                    g.append(f'<text x="{sx(v):.1f}" y="{H - B + 20}" text-anchor="middle">{v:g}</text>')
        if y0 < 0 < y1:
            g.append(f'<line class="zero" x1="{L}" x2="{W - R}" y1="{sy(0):.1f}" y2="{sy(0):.1f}"/>')
        g.append(f'<line class="axis" x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}"/>')
        for ln in lines:
            d = "M" + "L".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(ln["x"], ln["y"]))
            dash = ' stroke-dasharray="6 4"' if ln["d"] else ""
            g.append(f'<path d="{d}" fill="none" stroke="{ln["c"]}" stroke-width="{1.4 if ln["d"] else 2.2}" '
                     f'stroke-linejoin="round" opacity="{ln["o"]}"{dash}/>')
        g.append(f'<line class="xh" x1="0" x2="0" y1="{T}" y2="{H - B}"/>')
        g.extend(f'<circle class="dot" r="4.5" fill="{ln["c"]}" cx="-10" cy="-10"/>' for ln in lines)
        if y_label:
            g.append(f'<text class="ylab" transform="translate(14 {(T + H - B) / 2:.0f}) rotate(-90)" text-anchor="middle">{_esc(y_label)}</text>')
        data = dict(W=W, H=H, L=L, R=R, T=T, B=B, x0=x0, x1=x1, y0=y0, y1=y1, dates=dates,
                    pre=y_prefix, suf=y_suffix, dec=decimals,
                    s=[dict(n=ln["n"], c=ln["c"], x=[round(x, 3) for x in ln["x"]], y=[round(y, decimals + 2) for y in ln["y"]])
                       for ln in lines])
        js = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
        legend = _legend([(ln["n"], ln["c"], "line", ln["d"], ln["o"]) for ln in lines])
        self._add(self._chart_html("line", title, legend, W, H, "".join(g), note, js=js))

    def bar_chart(self, categories, series, title=None, y_label="", y_prefix="", y_suffix="", decimals=1,
                  colors=None, shade=None, link=None, height=300, note=None):
        """A bar chart drawn into the page. Tap a bar to see its exact value.
        categories: the labels along the bottom, for example years.
        series:     [{"name": ..., "values": [one per category], "color": "#hex" (optional)}, ...]
                    Several series are drawn side by side. With no color, series take
                    SERIES_COLORS in order (max 4).
        colors:     one series only: an optional color per category (for example by period).
        shade:      optional (first category index, last category index, label) tinted band.
        link:       a name; a table(link=same name, keys=...) is then tied to this chart.
                    Bar keys are "series name|category", or just "category" with one series."""
        W, H, L, R, T, B = CHART_W, height, 62, 16, 16, 34
        cats = [str(c) for c in categories]
        ser = []
        for i, sr in enumerate(series):
            color = sr.get("color")
            if not color:
                if i >= len(SERIES_COLORS):
                    raise ValueError("More than 4 series without colors: give colors or split the chart.")
                color = SERIES_COLORS[i]
            vals = [float(v) for v in sr["values"]]
            if len(vals) != len(cats):
                raise ValueError("each series needs one value per category")
            ser.append(dict(n=str(sr["name"]), c=color, v=vals))
        allv = [v for sr in ser for v in sr["v"]] + [0.0]
        yt, ystep = _ticks(min(allv), max(allv))
        y0, y1 = yt[0], yt[-1]
        tdec = 0 if ystep >= 1 else min(decimals, 2)
        sy = lambda y: T + (y1 - y) / (y1 - y0) * (H - T - B)
        band = (W - L - R) / len(cats)
        group = band * 0.78
        bw = group / len(ser)
        g = []
        if shade:
            a, b, label = shade
            g.append(f'<rect class="shade" x="{L + a * band:.1f}" y="{T}" width="{(b - a + 1) * band:.1f}" height="{H - T - B}"/>'
                     f'<text class="shade-t" x="{L + a * band + 6:.1f}" y="{T + 16}">{_esc(label)}</text>')
        for v in yt:
            g.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{sy(v):.1f}" y2="{sy(v):.1f}"/>'
                     f'<text x="{L - 8}" y="{sy(v) + 4:.1f}" text-anchor="end">{_num(v, y_prefix, y_suffix, tdec)}</text>')
        every = max(1, math.ceil(len(cats) / 12))
        for j, c in enumerate(cats):
            if j % every == 0:
                g.append(f'<text x="{L + (j + 0.5) * band:.1f}" y="{H - B + 20}" text-anchor="middle">{_esc(c)}</text>')
        one = len(ser) == 1
        for i, sr in enumerate(ser):
            for j, v in enumerate(sr["v"]):
                x = L + j * band + (band - group) / 2 + i * bw
                top, bot = sy(max(v, 0)), sy(min(v, 0))
                fill = colors[j] if (one and colors) else sr["c"]
                key = cats[j] if one else f'{sr["n"]}|{cats[j]}'
                label = f'{cats[j]}: {_num(v, y_prefix, y_suffix, decimals)}' if one else \
                        f'{sr["n"]}, {cats[j]}: {_num(v, y_prefix, y_suffix, decimals)}'
                g.append(f'<rect class="bar" x="{x + 1:.1f}" y="{top:.1f}" width="{max(bw - 2, 1):.1f}" '
                         f'height="{max(bot - top, 0.5):.1f}" rx="2" fill="{fill}" data-key="{_esc(key)}" '
                         f'data-label="{_esc(label)}"><title>{_esc(label)}</title></rect>')
        g.append(f'<line class="zero" x1="{L}" x2="{W - R}" y1="{sy(0):.1f}" y2="{sy(0):.1f}"/>')
        if y_label:
            g.append(f'<text class="ylab" transform="translate(14 {(T + H - B) / 2:.0f}) rotate(-90)" text-anchor="middle">{_esc(y_label)}</text>')
        legend = "" if one else _legend([(sr["n"], sr["c"], "bar", False, 1) for sr in ser])
        self._add(self._chart_html("bars", title, legend, W, H, "".join(g), note, link=link))

    def _chart_html(self, kind, title, legend, W, H, svg_body, note, js=None, link=None):
        """Wraps a drawn chart: title, color key, the drawing, a tip box and an optional note."""
        t = f'<div class="ctitle">{_esc(title)}</div>' if title else ""
        n = f'<p class="note">{_esc(note)}</p>' if note else ""
        data = f'<script type="application/json" class="cdata">{js}</script>' if js else ""
        linked = f' data-link="{_esc(link)}"' if link else ""
        label = _esc(title or "chart")
        return (f'<div class="chart {kind}"{linked}>{t}{legend}<div class="plot">'
                f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{label}">{svg_body}</svg>'
                f'<div class="tip" role="status"></div></div>{n}{data}</div>')

    def checks(self, results):
        """A short "N of N checks passed" line with the full list folded under it.
        results: [(label, passed, detail), ...]"""
        ok = sum(1 for r in results if r[1])
        cls = "pass" if ok == len(results) else "fail"
        rows = "".join(f'<li class="{"ok" if r[1] else "bad"}">{"&#10003;" if r[1] else "&#10007;"} '
                       f'{_esc(r[0])}{(" - " + _esc(r[2])) if len(r) > 2 and r[2] else ""}</li>' for r in results)
        self._add(f'<details class="checks {cls}"><summary>{ok} of {len(results)} number checks passed</summary>'
                  f'<ul>{rows}</ul></details>')

    # ---- building the file

    def render(self):
        """Returns the whole HTML page as one string."""
        css_vars = "".join(f"--{k.replace('_', '-')}:{v};" for k, v in self.theme.items())
        secs = self.sections
        if self.layout == "tabs":
            # Tabs are hidden radio buttons + labels, so they work with NO script at all.
            # One radio per section, plus one for "Full summary" (every section at once).
            radios = "".join(f'<input type="radio" name="tab" class="tabr" id="t-{x["id"]}"{" checked" if i == 0 else ""}>'
                             for i, x in enumerate(secs))
            radios += '<input type="radio" name="tab" class="tabr" id="t-all">'
            nav = "".join(f'<label for="t-{x["id"]}">{_esc(x["title"])}</label>' for x in secs)
            nav += '<label for="t-all" class="all">&#9776; Full summary</label>'
            # CSS that shows the chosen section and highlights its menu item.
            show = ",".join(f'#t-{x["id"]}:checked~.wrap #{x["id"]}' for x in secs)
            mark = ",".join(f'#t-{x["id"]}:checked~.wrap label[for="t-{x["id"]}"]' for x in secs)
            tab_css = (f"{show}{{display:block}}" if secs else "") + \
                      (f"{mark},#t-all:checked~.wrap label[for=\"t-all\"]{{background:var(--dark);color:#fff;box-shadow:inset 4px 0 0 var(--accent)}}" if secs else "")
            # Back / Next buttons at the bottom of each section (also labels, so no script needed).
            pagers = []
            for i, x in enumerate(secs):
                back = f'<label for="t-{secs[i - 1]["id"]}">&#8592; {_esc(secs[i - 1]["title"])}</label>' if i > 0 else "<span></span>"
                nxt = f'<label for="t-{secs[i + 1]["id"]}">{_esc(secs[i + 1]["title"])} &#8594;</label>' if i < len(secs) - 1 else "<span></span>"
                pagers.append(f'<div class="pager">{back}{nxt}</div>')
        else:
            radios, tab_css = "", ""
            nav = "".join(f'<a href="#{x["id"]}">{_esc(x["title"])}</a>' for x in secs)
            pagers = [""] * len(secs)
        body = "".join(f'<section id="{x["id"]}"><h2>{_esc(x["title"])}</h2>{"".join(x["blocks"])}{pg}</section>'
                       for x, pg in zip(secs, pagers))
        brand = f'<div class="brand">{_esc(self.brand)}</div>' if self.brand else ""
        sub = f'<div class="sub">{_esc(self.subtitle)}</div>' if self.subtitle else ""
        foot = f'<footer>{_esc(self.footer)}</footer>' if self.footer else ""
        return (_PAGE.replace("{{VARS}}", css_vars).replace("{{TABCSS}}", tab_css)
                .replace("{{TITLE}}", _esc(self.title))
                .replace("{{LAYOUT}}", self.layout).replace("{{RADIOS}}", radios)
                .replace("{{BRAND}}", brand).replace("{{SUB}}", sub)
                .replace("{{NAV}}", nav).replace("{{BODY}}", body).replace("{{FOOT}}", foot)
                .replace("{{VERSION}}", __version__))

    def save(self, path):
        """Writes the HTML file and returns its path."""
        out = Path(path).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.render(), encoding="utf-8")
        return out


# ---------------------------------------------------------------- checking a finished file

def check(path, max_mb=15, expect=None, quiet=False):
    """Checks a finished report file and prints one line per check.
    expect: optional list of bits of text (like "-37.6R") that must appear.
    Returns (all_passed, [(label, passed, detail), ...])."""
    p = Path(path).expanduser()
    results = []
    if not p.exists():
        results.append(("file exists", False, str(p)))
    else:
        page = p.read_text(encoding="utf-8")
        mb = p.stat().st_size / 1_000_000
        results.append(("file size", mb <= max_mb, f"{mb:.1f} MB (limit {max_mb} MB)"))
        outside = re.findall(r'(?:src|href)\s*=\s*"(https?://[^"]+)"', page)
        results.append(("works offline (nothing loaded from the internet)", not outside, ", ".join(outside[:3])))
        imgs = re.findall(r'<img [^>]*src="([^"]{0,30})', page)
        loose = [s for s in imgs if not s.startswith("data:")]
        results.append(("pictures built in", not loose, f"{len(imgs)} pictures"))
        n_sec = len(re.findall(r"<section id=", page))
        results.append(("has sections", n_sec > 0, f"{n_sec} sections"))
        results.append(("iPad ready (viewport tag)", 'name="viewport"' in page, ""))
        for bit in expect or []:
            results.append((f"shows {bit}", _esc(bit) in page, ""))
    ok = all(r[1] for r in results)
    if not quiet:
        for label, good, detail in results:
            print(("PASS " if good else "FAIL ") + label + (f" ({detail})" if detail else ""))
        print(f"{sum(r[1] for r in results)} of {len(results)} checks passed")
    return ok, results


# ---------------------------------------------------------------- the page template
# {{...}} spots are filled in by render(). Plain CSS and JavaScript, no libraries.

_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="generator" content="html_report.py {{VERSION}}">
<title>{{TITLE}}</title>
<style>
:root{ {{VARS}} --menu:230px }
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--dark);
  font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.tabr,.menur{position:absolute;opacity:0;pointer-events:none;width:1px;height:1px}
header.top{background:var(--dark);color:#fff;padding:calc(18px + env(safe-area-inset-top)) 22px 18px}
header.top h1{margin:0;font-size:1.35rem;line-height:1.3}
.brand{color:var(--accent);font-weight:700;font-size:.8rem;letter-spacing:.08em;text-transform:uppercase}
.sub{color:#cfcfcf;font-size:.9rem;margin-top:2px}
/* Menu on phones: a strip that stays stuck to the top while you scroll. */
nav{position:sticky;top:0;z-index:5;display:flex;gap:6px;overflow-x:auto;-webkit-overflow-scrolling:touch;
  padding:10px 14px;background:var(--card);border-bottom:1px solid var(--line)}
nav label,nav a{flex:0 0 auto;min-height:44px;display:flex;align-items:center;padding:0 14px;border-radius:10px;
  color:var(--dark);text-decoration:none;font-weight:600;font-size:.95rem;background:var(--soft);cursor:pointer;
  -webkit-tap-highlight-color:transparent}
nav .all{background:transparent;border:1.5px solid var(--accent)}
.menu-top{display:none}
.show-btn{display:none}
main{padding:16px;max-width:1100px;margin:0 auto}
section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 18px 8px;margin-bottom:16px}
.layout-tabs section{display:none}
#t-all:checked~.wrap section{display:block}
#t-all:checked~.wrap .pager{display:none}
{{TABCSS}}
h2{margin:0 0 12px;font-size:1.3rem;padding-bottom:6px;border-bottom:3px solid var(--accent);display:inline-block}
h3{margin:18px 0 8px;font-size:1.05rem}
p{margin:0 0 10px;white-space:pre-wrap;overflow-wrap:anywhere}
p.b{font-weight:700}
p.note{color:var(--muted);font-size:.85rem}
ul{margin:0 0 12px;padding-left:22px}
li{margin-bottom:4px;overflow-wrap:anywhere}
.verdict{border-radius:12px;padding:14px 16px;margin:0 0 14px;border-left:6px solid}
.verdict.pass{background:var(--pass);border-color:var(--pass-ink)}
.verdict.fail{background:var(--fail);border-color:var(--fail-ink)}
.vt{font-weight:700;font-size:1.05rem}
.vd{margin-top:4px;font-size:.95rem}
.tbl{margin:0 0 16px}
.tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
.tools input{font-size:16px;min-height:44px;padding:0 12px;border:1px solid var(--line);border-radius:10px;flex:1 1 220px;max-width:360px}
.tools button{min-height:44px;padding:0 14px;border:1px solid var(--line);border-radius:10px;background:var(--soft);
  font-size:.9rem;font-weight:600;color:var(--dark)}
.tools .count{color:var(--muted);font-size:.85rem}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:10px}
.big .scroll{max-height:70vh;overflow-y:auto}
table{border-collapse:collapse;width:100%;font-size:.9rem;font-variant-numeric:tabular-nums}
th{position:sticky;top:0;background:var(--dark);color:var(--accent);text-align:left;padding:12px 10px;white-space:nowrap;font-weight:700}
.js th{cursor:pointer;user-select:none;-webkit-user-select:none}
.js th:after{content:" \2195";color:#888;font-size:.8em}
th.asc:after{content:" \25B2";color:var(--accent)}
th.desc:after{content:" \25BC";color:var(--accent)}
td{padding:10px;border-top:1px solid var(--line);vertical-align:top;min-width:70px}
tbody tr:nth-child(even) td{background:var(--soft)}
figure{margin:0 0 16px}
figure img{display:block;max-width:100%;height:auto;border:1px solid var(--line);border-radius:10px;background:#fff}
.js figure img{cursor:zoom-in}
figcaption{color:var(--muted);font-size:.85rem;margin-top:6px}
.chart{margin:0 0 18px}
.ctitle{font-weight:700;margin:0 0 4px}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:.85rem;margin:0 0 6px}
.legend .li{display:inline-flex;align-items:center;gap:6px}
.plot{position:relative;border:1px solid var(--line);border-radius:10px;background:#fff;padding:6px 4px 2px}
.plot svg{display:block;width:100%;height:auto;touch-action:pan-y;-webkit-user-select:none;user-select:none}
.chart text{font:14px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;fill:var(--muted)}
.chart .grid{stroke:#ECECEC;stroke-width:1}
.chart .axis,.chart .tick{stroke:#BDBDBD;stroke-width:1}
.chart .zero{stroke:#333;stroke-width:1.2}
.chart .shade{fill:#f2a600;opacity:.09}
.chart text.shade-t{fill:#8A5A00;font-size:13px}
.chart .xh{stroke:#555;stroke-width:1;stroke-dasharray:3 3;visibility:hidden}
.chart .dot{stroke:#fff;stroke-width:2}
.js .chart .bar{cursor:pointer;transition:opacity .15s}
.chart.focus .bar{opacity:.22}
.chart.focus .bar.hl{opacity:1;stroke:var(--dark);stroke-width:2.5}
.tip{position:absolute;display:none;pointer-events:none;background:#fff;border:1px solid var(--line);border-radius:10px;
  padding:8px 10px;font-size:.85rem;line-height:1.4;box-shadow:0 6px 18px rgba(0,0,0,.14);white-space:nowrap;z-index:3}
.tip .th{font-weight:700;margin-bottom:2px}
.tip i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.js tr[data-key]{cursor:pointer}
tr.sel td{background:#FFF3CC!important}
tr.sel td:first-child{box-shadow:inset 4px 0 0 var(--accent)}
details.checks{border-radius:12px;padding:12px 16px;margin:0 0 14px}
details.checks.pass{background:var(--pass)}
details.checks.fail{background:var(--fail)}
details.checks summary{font-weight:700;min-height:28px;cursor:pointer}
details.checks li.bad{color:var(--fail-ink);font-weight:700}
.pager{display:flex;justify-content:space-between;gap:10px;margin:18px 0 10px;padding-top:14px;border-top:1px solid var(--line)}
.pager label{min-height:48px;display:flex;align-items:center;padding:0 16px;border-radius:12px;border:1px solid var(--line);
  background:var(--soft);font-size:.95rem;font-weight:600;color:var(--dark);cursor:pointer}
footer{color:var(--muted);font-size:.8rem;text-align:center;padding:10px 16px calc(28px + env(safe-area-inset-bottom));white-space:pre-wrap}
.zoom{position:fixed;inset:0;background:#000;display:none;z-index:20;overflow:auto;-webkit-overflow-scrolling:touch;padding:72px 0 48px}
.zoom.on{display:flex;align-items:center}
.zoom img{display:block;max-width:none;width:100%;height:auto;margin:auto}
.zoom button{position:fixed;top:calc(12px + env(safe-area-inset-top));right:12px;min-width:48px;min-height:48px;
  border:0;border-radius:24px;background:#fff;color:#111;font-size:1.4rem;font-weight:700}
.zoom .hint{position:fixed;bottom:calc(12px + env(safe-area-inset-bottom));left:0;right:0;text-align:center;color:#ccc;font-size:.85rem}
/* iPad (portrait and landscape) and bigger: the menu is pinned down the left side and never scrolls away. */
@media (min-width:700px){
  nav{position:fixed;top:0;bottom:0;left:0;width:calc(var(--menu) + env(safe-area-inset-left));flex-direction:column;gap:6px;
    overflow-x:hidden;overflow-y:auto;border-bottom:0;border-right:1px solid var(--line);
    padding:calc(16px + env(safe-area-inset-top)) 12px calc(16px + env(safe-area-inset-bottom)) calc(12px + env(safe-area-inset-left))}
  nav label,nav a{white-space:normal;padding:10px 14px}
  nav .all{margin-top:8px}
  .menu-top{display:flex;align-items:center;justify-content:space-between;padding:0 0 4px 4px}
  .menu-title{color:var(--muted);font-size:.75rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase}
  nav .hide-btn{min-height:36px;padding:0 10px;background:transparent;border:1px solid var(--line);font-size:.8rem;color:var(--muted)}
  .col{margin-left:calc(var(--menu) + env(safe-area-inset-left))}
  /* Collapsed menu: the side bar slides away and a small Menu button stays pinned top-left. */
  #menu-hide:checked~.wrap nav{display:none}
  #menu-hide:checked~.wrap .col{margin-left:0}
  #menu-hide:checked~.wrap header.top{padding-left:128px}
  #menu-hide:checked~.wrap .show-btn{display:flex;align-items:center;position:fixed;z-index:6;
    top:calc(14px + env(safe-area-inset-top));left:calc(14px + env(safe-area-inset-left));min-height:44px;padding:0 14px;
    border-radius:12px;background:var(--card);color:var(--dark);font-weight:700;font-size:.95rem;cursor:pointer;
    border:1.5px solid var(--accent);box-shadow:0 4px 14px rgba(0,0,0,.18)}
}
@media print{
  nav,.pager,.tools,.zoom,.show-btn,.tip{display:none!important}
  .layout-tabs section{display:block!important}
  .col{margin-left:0!important}
  section{break-inside:avoid-page;border:0}
  .big .scroll{max-height:none}
  body{background:#fff}
}
</style>
</head>
<body class="layout-{{LAYOUT}}">
{{RADIOS}}<input type="checkbox" class="menur" id="menu-hide" aria-label="Hide the menu">
<div class="wrap">
<nav aria-label="Sections"><div class="menu-top"><span class="menu-title">Sections</span><label for="menu-hide" class="hide-btn" title="Hide the menu">&#171; Hide</label></div>{{NAV}}</nav>
<label for="menu-hide" class="show-btn" title="Show the menu">&#9776; Menu</label>
<div class="col">
<header class="top">{{BRAND}}<h1>{{TITLE}}</h1>{{SUB}}</header>
<main>{{BODY}}</main>
{{FOOT}}
</div>
</div>
<div class="zoom" id="zoom"><button type="button" aria-label="Close">&#215;</button><img alt=""><div class="hint">Pinch to zoom. Tap X to close.</div></div>
<script>
// Everything below only adds extras. The tabs and menu work with plain HTML/CSS,
// so if scripts are blocked (for example an iPad quick preview) nothing breaks.
(function () {
  document.body.classList.add('js');

  // ---- Tabs extras: jump back to the top when a tab changes, and remember the tab in the address (#id).
  var radios = Array.prototype.slice.call(document.querySelectorAll('.tabr'));
  var start = location.hash.slice(1);
  radios.forEach(function (r) {
    if (start && r.id === 't-' + start) r.checked = true;
    r.addEventListener('change', function () {
      window.scrollTo(0, 0);
      if (history.replaceState) history.replaceState(null, '', '#' + r.id.slice(2));
    });
  });

  // ---- Tables: tap a heading to sort; filter box and Download CSV.
  var numRe = /^[+\-\u2212]?\s*\$?\s*[+\-\u2212]?[\d,]*\.?\d+\s*(%|R|x|pts)?$/i;
  function value(td) {
    var t = (td ? td.textContent : '').trim();
    if (numRe.test(t)) return {n: parseFloat(t.replace(/\u2212/g, '-').replace(/[^0-9.\-]/g, ''))};
    return {s: t.toLowerCase()};
  }
  function compare(a, b) {
    if ('n' in a && 'n' in b) return a.n - b.n;
    if ('n' in a) return -1;
    if ('n' in b) return 1;
    return a.s < b.s ? -1 : a.s > b.s ? 1 : 0;
  }
  Array.prototype.forEach.call(document.querySelectorAll('.tbl'), function (box) {
    var table = box.querySelector('table');
    var tbody = table.tBodies[0];
    var heads = Array.prototype.slice.call(table.tHead.rows[0].cells);
    var rows = Array.prototype.slice.call(tbody.rows);

    heads.forEach(function (th, col) {
      th.addEventListener('click', function () {
        var dir = th.classList.contains('asc') ? -1 : 1;
        heads.forEach(function (h) { h.classList.remove('asc', 'desc'); });
        th.classList.add(dir === 1 ? 'asc' : 'desc');
        rows.sort(function (r1, r2) { return dir * compare(value(r1.cells[col]), value(r2.cells[col])); });
        rows.forEach(function (r) { tbody.appendChild(r); });
      });
    });

    var tools = document.createElement('div');
    tools.className = 'tools';
    var count = document.createElement('span');
    count.className = 'count';
    if (box.classList.contains('big')) {
      var input = document.createElement('input');
      input.type = 'search';
      input.placeholder = 'Filter rows...';
      input.setAttribute('aria-label', 'Filter rows');
      input.addEventListener('input', function () {
        var q = input.value.trim().toLowerCase();
        var shown = 0;
        rows.forEach(function (r) {
          var hit = !q || r.textContent.toLowerCase().indexOf(q) !== -1;
          r.style.display = hit ? '' : 'none';
          if (hit) shown++;
        });
        count.textContent = shown + ' of ' + rows.length + ' rows';
      });
      tools.appendChild(input);
      count.textContent = rows.length + ' rows';
    }
    var dl = document.createElement('button');
    dl.type = 'button';
    dl.textContent = 'Download CSV';
    dl.addEventListener('click', function () {
      var all = [table.tHead.rows[0]].concat(rows);
      var csv = all.map(function (r) {
        return Array.prototype.map.call(r.cells, function (c) {
          return '"' + c.textContent.replace(/"/g, '""') + '"';
        }).join(',');
      }).join('\n');
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'}));
      a.download = (box.getAttribute('data-name') || 'table').replace(/[^\w\- ]+/g, '').trim() + '.csv';
      document.body.appendChild(a); a.click(); a.remove();
    });
    tools.appendChild(dl);
    tools.appendChild(count);
    box.insertBefore(tools, box.firstChild);
  });

  // ---- Drawn charts: tap or drag for exact numbers. Bar charts and tables that
  // share a link name are tied together both ways.
  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function fmtNum(v, d) {
    var s = Math.abs(v).toFixed(d.dec).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (v < 0 ? '-' : '') + d.pre + s + d.suf;
  }
  function showTip(chart, html, clientX, clientY) {
    var plot = chart.querySelector('.plot'), tip = chart.querySelector('.tip');
    var box = plot.getBoundingClientRect();
    tip.innerHTML = html;
    tip.style.display = 'block';
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var x = clientX - box.left - w / 2, y = clientY - box.top - h - 12;
    tip.style.left = Math.max(4, Math.min(x, box.width - w - 4)) + 'px';
    tip.style.top = (y < 4 ? clientY - box.top + 16 : y) + 'px';
  }
  function hideTips() { all('.tip').forEach(function (t) { t.style.display = 'none'; }); }

  // Line charts: a crosshair with every line's value at that date.
  all('.chart.line').forEach(function (chart) {
    var d = JSON.parse(chart.querySelector('.cdata').textContent);
    var svg = chart.querySelector('.plot svg'), xh = svg.querySelector('.xh'), dots = all('.dot', svg);
    function nearest(xs, x) {
      var lo = 0, hi = xs.length - 1;
      while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (xs[mid] < x) lo = mid; else hi = mid; }
      return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi;
    }
    function off() {
      xh.style.visibility = 'hidden';
      dots.forEach(function (c) { c.style.visibility = 'hidden'; });
      chart.querySelector('.tip').style.display = 'none';
    }
    function at(e) {
      var r = svg.getBoundingClientRect();
      var px = (e.clientX - r.left) / r.width * d.W;
      if (px < d.L || px > d.W - d.R) { off(); return; }
      var x = d.x0 + (px - d.L) / (d.W - d.L - d.R) * (d.x1 - d.x0);
      var rows = [];
      d.s.forEach(function (s, i) {
        var k = nearest(s.x, x), yv = s.y[k];
        dots[i].setAttribute('cx', d.L + (s.x[k] - d.x0) / (d.x1 - d.x0) * (d.W - d.L - d.R));
        dots[i].setAttribute('cy', d.T + (d.y1 - yv) / (d.y1 - d.y0) * (d.H - d.T - d.B));
        dots[i].style.visibility = 'visible';
        rows.push('<div><i style="background:' + s.c + '"></i>' + esc(s.n) + ': <b>' + fmtNum(yv, d) + '</b></div>');
      });
      xh.setAttribute('x1', px); xh.setAttribute('x2', px); xh.style.visibility = 'visible';
      var head = d.dates ? new Date(x * 86400000).toISOString().slice(0, 10) : x.toFixed(1);
      showTip(chart, '<div class="th">' + head + '</div>' + rows.join(''), e.clientX, r.top + r.height * 0.25);
    }
    svg.addEventListener('pointermove', at);
    svg.addEventListener('pointerdown', at);
    svg.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') off(); });
  });

  // Bar charts + linked tables.
  function clearSel() {
    all('.chart.focus').forEach(function (c) { c.classList.remove('focus'); });
    all('.bar.hl').forEach(function (b) { b.classList.remove('hl'); });
    all('tr.sel').forEach(function (r) { r.classList.remove('sel'); });
    hideTips();
  }
  function rowsFor(link, key) {
    return all('.tbl').filter(function (t) { return t.getAttribute('data-link') === link; })
      .reduce(function (acc, t) { return acc.concat(all('tr[data-key]', t)); }, [])
      .filter(function (tr) { return tr.getAttribute('data-key') === key; });
  }
  function barsFor(link, key) {
    return all('.chart.bars').filter(function (c) { return c.getAttribute('data-link') === link; })
      .reduce(function (acc, c) { return acc.concat(all('.bar', c)); }, [])
      .filter(function (b) { return b.getAttribute('data-key') === key; });
  }
  function light(bar) {
    var chart = bar.closest('.chart');
    chart.classList.add('focus');
    bar.classList.add('hl');
    var r = bar.getBoundingClientRect();
    showTip(chart, '<b>' + esc(bar.getAttribute('data-label')) + '</b>', r.left + r.width / 2, r.top);
  }
  all('.chart.bars .bar').forEach(function (bar) {
    bar.addEventListener('click', function (e) {
      e.stopPropagation();
      var was = bar.classList.contains('hl');
      clearSel();
      if (was) return;
      light(bar);
      var link = bar.closest('.chart').getAttribute('data-link');
      if (link) {
        var rows = rowsFor(link, bar.getAttribute('data-key'));
        rows.forEach(function (tr) { tr.classList.add('sel'); tr.style.display = ''; });
        if (rows[0]) rows[0].scrollIntoView({block: 'nearest', behavior: 'smooth'});
      }
    });
  });
  all('.tbl[data-link] tr[data-key]').forEach(function (tr) {
    tr.addEventListener('click', function (e) {
      e.stopPropagation();
      var was = tr.classList.contains('sel');
      clearSel();
      if (was) return;
      tr.classList.add('sel');
      var link = tr.closest('.tbl').getAttribute('data-link');
      var bars = barsFor(link, tr.getAttribute('data-key'));
      if (!bars.length) return;
      var chart = bars[0].closest('.chart');
      var r = chart.getBoundingClientRect();
      // Bring the chart into view first if it is off screen, then light the bar.
      if (r.top < 0 || r.bottom > window.innerHeight) {
        chart.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        setTimeout(function () { bars.forEach(light); }, 450);
      } else {
        bars.forEach(light);
      }
    });
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.chart') && !e.target.closest('tr[data-key]')) clearSel();
  });

  // ---- Pictures: tap to see full screen (pinch to zoom on iPad).
  var zoom = document.getElementById('zoom');
  var zimg = zoom.querySelector('img');
  Array.prototype.forEach.call(document.querySelectorAll('figure img'), function (img) {
    img.addEventListener('click', function () { zimg.src = img.src; zoom.classList.add('on'); });
  });
  zoom.querySelector('button').onclick = function () { zoom.classList.remove('on'); zimg.src = ''; };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') zoom.querySelector('button').onclick(); });
})();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- command line
# python html_report.py --version          prints the version
# python html_report.py --check file.html  checks a finished report

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--version":
        print(__version__)
    elif len(sys.argv) > 2 and sys.argv[1] == "--check":
        sys.exit(0 if check(sys.argv[2])[0] else 1)
    else:
        print(__doc__)
