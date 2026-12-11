# How to run the 9 EMA retest test yourself (Zaya dashboard)

The finished report for your mentor is already made:
`mentor-packages/EMA Cross/2026-12-11 EMA retest results/` (send the .zip).

**What the test is:** the 2R target setup, with only the ENTRY changed. Two new settings control it
(Settings tab, section **Entry (How The Bot Gets In After A 9 Ema Crossover)**):

- **Entry mode** (`ENTRY_MODE`): `crossover` (original), `retest_touch` (Version A) or `retest_rejection` (Version B)
- **Retest window candles** (`RETEST_WINDOW_CANDLES`): 6 = 30 minutes, 12 = 60 minutes (ignored in crossover mode)

---

## ✅ The 5 variations (already saved)

| Variation name in the menu | Entry mode | Window |
|---|---|---|
| **Baseline crossover (2R, 5-min)** | crossover | (not used) |
| **Retest 6 Touch (2R, 5-min)** | retest_touch | 6 |
| **Retest 6 Rejection (2R, 5-min)** | retest_rejection | 6 |
| **Retest 12 Touch (2R, 5-min)** | retest_touch | 12 |
| **Retest 12 Rejection (2R, 5-min)** | retest_rejection | 12 |

All your older variations were set to `crossover`, so switching back to one of them always turns the retest off.

---

## ▶️ Run them

1. Quit and reopen Zaya from Spotlight (needed once, to pick up the new settings).
2. **▶▶ Run several** → tick the 5 variations above.
3. Dates: `2021-01-01` to `2026-11-30` (full). Then again `2021-01-01` to `2024-12-31` (pick) and `2025-01-01` to `2026-11-30` (check).
4. Compare shows 4 at a time: compare Baseline + the two **Touch** + one **Rejection**, then Baseline + the other.

✔ Expected net after costs:

| Variation | Full 2021-2026 | Pick 2021-2024 | Check 2025-2026 |
|---|---|---|---|
| Baseline crossover | -$1,079.38 (2,887 trades) | -$5,541.86 | +$4,462.48 |
| Retest 6 Touch | +$1,415.68 (1,368) | +$1,052.94 | +$362.74 |
| Retest 6 Rejection | -$1,819.32 (918) | +$1,527.46 | -$3,346.78 |
| Retest 12 Touch | +$3,788.56 (1,581) | +$3,121.60 | +$666.96 |
| Retest 12 Rejection | +$2,189.08 (1,208) | +$4,051.42 | -$1,862.34 |

---

## 🔎 Reading a retest trade

On the Trades tab, a retest trade's reason says, for example:
"Retest of the 9 EMA (touch) after the crossover at 09:45; ...". The results file also has a
`cross_time` column (the crossover that started the setup) for matching trades between versions.

---

## 🛠 If something looks wrong

| What you see | What to do |
|---|---|
| Numbers do not match | Check the dates, then Compare > **What's different**: it should list only ENTRY_MODE and/or RETEST_WINDOW_CANDLES |
| A retest variation takes as many trades as the baseline | Entry mode is still `crossover`. Pick the variation again from the menu |
| Older variation now trades like a retest | Pick it again; every variation sets Entry mode, so this should not happen. If it does, set Entry mode to `crossover` and Save settings |
| Checklist shows a red ✗ | Read the log under it (usually internet or Alpaca keys for the daily price download) |
