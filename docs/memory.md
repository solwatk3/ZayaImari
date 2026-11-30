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

## Things to remember
- Code settings are meant to be changed in `backtest/settings.py`, never inside the strategy code
- Avoid overfitting: don't keep tweaking settings until past results look great
- First backtest was break-even. Next step is checking whether the bot reads setups the way a human trader would, before changing any settings
- If Alpaca gives a "subscription does not permit" error, set `DATA_FEED = "iex"` in settings
