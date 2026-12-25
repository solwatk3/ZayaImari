# ZayaImari - Progress

_Last updated: 2026-12-19_

## ✅ Done
- [x] Strategy rules coded (`backtest/strategy.py`): trend, break of structure, zone tap, conservative entry
- [x] Backtester built (`backtest/backtest.py`) with all settings in `backtest/settings.py`
- [x] Risk rules: 1% per trade, 1 trade per day, 30% total-loss shutoff, stops and 1R/2R targets
- [x] Moved project from Codespaces to Mac (`~/Claude_Projects/ZayaImari`)
- [x] Alpaca keys now load from `.env` (python-dotenv)
- [x] Switched from venv/pip to uv (`pyproject.toml` + `uv.lock`)
- [x] First full backtest run (2021 to Nov 2026, QQQ and SPY)
- [x] Tidied folders: placeholders grouped in `bot/`, progress and log moved to `docs/`, VS Code hides clutter
- [x] All changes committed and pushed to GitHub (2026-11-29)
- [x] Built the Zaya dashboard (`dashboard/`): results + charts, trades with mentor stars, settings form, run backtest, run history, save to GitHub (2026-12-07)
- [x] Trade candle charts (click a trade) and simpler Results charts; `backtest.py` saves zones and targets per trade (2026-12-07)
- [x] EMA Cross Version 1 built from the mentor's written rules (`ema_settings.py`, `ema_strategy.py`, `ema_backtest.py`), QQQ 1-min scaled to MNQ; first real run done on the Mac (2026-12-07)
- [x] Dashboard strategy picker, EMA trade chart (EMAs, VWAP, swing, moving stop) (2026-12-07)
- [x] "What the results say" written analysis after every run: verdict banner, top 3 takeaways, all findings, saved in History (2026-12-07)
- [x] Mentor packages: named, dated, per-strategy folders; matching PDF + zip + images + CSVs; starred trades + 10 sample trades (fpdf2 added) (2026-12-07)
- [x] History tab: package or delete any run; each run's trades saved in `dashboard/run-archive/` (2026-12-07)
- [x] Dashboard polish: collapsible Results and Settings boxes, Cmd+Enter shortcut, accessible tab bar (2026-12-07)
- [x] First EMA Cross mentor packages made (2026-12-07)
- [x] Mentor exit tests, max stop caps, EMA 9 retest (6/12 candles, touch/rejection): built, run, reported (2026-12-08 to 12-11)
- [x] Dashboard: variations + groups + Browse, Compare tab (up to 6 runs), comparison packages with same-date charts, test dates, Run several, Settings redesign with pins (2026-12-08 to 12-11)
- [x] Dashboard: automatic checks (`backtest/checks.py`), pick-then-check, mentor report page, small-account and cost checks, History filters, Stop button, data health line, overfitting counter (2026-12-11)
- [x] Half days fixed: after-hours candles removed, trades only until the real close (option C, mentor approved) (`backtest/market_days.py`) (2026-12-11)
- [x] Longs-only setting (TRADE_DIRECTION) + Direction tests variations (2026-12-11)
- [x] Mentor reports: half-day correction, Retest 12 longs vs shorts + data checks, Drawdowns and market conditions (2026-12-11)
- [x] Longs-only work committed and pushed (2026-12-12)
- [x] Trend vs chop filter proposal sent; mentor approved EMA slope, ADX and Choppiness definitions (2026-12-12 to 12-13)
- [x] REGIME_FILTER setting built into the EMA backtest (off / ema_slope / adx / chop), dashboard dropdown + help text, Chop filter tests (Dec 13) variation group, 2 new automatic checks (8 of 8 pass) (2026-12-13)
- [x] Filter results report: only EMA slope passed on both strategies (12 Touch +$5,922.00, 12 Rejection +$8,055.50); ADX failed both; Choppiness passed 12 Rejection only (no better than random) (2026-12-13)
- [x] Filter work and Settings Description toggle committed and pushed (2026-12-13)
- [x] Mentor chose 12 Rejection + EMA slope as the focus; report on its weaknesses (missed winners, 2021, sideways trades) and position sizing (1/2/3 contracts, step-up, risk 1%/2%, minimum balances vs the 30% shutoff) (2026-12-14)
- [x] MIDDAY_RULE setting built into the EMA backtest (off / skip / stricter_slope / with_day), dashboard dropdown + help text, Midday tests (Dec 15) group, 2 new automatic checks (10 of 10 pass) (2026-12-15)
- [x] Report: midday filter (1A/1B/1C all pass; 1A skip 10-12 strongest: max DD $2,610 -> $1,742) and drawdown pauses A/B at 10/15/20% (1 contract: 15% A, 10% B, 15% B pass; step-up fails all) (2026-12-15)
- [x] Return % added next to R (2026-12-18): Compare shows Total return (% of start) and a Year by year return % section (year profit / balance at start of that year); variation rows show net with %; `report_kit.summary_stats` adds `returnPct` and `pct<year>` (start_balance=10000), checked by `recount_summary`

