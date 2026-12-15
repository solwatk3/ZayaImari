"""
checks.py

Automatic checks: re-runs a few EMA backtests whose results we already
know, and makes sure the answers have not changed. If a later code change
breaks the backtest by accident, a check fails and tells you which one.

It also looks for extra trade files in the results folder, which made the
dashboard count trades twice once before.

Your settings file is NOT changed. Each check sets its own settings in
memory only. It uses the newest saved 5-minute data file and never
downloads anything.

Run it from the dashboard (Run backtest tab > Run checks) or with:
    python checks.py
The last result is saved to results/checks-last.json for the dashboard.
"""

import glob
import json
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import data_loader
import ema_settings as s
import settings as sd_settings

RESULTS_FOLDER = os.path.join(HERE, "results")
LAST_FILE = os.path.join(RESULTS_FOLDER, "checks-last.json")

# The settings every check starts from: the "Baseline crossover (2R, 5-min)"
# variation as it was on Dec 11, 2026. Written out here (not read from the
# dashboard) so renaming or editing a variation never breaks the checks.
BASE = {
    "SYMBOLS": ["QQQ"], "TIMEFRAME_MINUTES": 5, "START_DATE": "2021-01-01", "QQQ_TO_MNQ": 41.0,
    "TIMEZONE": "America/Chicago", "ENTRY_WINDOW_START": "08:30", "ENTRY_WINDOW_END": "14:30",
    "FORCE_CLOSE_TIME": "14:55", "EMA_FAST": 9, "EMA_MID": 21, "EMA_SLOW": 50, "VWAP_RESET_TIME": "08:30",
    "SWING_CANDLES": 2, "STOP_BUFFER_POINTS": 1.0, "BREAKEVEN_AT_R": 1.0, "LOCK_AT_R": 2.0, "LOCK_IN_R": 1.0,
    "TRAIL_BY_R": 1.0, "TRAIL_START_AT_R": 2.0, "TAKE_PROFIT_AT_R": 2, "CONTRACTS": 1, "POINT_VALUE": 2.0,
    "TICK_SIZE": 0.25, "COMMISSION_PER_SIDE": 0.62, "SLIPPAGE_TICKS": 1, "STARTING_CAPITAL": 10000,
    "DAILY_LOSS_LIMIT": 0, "MAX_STOP_POINTS": 0, "ENTRY_MODE": "crossover", "RETEST_WINDOW_CANDLES": 12,
    "TRADE_DIRECTION": "both",
    # Trend vs chop filter (added Dec 13, 2026): off for every check unless a check turns it on.
    "REGIME_FILTER": "off", "FILTER_PERIOD": 14, "SLOPE_CANDLES": 12, "EMA_SLOPE_MIN": 0.83,
    "ADX_MIN": 25, "CHOP_MAX": 61.8,
    # Midday rule (added Dec 15, 2026): off for every check unless a check turns it on.
    "MIDDAY_RULE": "off", "MIDDAY_START": "10:00", "MIDDAY_END": "12:00", "MIDDAY_SLOPE_MIN": 1.25,
    # Scaling in (added Dec 15, 2026): off for every check unless a check turns it on.
    "SCALE_IN_STOP": "off", "SCALE_IN_EXIT": "both_2r", "SCALE_IN_AT_R": 1.0, "SCALE_IN_TRAIL_BUFFER_POINTS": 1.0,
}

# Test dates used by every check (the dates of the mentor reports).
START, END = "2021-01-01", "2026-11-30"

# Each check: a name, the settings that differ from BASE, and the answer we
# already know (number of trades and net profit after costs). Updated Dec 11,
# 2026 when early-close (half) days started ending at the real 12:00 PM close
# (market_days.py). Before that the baseline was -$1,079.38 on 2,887 trades.
CHECKS = [
    {"name": "Baseline crossover (2R target)", "changes": {},
     "trades": 2875, "net": -1524.50},
    {"name": "Original Mentor V1 exits (no target)", "changes": {"TAKE_PROFIT_AT_R": 0},
     "trades": 2808, "net": -3342.92},
    {"name": "Retest 12 Touch", "changes": {"ENTRY_MODE": "retest_touch", "RETEST_WINDOW_CANDLES": 12},
     "trades": 1574, "net": 3352.74},
    {"name": "Retest 12 Touch, longs only", "changes": {"ENTRY_MODE": "retest_touch", "RETEST_WINDOW_CANDLES": 12,
                                                          "TRADE_DIRECTION": "long"},
     "trades": 886, "net": 925.86},
    {"name": "Retest 6 Rejection", "changes": {"ENTRY_MODE": "retest_rejection", "RETEST_WINDOW_CANDLES": 6},
     "trades": 913, "net": -1836.12},
    # Added Dec 13, 2026 with the trend vs chop filter tests.
    {"name": "Retest 12 Rejection", "changes": {"ENTRY_MODE": "retest_rejection", "RETEST_WINDOW_CANDLES": 12},
     "trades": 1202, "net": 2032.52},
    {"name": "Retest 12 Touch, EMA slope filter", "changes": {"ENTRY_MODE": "retest_touch", "RETEST_WINDOW_CANDLES": 12,
                                                                "REGIME_FILTER": "ema_slope"},
     "trades": 1125, "net": 5922.00},
    # Added Dec 15, 2026 with the midday tests (12 Rejection + EMA slope is the mentor's focus).
    {"name": "Retest 12 Rejection, EMA slope filter", "changes": {"ENTRY_MODE": "retest_rejection", "RETEST_WINDOW_CANDLES": 12,
                                                                    "REGIME_FILTER": "ema_slope"},
     "trades": 850, "net": 8055.50},
    {"name": "12 Rejection + EMA slope, midday skip", "changes": {"ENTRY_MODE": "retest_rejection", "RETEST_WINDOW_CANDLES": 12,
                                                                   "REGIME_FILTER": "ema_slope", "MIDDAY_RULE": "skip"},
     "trades": 579, "net": 8274.04},
    # Added Dec 15, 2026 with the scaling-in test (contract 2 at +1R, stop at contract 1's entry, both out at 2R).
    {"name": "12 Rejection + EMA slope, scaling in (stop at entry, both at 2R)",
     "changes": {"ENTRY_MODE": "retest_rejection", "RETEST_WINDOW_CANDLES": 12, "REGIME_FILTER": "ema_slope",
                 "SCALE_IN_STOP": "entry", "SCALE_IN_EXIT": "both_2r"},
     "trades": 850, "net": 7617.74},
]


