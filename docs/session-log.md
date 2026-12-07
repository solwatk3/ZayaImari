# ZayaImari - Session Log

Newest session at the top. Keep each entry short.

---

## 2026-12-07
- **Did:** Built the Zaya dashboard, modeled on the BookedUp dashboard: Results (stat tiles, balance chart, R by hour, R spread), Trades (filters, star + note, export to `docs/mentor-review.md`), Settings (form that edits only the changed values in `settings.py`), Run backtest (live log), Run history (what changed each run, warns after 5 tweaks in 7 days), Save to GitHub (push only if ticked and confirmed).
- **How:** Python built-ins + pandas, no new installs. Chart.js 4.4.6 saved in `dashboard/vendor/`. Spotlight launcher in `zaya-launcher.applescript`.
- **Noticed:** Every trade in the current results starts at 10:00 or later, even though the window opens at 8:30. Worth checking why (probably the bot needs today's swings to form first).
- **Later same day:** Simpler charts (money vs break even, wins/losses by hour, how trades ended). Money chart click jumps to the trade. Clicking a trade opens a 5-minute candle chart of that day with zone, entry, stop, targets and exit. `backtest.py` now also saves `target_1`, `target_2`, `zone_high`, `zone_low` per trade (results unchanged).
- **Start next time with:** Build the Spotlight app, open Zaya, run the backtest once (to save zones), star 5-10 trades and make the mentor review list.

---

## 2026-11-29
- **Did:** Moved the project from Codespaces to the Mac. Keys now load from `.env`. Switched to uv. Ran the first full backtest. Made the `_project-template` folder and updated `newproj` to use uv and the template.
- **Backtest results (2021 to Nov 2026, $100k start each):**
  - QQQ: 221 trades, 51% win rate, +$1,199 (+1.2%), worst drop 6.7%
  - SPY: 219 trades, 52% win rate, +$563 (+0.6%), worst drop 5.9%
  - Verdict: roughly break-even, no real edge yet. Risk controls work (small, controlled losses). Few trades reach the 2R target.
- **Also:** Tidied folders (placeholders in `bot/`, progress and log in `docs/`, VS Code hides clutter and uses `.venv`). Merged a README title change from GitHub and pushed everything.
- **Left off:** Everything committed and pushed. GitHub and Mac match.
- **Start next time with:** Pull 5-10 sample trades (winners and losers) from `backtest/results/` and review them on TradingView with mentor - does the bot see the same setups she would?
