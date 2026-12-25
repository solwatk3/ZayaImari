# ZayaImari - Session Log

Newest session at the top. Keep each entry short.

---

## 2026-12-24
- **Did:** Brought the project in line with the playbook (1.9, 9.5, R9). The launcher stops the old server first and asks if a job is running. "Stop and restart" uses Zaya's own Stop button code, so a batch puts your settings back before the server closes.
- **Checks:** the launcher's server commands passed every test on a copy of the dashboard. The 3 report scripts gave the same answers before and after.
- **Know this:** the launcher cannot tell when a mentor package is being built, so do not reopen Zaya during one. Old Dec 11 zips still hold the old paths: send the PDF, not the zip.
- **Tested on the Mac:** Sol rebuilt the app and all 4 launcher tests worked (open, restart, keep a job, stop a job).
- **Start next time with:** the mentor's direction after the Nia 2.0 v1.1 result.

---

## 2026-12-18 (later)
- **Dashboard back-fill:** Sol found none of the Dec 8-18 tests were in the dashboard (they ran as scripts). Re-ran all 33 EMA Cross variations through the dashboard's own code (apply_variation -> ema_backtest.py -> add_history), so each is in History with settings, analysis and saved trades, and works in Compare and packaging. History now has 38 runs.
- **Changes:** `DATA_END_DATE` setting (ema_settings.py; data_loader.load_candles takes end_date; ema_backtest passes it). Every variation now has DATA_END_DATE (2026-12-10; 1-min 2026-12-06; 2016-2020 variations 2020-12-31) so runs never download. New group "Untested years (Dec 18)" with 2 variations. `add_history(..., backfill=True)` marks re-runs; they are not counted as tweaks. New Reports tab (server list_reports / act_reports / act_open_report, `dashboard/reports.json` headlines).
- **Checks:** every key number matches the reports (e.g. 850 / $8,055.50, 579 / $8,274.04, 2016-2020 684 / -$707.66 and 472 / -$1,400.78); checks.py 11 of 11; page script parses.
- **Rule from now on:** every backtest is run or recorded through the dashboard (Run several, or the same apply_variation + add_history steps), never only as a script.

---

## 2026-12-18
- **Ran the untested years 2016-2020 once**, rules unchanged, 12 Rejection + EMA slope original vs 1A, 1 contract, judged in R against the criteria the mentor approved.
- **Result: failed.** Original -37.6R over 684 trades (PF 0.88 in R, -$708), 1 of 5 years positive, 39 of 60 losing months, never got back to its April 2016 high. 1A -41.0R (PF 0.81). 1A lowered max DD only slightly (46.3R -> 44.4R).
- **Why:** before costs the original made +21.3R (PF 1.08); costs took 58.9R. Stops were small in 2016-2017 (median 8-12 pts), so costs ate 10-13% of each trade's risk. 1A made only +1.3R before costs, so it was fitted to 2021-2026. Across all 11 years both end near 0R after costs (original -3.9R, 1A +1.4R); before costs the original makes +79.8R.
- **Checks:** separate code re-calculated every number (0 differences); all trades inside 2016-2020; checks.py 11 of 11 pass.
- **Honest reading (added to the report):** the before-costs edge is not proven (t = 1.9, and this version was picked from many). Most of the Dec 8-16 tuning fitted the past. Paper trading cannot prove an edge this small. Suggested: stop tuning this entry; the next idea is written down in full before testing, with a pass bar of about +0.2R per trade after costs.
- **Start next time with:** the mentor's direction (rework the core entry, a different design, or both). All history is now used; any new design needs forward paper trading.

---

## 2026-12-16 (later)
- **Mentor asked for a candid assessment** and a breakdown of losing months, 2021 and 2023. Sent the assessment (drafted with Sol) and built the breakdown report (analysis only).
- **Key findings (12 Rejection + EMA slope + 1A, 1 contract, in R = result / dollars risked):** total +42.3R, avg +0.07R per trade. 2022 = 54% of all R; 2021 about 0R (shorts -9.1R, longs +9.1R); 2023 +8.3R (2nd best in R, small in $ because risk per trade was low); 2024 +0.2R despite +$2,112. Best 10 trades = 47% of R, best 20 = 94%. Losing months (28 of 71) = quiet and sideways days with full stops; time of day and direction do not separate them. Daily-trend alignment helped 2021 (-7.7R against) but hurt 2023 (+7.7R against). The 584-day recovery (Sep 2022 to Apr 2024) was a flat +5.6R stretch.
- **Checks:** key numbers re-calculated from raw files by separate code (0 differences).
- **Start next time with:** the mentor's decision on the 2016-2020 criteria (judge in R). Then run 2016-2020 once.

---

