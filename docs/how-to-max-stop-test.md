# How to run the max stop-distance test yourself (Zaya dashboard)

Use this to recreate the max stop-distance test from your mentor (Dec 10, 2026) in the dashboard by hand.
The finished PDF for her is already made:
`mentor-packages/Comparisons/2026-12-10 Max stop filter test/` (send the .zip).

**What the test is:** the "2R target only (5-min)" setup, run 5 times. Only one setting changes:
`MAX_STOP_POINTS` = 0 (control), 25, 50, 75 and 100. Nothing else changes.

---

## ✅ Before you start

- [ ] Quit the dashboard and open Zaya again from Spotlight (picks up the newest version)
- [ ] Pick **EMA Cross** in the Strategy menu (top right)
- [ ] No unsaved settings changes (the Save settings button says "Save settings", not "Save 1 setting")

---

## 1️⃣ The 5 variations (already made for you)

| Test | Variation name in the menu | MAX_STOP_POINTS |
|---|---|---|
| Control | **2R target only (5-min)** | 0 (off) |
| A | **Cap A: 25 pts (2R target, 5-min)** | 25 |
| B | **Cap B: 50 pts (2R target, 5-min)** | 50 |
| C | **Cap C: 75 pts (2R target, 5-min)** | 75 |
| D | **Cap D: 100 pts (2R target, 5-min)** | 100 |

Each Cap is a copy of 2R target only with ONLY Max stop points changed. A-D match the labels in the mentor PDF.

To make more caps later (for example 150): pick **2R target only (5-min)**, open **Safety Limits (Off For The First Backtest, Per The Mentor)**,
change **Max stop points**, then press **Save as new variation** (never Save settings, which would change the control).

---

## 2️⃣ Run the full period (all 5 at once)

1. Press **▶▶ Run several** (top bar).
2. Under EMA Cross, tick these 5: **2R target only (5-min)** and **Cap A, B, C, D**. Leave the others unticked.
3. Dates: **Take trades from** `2021-01-01`, **Up to and including** `2026-11-30`.
4. The name fills in by itself. Add "full" to the end if you like. Press **Run them**.
5. Wait about 5 minutes. The first run of the day can be slower (it may download new price data).

✔ Check the checklist: 5 green ticks, **Inside the dates? Yes** for all, and the green line
"All 5 runs finished and used the same test dates". The numbers should match:

| Variation | Trades | Net after costs |
|---|---|---|
| 2R target only (control) | 2,887 | -$1,079.38 |
| Cap A: 25 pts | 1,450 | -$2,554.00 |
| Cap B: 50 pts | 2,549 | -$6,396.26 |
| Cap C: 75 pts | 2,818 | -$7,543.82 |
| Cap D: 100 pts | 2,928 | -$5,599.72 |

---

## 3️⃣ Run the pick-then-check (out-of-sample) test

Same 5 ticked, run twice more with different dates:

| Batch | Take trades from | Up to and including | Purpose |
|---|---|---|---|
| Pick | `2021-01-01` | `2024-12-31` | the data you choose with |
| Check | `2025-01-01` | `2026-11-30` | new data, only to confirm the choice |

✔ Expected net after costs:

| Variation | Pick (2021-2024) | Check (2025-2026) |
|---|---|---|
| 2R target only (control) | -$5,541.86 (2,014 trades) | +$4,462.48 (873 trades) |
| Cap A: 25 pts | -$1,597.86 (1,089) | -$956.14 (361) |
| Cap B: 50 pts | -$3,894.56 (1,844) | -$2,501.70 (705) |
| Cap C: 75 pts | -$4,421.46 (2,004) | -$3,122.36 (814) |
| Cap D: 100 pts | -$3,974.42 (2,058) | -$1,625.30 (870) |

The rule: choose using the Pick batch only, then see if that choice still wins in the Check batch.

---

## 4️⃣ Get each number your mentor asked for

Compare shows up to 4 runs at once, so compare in two goes:
**control + 25 + 50 + 75**, then **control + 100**.
(After a batch, **Compare these** opens the first 4. For the second, go to History, tick the two runs, press **Compare selected**.)

| She asked for | Where to find it |
|---|---|
| Max drawdown ($ and %) | Compare table: **Max drawdown** and **Max drawdown (% of start)** |
| Net after costs | Compare: **Net profit after costs** |
| Profit factor | Compare: **Profit factor** |
| Win rate | Compare: **Win rate** |
| Trades taken | Compare: **Trades** |
| Trades rejected | NOT in Compare. In the batch progress box log, each run prints `Signals skipped: stop too far (over MAX_STOP_POINTS) N`. Scroll the log. |
| Average win and loss | Compare: **Average win**, **Average loss** |
| Longest losing streak | NOT in Compare. The **Results** tab shows it for the newest run only ("Worst drop" tile, "longest losing run"). To see one run's streak, run that variation alone with **Run backtest** and read the Results tab. |
| $1,000-$5,000 account check | Not in the dashboard. It is in the PDF (page 7). |
| Cost check at $0.95 per side | Optional by hand: make a variation with `COMMISSION_PER_SIDE` = 0.95 for each test. Already in the PDF (page 8). |

"Signals rejected" counts skipped signals, not lost trades. After a skip the bot can take the next signal, so a capped run can even take MORE trades than the control.

---

## 5️⃣ Package for your mentor (if you redo it)

On the Compare tab press **📦 Package this comparison** (once for each compare). The PDF I made already covers everything in one file, so you only need this if you rerun with different settings.

---

## 🛠 If something looks wrong

| What you see | What to do |
|---|---|
| Your numbers do not match the tables above | Check the dates first. Then in Compare look at **What's different**: it should list ONLY `MAX_STOP_POINTS`. Anything else means a variation was saved with an extra change. |
| You pressed **Save settings** by mistake while on 2R target only | Pick **2R target only (5-min)**, set Max stop points back to `0`, press **Save settings**. |
| Checklist shows a red ✗ | Read the log under it. Most common: no internet for the price download, or Alpaca keys missing from `.env`. |
| "The dashboard was updated. Click Quit..." | Quit and reopen Zaya from Spotlight. |
| Compare these seems to do nothing | Press Cmd + R and try again. The comparison opens on the Compare tab. |
| "A run is going" when you try to change settings | Wait for the batch to finish. Settings are locked during a run on purpose. |

Remember: these are experimental limits, not approved trading limits. Results use QQQ scaled to MNQ size and must be rechecked on real MNQ data.
