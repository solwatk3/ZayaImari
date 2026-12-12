# ZayaImari - Progress

_Last updated: 2026-12-12_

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

## 🔄 In Progress
- [ ] Commit and push the longs-only work (git commands in the last chat; CLAUDE.md left out)
- [ ] Waiting on the mentor's answer to the Drawdowns and market conditions report

## ⏭️ Next
- [ ] If the mentor agrees: test ONE trend-vs-chop filter the bot can measure before entry, fixed in advance, with pick-then-check (pick 2021-2024, check 2025-2026)
- [ ] Real MNQ data test of 12 Touch: on hold (Sol said no to Databento for now; other options: FirstRate Data, AMP Rithmic history)
- [ ] #11 from the improvement list: split `dashboard/server.py` and `index.html` into smaller files (big restructure, re-run all checks after)
- [ ] Update `backtest/market_days.py` with each year's early-close days
- [ ] Supply & Demand: review sample trades with mentor on TradingView
- [ ] Later: build the live paper-trading bot (`broker/`, `data_feed/`, `risk/`)
