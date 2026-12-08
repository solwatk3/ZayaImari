# ZayaImari - Progress

_Last updated: 2026-12-07_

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

## 🔄 In Progress
- [ ] Commit today's work: first fix the stray "BBB" in Supply & Demand SYMBOLS (`backtest/settings.py`), then commit and push

## ⏭️ Next
- [ ] Apply the mentor's adjustments to the EMA Cross strategy (she is sending them next session); re-run and compare in History
- [ ] Pick a daily loss limit and max stop distance (MAX_STOP_POINTS) with the mentor, using the stop-distance and daily results from the EMA package
- [ ] Get real MNQ 1-minute data (Databento or AMP/NinjaTrader export) and re-run EMA Cross
- [ ] Supply & Demand: review sample trades with mentor on TradingView; fix how the bot reads zones / break of structure if needed (note: no trades ever start at 8-9 AM)
- [ ] Later: build the live paper-trading bot (`broker/`, `data_feed/`, `risk/`)
