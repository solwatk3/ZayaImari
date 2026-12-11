# ZayaImari - Notes for Claude

Read this file, `docs/progress.md`, and the latest entry in `docs/session-log.md` before starting work.

## What this project is
A Python trading bot that finds and trades a 5-minute supply-and-demand day trading setup on its own. Testing on Alpaca (QQQ/SPY) first, then moving to AMP Futures (NQ/ES).

## Tech setup
- Language: Python 3.15 (managed with **uv**)
- Add an add-on: `uv add package-name`
- Run the backtest: `cd backtest` then `uv run python backtest.py` (supply and demand) or `uv run python ema_backtest.py` (EMA crossing)
- Set up on a new computer: `uv sync`
- Open the dashboard: Spotlight > Zaya, or `.venv/bin/python dashboard/server.py`
- Rebuild the Spotlight app after editing the launcher: `osacompile -o ~/Applications/Zaya.app ~/Claude_Projects/ZayaImari/zaya-launcher.applescript`
- Alpaca PAPER keys live in `.env` in this folder (never committed to GitHub)
- Terminal shortcut: `zaya` jumps here and turns on `.venv`

## Folder map
- `backtest/` - the working strategy and backtester (the real code lives here for now)
  - `settings.py` - every number the bot uses; change settings here, not in the strategy
  - `strategy.py` - the 4-step setup rules (trend, break of structure, zone tap, entry)
  - `backtest.py` - replays past data and reports results to `results/`
  - `data_loader.py` - downloads and caches price data from Alpaca (5-min by default; the EMA test asks for 1-min)
  - EMA entry: `ENTRY_MODE` in `ema_settings.py` = crossover (original), retest_touch or retest_rejection, with `RETEST_WINDOW_CANDLES`; retest logic is `retest_step()` in `ema_backtest.py`; trades record `cross_time` (the crossover that started them)
  - `ema_settings.py`, `ema_strategy.py`, `ema_backtest.py` - Strategy 2: mentor's EMA crossing, Version 1 (1-min, MNQ). Results go to `results/ema_trades_MNQ.csv` and `results/ema_daily_MNQ.csv`
- `dashboard/` - the Zaya dashboard (local web page to view results, edit settings, run the backtest, save to GitHub)
  - `server.py` - tiny local server (Python built-ins + pandas), http://127.0.0.1:4848 only
  - `index.html` - the page (BookedUp colors). Charts use Chart.js saved in `vendor/`
  - `run-history.jsonl` - every backtest run from the dashboard, with settings used, what changed and the written analysis (overfitting guard)
  - `run-archive/<strategy>/<run id>/` (gitignored) - each run's trade files, so History can package or delete any run; last 50 per strategy kept
  - `packages.json` (gitignored) - every mentor package made and which run it came from
  - `variations-sd.json` / `variations-ema.json` - named sets of settings (variations) per strategy, picked from the Variation menu on the Settings tab. Saving settings also updates the active variation. Variations change settings only; new rules need code
  - Rename (next to the Variation menu) renames a variation and its past runs in History. Rename this strategy (Strategy menu) saves a display name in `strategy-names.json`; code, settings files and the mentor-packages folder keep their original names
  - Variations are organized in groups (saved in `variations-<strategy>.json` as `groups`, `groupOrder`, `archived`). The Variation menu shows group headings; Browse (next to it) searches, shows what makes each variation different, and can Use, Rename, Move (to a group or a new group), Rename group and Archive. Run several can tick a whole group. Browse also has + New group (empty groups allowed, Delete group when empty), a Sort menu (group order, newest/oldest by creation date, most profitable, best profit factor, smallest drawdown, name) using each variation's latest run in History, and a Keep groups switch. Creation dates are saved as `created`
  - Settings tab: Key settings card at the top shows pinned settings (star any setting to pin or unpin; saved per strategy in `dashboard/pins.json`, defaults in DEFAULT_PINS in server.py). All settings below are grouped by section, strategy levers first, with each closed section showing its values. Find a setting searches every setting. Edited rows get a gold edge until saved. Delete a variation is in Browse
  - Compare tab - puts 2 to 6 saved runs (any strategy or variation) side by side, using `run-archive/`. Runs can also be ticked on the History tab (Compare selected)
  - Run backtest box has test dates (Take trades from / Up to). All data is still loaded so indicators match; only trades are limited to the dates (`backtest/test_window.py`, set by the dashboard with ZAYA_TEST_START / ZAYA_TEST_END)
  - Run several button runs several variations (any strategy) one after another on the same dates, shows a checklist confirming each run and its dates, then Compare these. Active variations are put back at the end
  - Package this comparison button writes `mentor-packages/Comparisons/<date> <name>/`: PDF (summary with test dates, side-by-side table, profit-over-time chart, up to 6 same-date trade charts with every run side by side on the same time span, settings that differ), data/ CSVs, and a .zip
  - Compare also shows longs vs shorts, risk (largest loss, losing streak, typical stop and risk), small accounts ($1k/$2.5k/$5k replayed, wiped out under $100), net at $0.95 commission per side, and year by year. EMA runs save `results/ema_skipped_<label>.json` (signals skipped) for the Signals skipped row
  - Package this comparison has a Mentor report box (on by default): adds a Summary for review page with a verdict and checks (made money, held up after the split date, $5k start OK, OK at $0.95, not relying on one year)
  - Run several has a Pick-then-check switch: splits each run at a date (default 2024-12-31) and marks each variation Held up (made money in both periods). Trades close the same day, so a split equals two separate runs
  - Automatic checks: `backtest/checks.py` re-runs known results (baseline -$1,079.38 etc.) in memory with its own settings, plus looks for extra trade files in results/. Run checks button in the Run dialogs; last result in `results/checks-last.json`
  - Run dialogs also show Saved data health (newest file per symbol and candle size, days with missing candles, early-close days). On early-close (half) days candles after 12:00 PM CT are removed when data loads, and both backtests trade only until the real close (time settings later than 12:00 move 3 hours earlier: EMA entries stop 11:30, close 11:55); the list is in `backtest/market_days.py` (update it each year)
  - Stop button stops a running backtest, batch or checks (never git saves); batches show a time estimate. History has filters (search, variation, test dates, made money only). Browse and Run several show how many variations of a group were tried on the same dates (warning over 5)
  - `stars.json` / `stars-ema.json` - trades starred for mentor review; export goes to `docs/mentor-review.md` / `docs/mentor-review-ema.md`
  - Make mentor package button writes `mentor-packages/<strategy folder>/<date> <name>/` (gitignored): <date> <name>.pdf (fpdf2), images/, data/, and <date> <name>.zip, all in the same folder
- `bot/` - empty placeholder folders for the live bot (`broker`, `data_feed`, `risk`, `strategies`, `bot_logging`, `tests`)
- `docs/` - `progress.md`, `session-log.md`, and `memory.md` (decisions)

## Rules for this project
- Explain things in plain English
- Surgical edits only - change the minimum needed, never rewrite working code
- Comment every function and non-obvious line (ASCII only, no em dashes)
- Ask before installing anything, deleting anything, or pushing to GitHub
- Give a commit message AND a commit description when work is ready to save
- Do not tune settings over and over to make backtests look good (overfitting)
- Nothing for this project goes on Sol's work laptop