- [x] Every mentor package now includes a one-file HTML report (`<name>.html`, works on iPad, in the zip): report kit packages, the dashboard's Make package, and Compare packages (Dec 19)
- [x] Shared HTML builder `backtest/html_report/` v1.5.0 (copy of `_shared/html-report/html_report/`): tabs, collapsible left menu, Full summary, drawn tappable charts, bar charts linked to tables (row pops up under the chart), works in iPad previews with scripts off. Report kit: `rep.line_chart`, `rep.bar_chart`, `rk.series_colors` (Dec 19)
- [x] Nia 2.0 steps 1-2 (Dec 19): coded as new files `backtest/nia_settings.py`, `nia_strategy.py`, `nia_handcheck.py` (EMA Cross untouched). Hand-check (Mar-May 2016 and Mar-May 2024, days picked by a fixed rule) in `backtest/results/nia-handcheck/` (charts + step-by-step log); both trades checked by hand against raw candles, every number matches. Found before the full run: the chop rule as written marks 76.5% of 8:35-11:25 as chop (every year 71-82%), only 2 trades in 6 months, so the 150-trade bar looks out of reach. J chose v1.1: chop replaced by the Dec 13 5-minute EMA slope filter (0.83, Option A); 150-trade bar kept (Sol). Draft `docs/nia-2-rulebook-v1.1.md`; report for J: `mentor-packages/Nia 2.0/2026-12-18 Hand-check and v1.1 proposal/` (8 pages, checks 11 of 11, market data only). v1.1 signed by Sol and J (Dec 18)
- [x] Nia 2.0 v1.1 slope filter coded and hand-checked (slope rebuilt independently, matched to 4 decimals); Nia added to the dashboard as a strategy (`nia_backtest.py`, variations group "Nia 2.0 v1.1 full run (Dec 18)"); the one 2016-2026 run recorded in History (Test A 20261219-024616, Test B 20261219-024629). FAILED the pass bar 2 of 4: Test A 180 trades, +9.91R, +0.055R/trade (needed +0.20R), 6 of 11 years up (needed 7), max DD 9.4R; 62% of trades closed at 11:30; Test B worse (+6.02R). Report: `mentor-packages/Nia 2.0/2026-12-18 Nia 2.0 v1.1 full test 2016-2026/` (14 pages, checks 68 of 68). Per the rulebook: no tuning (2026-12-18)
- [x] #11 Split `dashboard/server.py` (16 topic files in `dashboard/parts/`) and `index.html` (`web/app.css` + 12 files in `web/js/`). Code moved, not changed: parts joined back = old files byte for byte; all 15 read-only dashboard answers identical before and after; all 6 tabs show the same text (Dec 19)
- [x] Launcher now stops the old server on port 4848 and starts a new one, so Zaya always opens with the newest code. If a job is running (backtest, batch, checks, GitHub save) it asks first. Server commands tested on a copy, then the rebuilt app passed all 4 tests on the Mac (2026-12-24)
- [x] Playbook cleanup: old zip notes fixed in the project notes, and old folder paths in 3 Dec 11 report scripts now find the project by themselves (same answers before and after; no PDF, image or CSV changed) (2026-12-24)

