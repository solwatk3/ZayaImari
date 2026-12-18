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

- 2026-12-08: Mentor exit test: a 2R take-profit (no trailing) beat the original exits. Baseline for later tests = crossover + 2R target, 5-min.
- 2026-12-10: Max stop caps (25/50/75/100 pts) all made results worse in 2025-26. Not used.
- 2026-12-11: Retest touch = 9 EMA only (mentor confirmed; her later "9 or 21" wording kept for a possible future test). One trade per crossover; exits unchanged.
- 2026-12-11: Half days = option C (mentor approved): candles after 12:00 PM CT removed, entries stop 11:30, trades close 11:55. List in `backtest/market_days.py`.
- 2026-12-11: TRADE_DIRECTION setting added (both / long). Longs only hurt 12 Touch, helped 12 Rejection slightly.
- 2026-12-11: `backtest/checks.py` holds known results (baseline -1,524.50 on 2,875 trades). If a code change makes a check fail, find out why before trusting new results.
- 2026-12-12: Sol said no to a Databento account for now; real MNQ data test on hold.
- 2026-12-13: Trend vs chop filter (REGIME_FILTER) values are LOCKED: ADX 25, CHOP 61.8, EMA_SLOPE_MIN 0.83 (median rule), 14-candle periods, 12-candle slope. Do not tune them; a new value means a new pre-registered test.
- 2026-12-13: Filter results: EMA slope passed on both 12 Touch and 12 Rejection; ADX and Choppiness did not find chop. The filter runs inside the backtest because skipping a trade lets the bot take later setups (removed + new trades both counted).
- 2026-12-14: Mentor's focus is 12 Rejection + EMA slope. $10,000 stays the testing benchmark (her real starting capital is not decided).
- 2026-12-14: The 30% shutoff is measured from the STARTING balance (backtest.py), so it does not protect profits. Fixed 2+ contracts need $15,000+ to start. Sizing results scale exactly with contracts (costs are per contract).
- 2026-12-14: Sol set real MNQ data aside until the strategy is as profitable and consistent as we can make it.
- 2026-12-15: MIDDAY_SLOPE_MIN 1.25 and the 10:00-12:00 window are LOCKED as approved. The midday weakness was found on these same years, so MNQ validation is the honest check.
- 2026-12-15: Mentor priorities: consistency and capital protection first (weak 2021 and 2023), 1 contract as the main baseline, more profit from better decisions, not more risk. $5,000/month pre-tax is a later milestone.
- 2026-12-15: Scaling in (contract 2 at +1R) tested and set aside pending mentor: it lost money in every version. Settings stay in the bot, off.
- 2026-12-15: 2016-2020 QQQ data is the only untested history we have. Use it ONCE, with pass criteria agreed in advance, and do not tune anything on it afterward.
- 2026-12-16: Drawdown ladder (approved definition) tested and suggested to set aside: it cut profit far more than drawdown. Lead configuration: step-up + 1A. Lesson: this strategy's drops are usually followed by rebounds, so rules that shrink or pause after drops tend to miss the recovery.
- 2026-12-16: Judge results in R (profit / dollars risked), not only dollars: MNQ price rose, so dollar results flatter recent years. The edge is concentrated (best 20 of 579 trades = 94% of R); judge new filters first by whether they keep the big winners.
- 2026-12-18: 2016-2020 validation FAILED (original -37.6R, PF 0.88; 1A -41.0R). Before costs there may be a tiny edge (+0.05R per trade over 11 years, only 1.9 standard errors from zero, so not proven) and costs take all of it, most when stops are small. Paper trading cannot prove an edge this small (would need about 1,650 trades); a new idea needs about +0.2R per trade after costs, written down before looking at results. 1A did not carry over. All history is now used: no more tuning on past data; new designs need forward paper trading.
- 2026-12-18: Every backtest must land in the dashboard (History/Compare). Run tests as variations via Run several, or with the same apply_variation + ema_backtest.py + add_history steps; never only as scripts. Results worked out from trade lists (sizing, pauses) go in a mentor report, which the Reports tab lists.

## Things to remember
- Code settings are meant to be changed in `backtest/settings.py`, never inside the strategy code
- Avoid overfitting: don't keep tweaking settings until past results look great
- First backtest was break-even. Next step is checking whether the bot reads setups the way a human trader would, before changing any settings
- If Alpaca gives a "subscription does not permit" error, set `DATA_FEED = "iex"` in settings
