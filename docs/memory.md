# ZayaImari - Decisions and Context

Record important decisions here, with the reason, so future sessions don't redo or undo them.

## Decisions
- Strategy comes from a YouTube video on 5-minute supply-and-demand day trading (trend, break of structure, zone tap, entry)
- Test on Alpaca paper with QQQ/SPY as stand-ins, then move to AMP Futures for NQ/ES
- Trading window 8:30-11:30 AM Central. A+ setups only (toggle in settings). Conservative entry.
- Bot places trades fully on its own. Runs in the cloud eventually, with an option to run locally for testing.
- 30% total-loss shutoff, adjustable in settings
- 2026-11-29: Moved off GitHub Codespaces (on work laptop) to personal Mac - nothing for this project on the work laptop
- 2026-11-29: Keys stored in `.env` via python-dotenv - works locally now and on a cloud server later
- 2026-11-29: Using uv instead of venv/pip - faster, and `uv.lock` records exact versions so the mentor and the cloud server get the same setup

- 2026-12-07: Mentor's EMA crossing strategy (Version 1) built as a SECOND strategy in ZayaImari (not in nia-imari), next to supply and demand, so the dashboard can compare them. Port the winner to Nia Imara later with the partner.
- 2026-12-07: EMA test runs on QQQ 1-minute data scaled to MNQ size (x 41, rounded to 0.25 ticks) because Alpaca has no futures data. Signals are close; dollar results are rough until real MNQ data is used (Databento or an AMP/NinjaTrader export).
- 2026-12-07: EMA rules are exactly the mentor's written answers (8:30-2:30 entries, 2:55 close, prev close at/below 9 EMA then close above, 9>21>50 + VWAP, swing 2-each-side stop minus 1 pt, BE at 1R, lock 1R at 2R, trail 1R, $0.62/side + 1 tick slippage, no loss limit or max stop yet). Our own choices where the mentor was silent: EMAs run on regular-hours candles only and carry over day to day; VWAP resets at 8:30; a cross from yesterday's last candle does not count; the latest swing can be from an earlier day.

## Things to remember
- Code settings are meant to be changed in `backtest/settings.py`, never inside the strategy code
- Avoid overfitting: don't keep tweaking settings until past results look great
- First backtest was break-even. Next step is checking whether the bot reads setups the way a human trader would, before changing any settings
- If Alpaca gives a "subscription does not permit" error, set `DATA_FEED = "iex"` in settings
