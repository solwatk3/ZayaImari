# Nia 2.0 Rulebook - Version 1.1

**Status:** SIGNED by Sol and J on 2026-12-18. Once signed, this file is frozen. Any change after sign-off becomes Version 1.2 with the reason written down.
**Date:** 2026-12-18
**Replaces:** Version 1.0 (`nia-2-rulebook.md`, signed 2026-12-18, kept unchanged as the record). Version 1.0 was never run on the full period.
**What this is:** A starting idea to test, not a proven strategy.

---

## 📝 What changed from 1.0, and why

- **Removed:** the candle-overlap chop rule (section 3).
- **Added:** the 50 EMA slope filter from the Dec 13 EMA Cross tests, unchanged: 5-minute chart, 0.83 (section 3).
- **Why:** the hand-check (Dec 19, before any full run) showed the overlap rule marked 76.5% of the 8:35-11:25 window as chop in every year (71-82%). Only 24% of mornings had any time open to trade, and 6 months of hand-check days gave just 2 trades. The overlap was measured against the smaller candle, so a small candle sitting inside a bigger one always counted as full overlap.
- **What was looked at:** market data only (how often each filter is on). No profit or loss of Nia was seen before this change.
- With the slope filter, 34% of mornings have some time open to trade (17% of all 8:35-11:25 candles). The 1-hour swings alone leave 72% of mornings open.
- **Also added:** section 12, the readings of unclear rules found while coding (to confirm at sign-off).

---

## 🎯 1. The idea in one sentence

Trade only with a clear 1-hour trend. When price breaks a 5-minute swing level and then pulls back to retest it, wait for one candle in the trend's direction, then enter at the next candle's open.

---

## 🗂️ 2. Data and setup

- **Market:** MNQ, 1 contract per trade. We use QQQ prices x 41 as a stand-in, rounded to the MNQ tick (0.25 points, $0.50). 1 point = $2.
- **Data:** 1-minute candles for every day, 2016-01-04 through 2026-12-04, tested as **one period**.
  - 2016-2020 file checked: 1,259 days, and 1,254 have every candle in the 8:30-11:30 window. Only 2016-02-22 is partly missing (130 of 180 candles). It stays in.
- **Hours:** regular US market hours, 8:30 AM - 3:00 PM Central. On early-close days, candles after 12:00 PM are dropped.
- **Candles built from the 1-minute data:**
  - **5-minute** candles starting at 8:30.
  - **1-hour** candles starting at 8:30. The last one each day (2:30-3:00) is a half-hour candle and is used as-is.
  - **Daily:** the previous day's regular-hours high, low and close.
- **ATR:** the 5-minute ATR(14), the standard Wilder version, calculated across days. It always uses completed candles only.

---

## 📈 3. The 1-hour trend (checked at the close of each 1-hour candle)

- **1-hour swing high:** a 1-hour candle whose high is higher than the 2 candles before it and the 2 after it. It counts only once those 2 later candles have closed. A swing low is the mirror image. Swings can come from earlier days.
- **Uptrend:** the last two confirmed swing highs are rising, the last two confirmed swing lows are rising, and the last 1-hour close is above the latest swing low.
- **Downtrend:** the mirror image.
- **Reversal:** a 1-hour close below the latest swing low switches an uptrend off. It stays off until a newer swing high **and** a newer swing low are confirmed that meet the uptrend rule again. Downtrends are the mirror image.
- **No trend:** if none of the above applies, there are no trades.
- There is no separate chop rule on the 1-hour chart in this version. Sideways markets are filtered by the slope filter below.

### 📐 Slope filter (is the market actually moving?)

