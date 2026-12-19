"""html_report - builds ONE self-contained HTML report file.

The finished file has everything inside it (styles, script, pictures), so it
opens by double-click (or tap) on a Mac, PC, iPad or phone, with no internet
and nothing to install. Same idea as a StepTrail HTML guide.

Master copy: Claude_Projects/_shared/html-report/html_report/  (this folder)
Projects get their own COPY of this folder (newproj does it for new projects).
If you improve it, change the master and bump __version__ in _version.py.

What is in this folder:
    __init__.py  - this how-to, and what "from html_report import ..." gives you
    report.py    - HTMLReport: the pieces (section, text, table, image ...) and saving
    charts.py    - line_chart and bar_chart (drawn in the page, tappable)
    helpers.py   - colors (THEMES, SERIES_COLORS) and small number/text helpers
    check.py     - check(): tests a finished report file
    page.html    - the page skeleton; page.css - its look; page.js - its tap extras
    __main__.py  - command line: python3 -m html_report --version | --check file.html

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
section. line_chart and bar_chart are drawn by this file (no picture needed).
Taps work even where scripts are blocked (iPad previews): they use jump links.
Tap a bar for its value; tap a line chart to see every line at the end of that
year. When scripts run (Safari, Chrome) the smoother versions take over. A bar_chart and a table with the same link= name are tied
together: tap a row to light up its bar; tap a bar and its row pops up at
the top of the table (right under the chart), so you never lose the chart.
Put the bar_chart BEFORE its table in the same section.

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

from ._version import __version__
from .check import check
from .helpers import SERIES_COLORS, THEMES
from .report import HTMLReport

__all__ = ["HTMLReport", "check", "SERIES_COLORS", "THEMES", "__version__"]
