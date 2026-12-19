"""HTMLReport: collects the pieces of a report, then writes one HTML file."""
import base64
import mimetypes
import re
from pathlib import Path

from ._version import __version__
from .charts import ChartsMixin
from .helpers import THEMES, _esc, _key_id, _slug

# The page skeleton, its look and its script, read once from the files next to this one.
_HERE = Path(__file__).resolve().parent
_PAGE = ((_HERE / "page.html").read_text(encoding="utf-8")
         .replace("{{STYLE}}", (_HERE / "page.css").read_text(encoding="utf-8").rstrip("\n"))
         .replace("{{SCRIPT}}", (_HERE / "page.js").read_text(encoding="utf-8").rstrip("\n")))


class HTMLReport(ChartsMixin):
    """Collects the pieces of a report, then writes one HTML file with save()."""

    def __init__(self, title, subtitle="", footer="", brand="", theme="ink-gold", layout="tabs"):
        if layout not in ("tabs", "scroll"):
            raise ValueError('layout must be "tabs" or "scroll"')
        self.title, self.subtitle, self.footer, self.brand = title, subtitle, footer, brand
        self.theme = THEMES[theme] if isinstance(theme, str) else theme
        self.layout = layout
        self.sections = []        # each one: {"title": str, "id": str, "blocks": [html strings]}
        self._charts = 0          # counts charts, to give each one its own ids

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
        body, pins = [], []
        for i, r in enumerate(rows[1:]):
            if keys and link:
                # Each cell is a jump link to the row's bar, so it works with no script.
                h = _key_id(link, keys[i])
                cells = "".join(f'<td><a class="rl" href="#b-{h}">{_esc(c)}</a></td>' for c in r)
                body.append(f'<tr id="r-{h}" data-key="{_esc(keys[i])}">{cells}</tr>')
                # The pop-up copy: hidden until its bar is tapped, then shown at the top of the table.
                first = f'<td><span class="ptag">Selected</span>{_esc(r[0])}</td>' if r else ""
                pins.append(f'<tr class="pin pin-{h}" data-pin="{_esc(keys[i])}">{first}' +
                            "".join(f"<td>{_esc(c)}</td>" for c in r[1:]) + "</tr>")
            else:
                body.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>")
        body = "".join(pins + body)
        label = name or (self.sections[-1]["title"] if self.sections else self.title)
        big = " big" if len(rows) - 1 > 8 else ""
        linked = f' data-link="{_esc(link)}"' if link else ""
        lk = f" lk-{_key_id(link, '')}" if link else ""
        self._add(f'<div class="tbl{big}{lk}" data-name="{_esc(label)}"{linked}><div class="scroll">'
                  f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></div>')

    def image(self, path, caption=None):
        """A picture, built into the file. Tap it to see it full screen."""
        p = Path(path).expanduser()
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        cap = f"<figcaption>{_esc(caption)}</figcaption>" if caption else ""
        alt = _esc(caption or p.stem)
        self._add(f'<figure><img src="data:{mime};base64,{data}" alt="{alt}" loading="lazy">{cap}</figure>')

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