## 🔄 In Progress
- [x] Midday work committed and pushed (2026-12-15)
- [x] Scaling in built into the bot (SCALE_IN_STOP / SCALE_IN_EXIT, off by default) and tested: all 6 versions made less than 1 contract and none passed (report 2026-12-15 Scaling into winners)
- [x] QQQ 5-min data for 2016-2020 downloaded; early closes 2016-2020 added to market_days.py (checked against the candles) (2026-12-15)
- [ ] Commit and push the scaling-in work and doc updates (CLAUDE.md left out)
- [x] Ladder approved and tested; report 2026-12-16 Step-up, midday filter and drawdown ladder: step-up + 1A best (3 of 4 targets), ladder cut profit far more than drawdown (alone $4,986; with 1A $7,393) (2026-12-16)
- [x] Candid assessment sent to the mentor; breakdown report 2026-12-16 Losing months, 2021 and 2023 breakdown (analysis only, in R and $) (2026-12-16)
- [x] Mentor approved the 2016-2020 criteria; ran 2016-2020 once, rules unchanged (report 2026-12-18 Untested years 2016-2020): FAILED criteria 1 and 3 (original -37.6R, PF 0.88, 1 of 5 years up; 1A -41.0R), criterion 2 barely passed (max DD 46.3R vs 44.4R). Before costs the original made +21.3R; over all 11 years both end near 0R after costs (2026-12-18)
- [x] Dashboard back-fill: all 33 EMA Cross variations re-run through the dashboard's own run code (window 2021-01-01 to 2026-11-30; 2016-2020 for the two new untested-years variations), all in History/Compare and packageable, tagged back-filled (not counted as tweaks). New Reports tab lists all 19 mentor reports with headlines (dashboard/reports.json). New DATA_END_DATE setting picks a saved data file (2026-12-10, or 2020-12-31 for 2016-2020). Numbers match the reports; checks 11 of 11 (2026-12-18)
- [x] Dashboard readability (2026-12-18): green only = profit, red only = loss (no more teal/brick series colors); History = one slim row per run, click to open details, quick compare (a run opened below moves up under the open one and goes back when closed), refresh keeps the open tab; Reports = cards by month with collapsible months, search and date filters (day, week, range); trade pop-up chart restyled (name tags on each line, labeled levels, in-trade shading); new `backtest/sample_chart.py` draws every future report's sample trade charts the same way (navy buy / red sell arrows outside the candle); bug fixed: trade pop-up for 2016-2020 runs showed no candles (server now picks the data file covering the trade date, 5-minute bars when no 1-minute data exists)
- [ ] Waiting on the mentor: direction after the failed validation (rework the core entry around costs vs stop size, a different core design, or both). No rule changes until then
- [ ] Mentor is writing a measurable top-down framework (candlesticks, market structure, price action)

## ⏭️ Next
- [ ] Later step 3 ideas (need approval first): shorts only with a higher-timeframe downtrend (with her top-down rules), early exit for stalled trades
- [ ] Real MNQ data validation of the changes that pass (mentor wants it once improvements are found)
- [ ] If a sizing approach is chosen: build it into the bot as a setting (with a contract cap and any peak-based limit)
- [ ] Turn the mentor's top-down framework into rules and test it the same way (one filter at a time, pass rule set first)
- [ ] Real MNQ data test of 12 Touch: on hold (Sol said no to Databento for now; other options: FirstRate Data, AMP Rithmic history)
- [ ] Update `backtest/market_days.py` with each year's early-close days
- [ ] Supply & Demand: review sample trades with mentor on TradingView
- [ ] Later: build the live paper-trading bot (`broker/`, `data_feed/`, `risk/`)