- **Line:** the 50 EMA of the 5-minute closes (standard EMA), running across days, never reset.
- **Slope:** how far the 50 EMA moved over the last 12 five-minute candles (1 hour), divided by the 5-minute ATR(14) from section 2. Dividing by ATR makes it mean the same at any price.
- **Rule:** a long needs a slope of **+0.83 or more**; a short needs **-0.83 or less**. In between, the market counts as sideways and there is no entry.
- **When it is checked:** at the close of the confirmation candle (the candle that triggers the entry), the same as in the Dec 13 EMA Cross tests. If it fails, that setup ends (the level is finished for the day), it is logged and counted, and it does not use up a trade for the day.
- **Where 0.83 comes from:** the median slope (size only, either direction) of all 2021-2024 five-minute candles from 8:30 to 2:30, market data only. Set Dec 13, 2026 for EMA Cross (0.833 over 73,101 candles); rechecked Dec 18 from the 1-minute data: 0.834. Not tuned for Nia.
- At 8:30 AM there is no completed 1-hour candle for today yet, so the trend comes from the previous days. This lag is expected.

---

## 🔎 4. The setup (long trades; shorts are the mirror image)

**Step 1 - Swing level (5-minute chart, today only)**
- **5-minute swing high:** a candle whose high is higher than the 2 candles before it and the 2 after it. It counts only once those 2 later candles have closed. The earliest one possible each day is confirmed at 8:55.

**Step 2 - Break**
- A completed 5-minute candle closes above the most recent confirmed swing high. That level becomes the **qualifying level**, and the setup is "armed."
- If a newer swing high is confirmed and broken, it replaces the older armed level.

**Step 3 - Pullback**
- A completed **red** candle (after the break candle) whose low comes within 0.5 x ATR of the qualifying level (low is at or below the level + 0.5 x ATR).

**Step 4 - Confirmation**
- The **very next** completed candle must be **green** (close above open). Size doesn't matter. A candle with close equal to open is not green.

**Step 5 - Entry**
- Buy at the open of the candle after the confirmation candle.

**The setup expires (that level is finished for the day) if:**
- a candle closes more than 0.5 x ATR below the qualifying level
- 12 candles (1 hour) pass after the break with no pullback
- the candle after the pullback is not green
- the 1-hour trend turns to no trend or the other direction
- the slope filter fails at the close of the confirmation candle (see section 3)
- the entry would be at or after 11:30 AM

---

## 🛡️ 5. Stop, target and cost filter

- **Stop:** entry price - 1.5 x ATR. ATR is taken at the close of the confirmation candle, and the stop is rounded to a full tick away from entry.
- **Target:** entry + 2 x the stop distance (2R).
- **Risk in dollars:** stop distance x $2. It's recorded on every trade.
- **Cost filter (applied before entry):**
  - Estimated round-trip cost = commission in and out (2 x $0.61) + 1 tick of slippage in ($0.50) + 1 tick of slippage out at the stop ($0.50) = **$2.22**.
  - **Skip the trade if the estimated cost is more than 10% of the dollar risk** (risk under $22.20, a stop under 11.1 points).
  - Skipped setups are logged and counted. They don't use up a trade for the day.
  - Fee source: Sol's AMP statement (2026-07-13): $0.61 per side all-in (exchange $0.35, clearing $0.13, CQG $0.10, NFA $0.01, AMP $0.02). CME MNQ exchange fee checked unchanged as of Dec 2026.

---

## ⏱️ 6. How trades are filled (using the 1-minute candles)

- **Entry:** the next candle's open + 1 tick of slippage. All R math uses this fill price.
- **Stop:** if a 1-minute low touches the stop, the fill is the stop - 1 tick. If price opens past the stop, the fill is that open - 1 tick.
- **Target:** if a 1-minute high touches the target, the fill is exactly at the target (a limit order, so no slippage).
- **Both touched in the same 1-minute candle:** assume the stop came first (worst case).
- **11:30 AM:** any open trade closes at the 11:30 price - 1 tick.
- **Commission:** $0.61 in and $0.61 out on every trade.

---

## 🧪 7. Test A (primary) and Test B (secondary)

- **Test A - Fixed stop (PRIMARY, decides pass or fail):** the stop never moves. A trade ends at the stop, the 2R target, or 11:30.
- **Test B - Breakeven (secondary, comparison only):** once a 1-minute high reaches entry + 1R, the stop moves to the entry fill price, starting from the next 1-minute candle. The target stays at 2R.
- Both tests use **identical** entries and daily rules.

