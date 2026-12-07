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

## 🔄 In Progress
- [ ] EMA Cross Version 1: built and tested on stand-in data; needs its first real run on the Mac (downloads 1-minute QQQ data the first time)

## ⏭️ Next
- [ ] Run EMA Cross from the dashboard, review results with mentor, pick a daily loss limit and max stop distance
- [ ] Get real MNQ 1-minute data (Databento or AMP/NinjaTrader export) and re-run EMA Cross
- [ ] Pull 5-10 sample trades (winners and losers) and check them on TradingView with mentor: does the bot see the same setups she would?
- [ ] Based on that review, fix how the bot reads zones / break of structure if needed
- [ ] Then a few targeted tests (for example: first hour only, trade with the bigger trend only)
- [ ] Later: build the live paper-trading bot (`broker/`, `data_feed/`, `risk/`)
