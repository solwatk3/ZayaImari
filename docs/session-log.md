# ZayaImari - Session Log

Newest session at the top. Keep each entry short.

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
