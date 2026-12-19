"""Shared bits: color sets, chart colors and small helpers for numbers, text and ids."""
import hashlib
import html
import math
import re
from datetime import date, datetime, timezone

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


def _key_id(link, key):
    """A short id shared by a linked bar and its table row (same link + key = same id)."""
    return hashlib.md5(f"{link}|{key}".encode("utf-8")).hexdigest()[:8]


def _box_w(text, size=13):
    """Rough width in drawing units of a line of chart text."""
    return len(str(text)) * size * 0.56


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