def newest_data_end():
    """End date of the newest saved 5-minute QQQ file that starts on
    BASE START_DATE, or None if there is none."""
    pattern = os.path.join(data_loader.DATA_FOLDER, f"QQQ_5min_{BASE['START_DATE']}_to_*.csv")
    ends = sorted(os.path.basename(p).rsplit("_to_", 1)[1][:-4] for p in glob.glob(pattern))
    return ends[-1] if ends else None


def extra_trade_files():
    """Trade files in results/ that the backtests would not have made.
    The dashboard reads every file starting with ema_trades_ or trades_,
    so an extra one gets counted as if it were part of the run."""
    import ema_backtest as eb
    expected = {f"ema_trades_{eb.TRADE_LABEL.get(sym, sym)}.csv" for sym in s.SYMBOLS}
    expected |= {f"trades_{sym}.csv" for sym in sd_settings.SYMBOLS}
    found = [n for n in os.listdir(RESULTS_FOLDER)
             if n.endswith(".csv") and (n.startswith("ema_trades_") or n.startswith("trades_"))] \
        if os.path.isdir(RESULTS_FOLDER) else []
    return sorted(n for n in found if n not in expected)


def money(x):
    """-1079.38 -> "-$1,079.38" """
    return ("-" if x < 0 else "") + f"${abs(x):,.2f}"


def run_one(check, end_date):
    """Runs one check's backtest in memory and returns (trades, net)."""
    import ema_backtest as eb
    for key, value in dict(BASE, **check["changes"]).items():
        setattr(s, key, value)
    table = data_loader.load_candles("QQQ", timeframe_minutes=5, start_date=BASE["START_DATE"])
    trades, _days, _skipped = eb.run_backtest("QQQ", table)
    return len(trades), round(float(trades["profit"].sum()), 2) if len(trades) else 0.0


def main():
    results = []
    started = time.time()

    # The test dates are read by test_window.py, so set them before importing it.
    os.environ["ZAYA_TEST_START"], os.environ["ZAYA_TEST_END"] = START, END

    end_date = newest_data_end()
    if not end_date:
        print("No saved 5-minute QQQ data found. Run a 5-minute backtest once first, then try again.")
        sys.exit(1)
    # Use the saved file only: never download during a check.
    data_loader._end_date = lambda: end_date
    print(f"Using saved data up to {end_date}. Test dates {START} to {END}.\n")

    for check in CHECKS:
        print(f"Checking: {check['name']} ...", flush=True)
        try:
            trades, net = run_one(check, end_date)
        except Exception as e:  # show the problem, keep checking the rest
            results.append({"name": check["name"], "ok": False, "detail": f"did not run: {e}"})
            print(f"  FAIL - did not run: {e}\n")
            continue
        want = money(check["net"]) + (f", {check['trades']:,} trades" if check["trades"] else "")
        got = f"{money(net)}, {trades:,} trades"
        ok = abs(net - check["net"]) < 0.005 and (check["trades"] is None or trades == check["trades"])
        results.append({"name": check["name"], "ok": ok, "detail": f"expected {want}; got {got}"})
        print(f"  {'PASS' if ok else 'FAIL'} - expected {want}; got {got}\n")

    extras = extra_trade_files()
    results.append({"name": "No extra trade files in results/", "ok": not extras,
                    "detail": "none found" if not extras else "move these out of results/: " + ", ".join(extras)})
    print(("PASS" if not extras else "FAIL") + " - extra trade files: " + (", ".join(extras) or "none"))

    passed = sum(r["ok"] for r in results)
    summary = {"when": datetime.now().strftime("%Y-%m-%d %H:%M"), "passed": passed, "total": len(results),
               "dataEnd": end_date, "seconds": round(time.time() - started), "results": results}
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    with open(LAST_FILE, "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n{passed} of {len(results)} checks passed.")
    # A failed check makes the dashboard job show as failed too.
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