**Breakeven: price result vs. net result**
- **Price result:** a breakeven exit is 0R on price alone.
- **Net result:** still slightly negative: commission ($1.22) + exit slippage ($0.50) = about **-$1.72**. Both numbers are reported separately for every breakeven exit.
- A breakeven exit does **not** count as a loss for "2 losses in a row," and does not reset the streak. Its net result **does** count toward the -2R daily limit and all performance numbers.

---

## 🚦 8. Daily rules

- [ ] Entries only from 8:35 AM to 11:25 AM, with all trades closed at 11:30 AM
- [ ] Maximum 3 trades per day
- [ ] Only 1 open trade at a time. Setups seen during a trade are ignored, and after a trade closes a **new break** is needed
- [ ] Stop for the day after 2 losses in a row (a loss = an exit at the original stop; a win resets the count)
- [ ] Stop new entries once the day's net R total reaches -2R or worse
- [ ] Keep trading after wins if the other limits allow
- [ ] Everything resets at the start of each day

---

## 📊 9. What gets reported

**Every trade:**
- date, direction, entry time and price, stop, target
- dollar risk, estimated cost, cost as % of risk
- exit reason (target / stop / breakeven / 11:30)
- price R, net R and net dollars
- the 1-hour trend state and the 50 EMA slope at entry, plus the previous day's high, low and close (for reference only)

**Summary:**
- trades, average net R per trade, win rate, profit factor
- net R by year and by month, max drawdown in R, longest losing stretch
- count of trades skipped by the cost filter, count of setups ended by the slope filter, and share of trades closed at 11:30
- Test A and Test B side by side

---

## ✅ 10. Pass bar (Test A only; all four must pass)

- [ ] At least **150** trades (kept at 150 by Sol on 2026-12-18, before any results; a rough guess from the hand-check is 60-100 trades, so this bar may not be met)
- [ ] Average **+0.20R or better per trade after costs**
- [ ] Positive net R in at least **7 of the 11** years (2016-2026)
- [ ] Max drawdown **44R or less** (biggest drop in total net R)

Whatever the result, the next step is **forward paper trading**, then real MNQ data. If it fails, we don't tune it. We write down what we learned and start a new idea.

---

## 🔒 11. Test discipline

- The test runs **once** on the full 2016-2026 period.
- The only allowed fix afterward is when the code doesn't match this rulebook. Any fix like that is written down with the reason.
- Every run is recorded in the Zaya dashboard (new dated group) and written up as a mentor report (PDF + HTML).

---

## 🧩 12. Readings of unclear rules (found while coding, confirmed at sign-off)

- [x] **Test B entries:** Test B uses exactly the same entries as Test A. The daily limits (3 trades, 2 losses in a row, -2R) follow Test A.
- [x] **One break per level:** a 5-minute swing level can only break once a day. A break while the trend is wrong, or while a trade is open, uses that level up.
- [x] **Most recent swing:** only the most recently confirmed swing high (or low) can be broken.
- [x] **Small breaks count:** a close 1 tick past the level is a break.
- [x] **Reversal:** it only happens when the trend was on. The "newer" swing high and swing low must both be confirmed after the reversal close.
- [x] **ATR for checks:** the pullback and the "closed more than 0.5 x ATR past the level" checks use the ATR at that candle's close.
- [x] **After a trade:** a new break must come from a 5-minute candle that starts after the candle holding the exit.
- [x] **Price R vs net R:** price R is measured from the stop, target or 11:30 price before exit slippage (so a breakeven exit is 0R). Net R and net dollars include exit slippage and commission.

---

## ✍️ Sign-off

- [x] J: slope check at the close of the confirmation candle confirmed (2026-12-18)
- [x] Sol: trade count bar stays at 150 (2026-12-18)
- [x] J and Sol: section 12 readings confirmed as written (2026-12-18)
- [x] Sol: approved (2026-12-18)
- [x] J: approved (2026-12-18)
