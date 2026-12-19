"""The two drawn chart pieces, line_chart and bar_chart. They are drawn here in
Python as SVG, so they show even where scripts are blocked; page.js adds the
smoother tap and drag versions when scripts can run."""
import bisect
import json
import math
from datetime import datetime, timezone

from .helpers import CHART_W, SERIES_COLORS, _box_w, _esc, _key_id, _legend, _num, _ticks, _to_x


class ChartsMixin:
    """Chart methods for HTMLReport (kept in their own file because they are long)."""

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
        # Tap-a-year boxes: one invisible jump link per year (or per tenth of the chart).
        # Tapping it shows a line at the end of that year and every line's value there.
        self._charts += 1
        cid = f"c{self._charts}"
        if dates:
            ya = datetime.fromtimestamp(x0 * 86400, tz=timezone.utc).year
            yb = datetime.fromtimestamp(x1 * 86400, tz=timezone.utc).year
            bins = []
            for yr in range(ya, yb + 1):
                a = max(datetime(yr, 1, 1, tzinfo=timezone.utc).timestamp() / 86400, x0)
                b = min(datetime(yr + 1, 1, 1, tzinfo=timezone.utc).timestamp() / 86400, x1)
                bins.append((a, b, f"End of {yr}" if b < x1 else f"{yr} (latest)"))
        else:
            step = (x1 - x0) / 10
            bins = [(x0 + k * step, x0 + (k + 1) * step, f"At {x0 + (k + 1) * step:g}") for k in range(10)]
        for k, (a, b, head) in enumerate(bins):
            sid = f"{cid}-y{k}"
            vals = []
            for ln in lines:
                idx = bisect.bisect_right(ln["x"], b) - 1
                if idx >= 0:
                    vals.append((ln, ln["x"][idx], ln["y"][idx]))
            if not vals:
                continue
            xe = sx(b)
            texts = [head] + [f'{ln["n"]}: {_num(yv, y_prefix, y_suffix, decimals)}' for ln, _, yv in vals]
            bw_ = max(_box_w(t) for t in texts) + 34
            bh_ = 22 * len(texts) + 10
            bx = xe + 10 if xe + 10 + bw_ < W - R else max(L, xe - 10 - bw_)
            by = T + 6
            parts = [f'<line class="sxh" x1="{xe:.1f}" x2="{xe:.1f}" y1="{T}" y2="{H - B}"/>']
            parts += [f'<circle class="sdot" r="4.5" fill="{ln["c"]}" cx="{sx(xv):.1f}" cy="{sy(yv):.1f}"/>' for ln, xv, yv in vals]
            parts.append(f'<rect class="sbox" x="{bx:.1f}" y="{by}" width="{bw_:.1f}" height="{bh_}" rx="8"/>')
            parts.append(f'<text class="shead" x="{bx + 12:.1f}" y="{by + 22}">{_esc(head)}</text>')
            for n_, (ln, _, yv) in enumerate(vals):
                yy = by + 22 * (n_ + 2)
                parts.append(f'<rect x="{bx + 12:.1f}" y="{yy - 10}" width="10" height="10" rx="2" fill="{ln["c"]}"/>'
                             f'<text class="sval" x="{bx + 28:.1f}" y="{yy}">{_esc(texts[n_ + 1])}</text>')
            g.append(f'<g class="snap" id="{sid}"><a href="#{sid}"><rect class="hit" x="{sx(a):.1f}" y="{T}" '
                     f'width="{max(sx(b) - sx(a), 1):.1f}" height="{H - T - B}"/></a><g class="sv">{"".join(parts)}</g></g>')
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
        self._charts += 1
        cid = f"c{self._charts}"
        labels, rules, anchors = [], [], []
        for i, sr in enumerate(ser):
            for j, v in enumerate(sr["v"]):
                x = L + j * band + (band - group) / 2 + i * bw
                top, bot = sy(max(v, 0)), sy(min(v, 0))
                fill = colors[j] if (one and colors) else sr["c"]
                key = cats[j] if one else f'{sr["n"]}|{cats[j]}'
                label = f'{cats[j]}: {_num(v, y_prefix, y_suffix, decimals)}' if one else \
                        f'{sr["n"]}, {cats[j]}: {_num(v, y_prefix, y_suffix, decimals)}'
                # Each bar is a jump link. Linked: it jumps to its table row. Not linked: it jumps
                # to its own anchor. Anchors sit at the TOP of the chart, so a jump shows the
                # whole chart instead of cutting it off at the bar.
                if link:
                    h = _key_id(link, key)
                    bid = f"b-{h}"
                    # Linked: also pop the row's copy up at the top of the table and tint the row itself.
                    rules.append(f"#{bid}:target~.tbl tr.pin-{h}{{display:table-row}}"
                                 f"#{bid}:target~.tbl #r-{h} td{{background:#FFF3CC!important}}")
                else:
                    bid = f"{cid}-b{i}-{j}"
                href = f"#{bid}"
                anchors.append(f'<span class="anc anc-{cid}" id="{bid}"></span>')
                rules.append(f"#{bid}:target~.chart .bg-{bid} .bar{{opacity:1;stroke:#111;stroke-width:2.5}}"
                             f"#{bid}:target~.chart .vl-{bid}{{display:inline}}")
                g.append(f'<g class="bg bg-{bid}"><a href="{href}"><rect class="bar" x="{x + 1:.1f}" y="{top:.1f}" '
                         f'width="{max(bw - 2, 1):.1f}" height="{max(bot - top, 0.5):.1f}" rx="2" fill="{fill}" '
                         f'data-key="{_esc(key)}" data-label="{_esc(label)}"><title>{_esc(label)}</title></rect></a></g>')
                # Value label, shown when this bar (or its row) is tapped. Drawn after all bars so it sits on top.
                tw = _box_w(label) + 20
                lx = min(max(x + bw / 2, L + tw / 2), W - R - tw / 2)
                ly = top - 10 if v >= 0 else bot + 26
                ly = min(max(ly, T + 22), H - B - 4)
                labels.append(f'<g class="vl vl-{bid}"><rect x="{lx - tw / 2:.1f}" y="{ly - 18:.1f}" width="{tw:.1f}" '
                              f'height="26" rx="7"/><text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle">{_esc(label)}</text></g>')
        g.append(f'<line class="zero" x1="{L}" x2="{W - R}" y1="{sy(0):.1f}" y2="{sy(0):.1f}"/>')
        if y_label:
            g.append(f'<text class="ylab" transform="translate(14 {(T + H - B) / 2:.0f}) rotate(-90)" text-anchor="middle">{_esc(y_label)}</text>')
        g.extend(labels)
        rules.append(f".anc-{cid}:target~.chart.{cid} .bar{{opacity:.22}}")
        style = f"<style>{''.join(rules)}</style>"
        legend = "" if one else _legend([(sr["n"], sr["c"], "bar", False, 1) for sr in ser])
        # Anchors go BEFORE the chart (not inside it) so the table that follows can react to them too.
        self._add(style + "".join(anchors) + self._chart_html(f"bars {cid}", title, legend, W, H, "".join(g), note, link=link))

    def _chart_html(self, kind, title, legend, W, H, svg_body, note, js=None, link=None, anchors=""):
        """Wraps a drawn chart: title, color key, the drawing, a tip box and an optional note."""
        t = f'<div class="ctitle">{_esc(title)}</div>' if title else ""
        n = f'<p class="note">{_esc(note)}</p>' if note else ""
        data = f'<script type="application/json" class="cdata">{js}</script>' if js else ""
        linked = f' data-link="{_esc(link)}"' if link else ""
        lk = f" lk-{_key_id(link, '')}" if link else ""
        label = _esc(title or "chart")
        return (f'<div class="chart {kind}{lk}"{linked}>{anchors}{t}{legend}<div class="plot">'
                f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{label}">{svg_body}</svg>'
                f'<div class="tip" role="status"></div></div>{n}{data}</div>')