## 2026-12-16
- **Did:** Mentor approved the drawdown ladder as written. Ran step-up + ladder and step-up + ladder + 1A (replayed on the trade lists; exact). Built the combined report with step-up + 1A.
- **Results ($10,000 start):** step-up $13,893 / DD $6,133 (29.5%) / ratio 2.27; step-up + 1A $14,963 / $3,976 (16.4%) / 3.76 (3 of 4 targets); step-up + ladder $4,986 / $2,799 (20.3%) / 1.78; step-up + ladder + 1A $7,393 / $2,290 (16.4%) / 3.23.
- **Why the ladder failed:** a 5% dip is normal for this strategy, so 439 of 831 trades ran below normal size; drops at full size, rebounds at reduced size. The 16.4% drop-from-peak comes from 2021 at 1 contract, so sizing cannot lower it.
- **Gap found:** after a 20% suspension ends the account is still 20% below its high, so it re-suspended twice (Dec 2021 to Jan 2022). Kept as approved; suggested fix: re-suspend only on a new low.
- **Checks:** ladder re-calculated separately (0 differences); missed/avoided/extra/new add up exactly to each difference.
- **Start next time with:** mentor's answers (lead configuration, set ladder aside, 2016-2020 criteria). Then run 2016-2020 once.

---

## 2026-12-15 (later)
- **Mentor (Dec 15):** set aside 1B, 1C, all fixed-contract and step-up pauses. Next: step-up + 1A vs step-up; a drawdown ladder (cut contracts at 5/10/15% below peak, suspend at 20%) with a restore rule to define first; ladder + 1A; scaling in as its own report; validate the best on real MNQ data and untested periods. Targets: $15,000+ net, max DD $4,000 or less, under 20%, profit per $ DD 3.75+.
- **Scaling in:** built into the bot (off by default; one position at a time, Sol's call). All 6 versions made less than 1 contract ($6,974 to $7,653 vs $8,055.50) with bigger drawdowns; contract 2 hit its starting stop about as often as it reached 2R. Contract 2 re-simulated separately on 5,083 trades (0 differences). 11 of 11 checks pass.
- **Step-up + 1A:** +$14,963.04, max DD $3,976.06 (16.4%), ratio 3.76, PF 1.27, worst month -$1,794.80, longest recovery 584 days. Right at three targets, $37 short on profit.
- **Data:** QQQ 5-min 2016-01-04 to 2020-12-31 (1,259 days) downloaded on Sol's Mac; 2016-2020 early closes added and confirmed from the candles.
- **Start next time with:** the mentor's answer on the ladder definition; agree validation criteria before running 2016-2020.

---

## 2026-12-15
- **Did:** Mentor approved the midday tests (1A skip 10-12, 1B slope 1.25 at 10-12, 1C with the day at 10-12) and drawdown pauses A/B. Built MIDDAY_RULE into the bot (checked on the entry-trigger candle, window by fill time). Pauses replayed on the 12 Rejection + EMA slope trades (exact, no code change).
- **Midday (vs +$8,055.50 / max DD $2,610):** 1A +$8,274.04 / $1,742 (2021 -$446, 2023 +$754, luck 1.8%); 1B +$7,952.54 / $2,196; 1C +$8,860.08 / $2,510 (only 22 trades changed). All pass; 1A gives up 127 winners to avoid 263 losers (dollars about even), 2022 fell $1,484.
- **Pauses:** 1 contract passes at 15% A, 10% B, 15% B (10% B: max DD $1,811, never below $9,398, 2021 -$602). Step-up fails every version. All passes come from the same late-2021 stretch.
- **Checks:** midday off = known result; 10 of 10 checks pass; every report number re-calculated separately (0 differences).
- **Report:** `mentor-packages/EMA Cross/2026-12-15 Midday filter and drawdown pauses/` (leftover pause-path files moved to its `_to_delete/` folder; Sol can delete it).
- **Start next time with:** the mentor's answer on 1A and the pause, then build the scaling-in test.

---

## 2026-12-14
- **Did:** Mentor picked 12 Rejection + EMA slope as the focus ($10,000 benchmark, rules unchanged). Built the report "12 Rejection weaknesses and position sizing" (analysis only, no code changes).
- **Weaknesses:** missed winners look the same as avoided losers at entry (median slope 0.54 vs 0.54); near-miss slopes (0.6-0.83) lose money. 2021 lost on shorts (-$2,471) in a rising market, with the fewest 2R hits (10%). Sideways-day trades that got through had strong slopes (median 1.22) but only 21% reached +1R; 10:00-12:00 kept trades netted -$513.
- **Sizing ($10,000 start):** 2 and 3 contracts hit the 30% shutoff in 2021 (need about $15,000 / $22,500). Step-up +$13,893 but max drop $6,133. Risk 1% +$8,499 with the smallest drawdown ($2,394). Risk 2% gets riskier as the account grows. AMP MNQ day margin $100 per contract, never the limit.
- **Report:** `mentor-packages/EMA Cross/2026-12-14 12 Rejection weaknesses and position sizing/`
- **Start next time with:** the mentor's answers on sizing, a peak-based drawdown limit, and which step 3 idea to test first.

---

## 2026-12-12 to 2026-12-13
- **Did:** Proposed exact trend vs chop filter definitions (PDF + message); mentor approved EMA slope, ADX and Choppiness. Built REGIME_FILTER into the EMA backtest (filter checked on the entry-trigger candle; a skipped setup is not replaced). Locked EMA_SLOPE_MIN = 0.83 (median of 73,101 entry-window candles in 2021-2024, market data only). Added dashboard dropdown, help text and a Chop filter tests (Dec 13) group; old variations now record "filter off".
- **Key results (2021 to Nov 2026):** 12 Touch: base +$3,352.74 / EMA slope +$5,922.00 / ADX +$507.48 / Choppiness +$2,088.74. 12 Rejection: base +$2,032.52 / EMA slope +$8,055.50 / ADX +$2,577.34 / Choppiness +$3,930.02. Only EMA slope passed the pass rule on both; luck test 6.4% (12 Touch, borderline) and 0.2% (12 Rejection).
- **Checked:** filter off = old results exactly; 8 of 8 checks pass; ADX/CHOP/ATR re-calculated step by step; every report number re-calculated separately (0 differences).
- **Report:** `mentor-packages/EMA Cross/2026-12-13 Trend vs chop filter results/`
- **Start next time with:** push the commit, then read the mentor's decision on EMA slope and her top-down framework.

---

## 2026-12-08 to 2026-12-12
- **Did:** Many mentor test rounds on EMA Cross (5-min, QQQ x 41 as MNQ): exit tests (2R target only was best), max stop caps (all worse), EMA 9 retest (6/12 candles, touch/rejection), longs only. Big dashboard upgrade: variations and groups, Compare (up to 6), comparison packages, Run several with pick-then-check, mentor report page, automatic checks, History filters, Stop button, data health, overfitting counter.
- **Found:** On early-close (half) days the data kept going after the close and the backtest traded it. Fixed with option C (trade to the real 12:00 close; entries stop 11:30, close 11:55). All results moved; checks updated.
- **Key results (option C, 2021 to Nov 2026):** Original crossover -$1,524.50. Retest 12 Touch +$3,352.74 (best, but up only 3 of 6 years; 2025-26 +$233). 12 Touch longs only +$925.86 (worse; its shorts made +$2,422). 12 Rejection longs only +$2,129.58 (smallest drawdown).
- **Biggest finding:** wins come from trend days and losses from sideways/mixed days, in every year. Good and bad years follow how many trend days the market had. Simple at-entry measures (range so far, time of day) did not predict it.
- **Left off:** Longs-only code is on the Mac but not pushed yet. Mentor has the Drawdowns and market conditions report. Real MNQ data on hold.
- **Start next time with:** push the pending commit, then read the mentor's reply about a trend-vs-chop filter.

---

## 2026-12-07 (night, latest)
- **Did:** Collapsible Results boxes. Named mentor packages (`mentor-packages/<strategy>/<date> <name>.zip`). History tab: Package button per run (uses that run's saved trades, settings and analysis), packages listed under the run they came from, Delete button (confirm box; Cmd+Enter never deletes). Each new run's trades are saved to `dashboard/run-archive/` (last 50 per strategy).

---

## 2026-12-07 (night, later)
- **Did:** Redesigned "What the results say" (Option A): colored verdict banner, top 3 takeaways ranked problems-first, "Show all findings" for the rest; History shows a one-line verdict that opens the full write-up. Mentor package now adds 10 sample trades picked by fixed rules (a mix of losses, winners and each exit type, spread across the test) with chart pages, a summary table, and `data/sample-trades.csv`.

---

## 2026-12-07 (night)
- **Did:** Dashboard polish: strategy picker hidden behind one button, accessible tab bar, Cmd+Enter presses the main button (push still needs a second Cmd+Enter), collapsible Settings sections with a Save button on top. Added "What the results say": a written analysis after every run (verdict, win rate vs break-even, costs, how trades ended, buys vs sells, time of day, stops, rough patches, year by year, compared with last run). Saved in History and added to the mentor PDF.

---

## 2026-12-07 (late)
- **Did:** Added Make mentor package (Trades tab): PDF report (summary, charts, one page per starred trade with notes, settings), chart PNGs, CSVs, zipped in `mentor-packages/`. Added fpdf2 (approved by Sol). Max 20 starred trades per package; only this action may send big uploads (40 MB).
- **Start next time with:** run `uv sync` once in Terminal so fpdf2 is installed, then reopen Zaya.

---

## 2026-12-07 (evening)
- **Did:** Built the mentor's EMA crossing strategy, Version 1 (`ema_settings.py`, `ema_strategy.py`, `ema_backtest.py`). Dashboard now has a Strategy switch; EMA trade charts show 1-min candles, 9/21/50 EMAs, VWAP, the swing, and the stop as it moved. `data_loader.py` can now fetch 1-minute candles too.
- **Tested:** Hand-made checks of entries, swing stops, breakeven, lock-in, trailing, gaps, costs (all pass); no look-ahead in indicators; supply-and-demand results unchanged.
- **Watch for:** Some stops come from old swings and are huge (one test showed 1,447 points). The MAX_STOP_POINTS setting will matter.
- **Start next time with:** Pick EMA Cross in the dashboard and press Run backtest (first run downloads 1-minute data, a few minutes).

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
