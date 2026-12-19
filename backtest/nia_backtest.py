"""
nia_backtest.py

Runs Nia 2.0 (rulebook v1.1) over the test period and writes the results
the Zaya dashboard reads:
  results/nia_trades_MNQ.csv   - one row per trade, for the test in TEST_MODE
                                 (A = fixed stop, B = breakeven), plus both
                                 tests' columns (A_..., B_...) for the report
  results/nia_skipped_MNQ.csv  - setups ended by the slope filter or skipped
                                 by the cost filter (they do not count as trades)

The dashboard runs this file (Run backtest) and can limit trades to test dates
with ZAYA_TEST_START / ZAYA_TEST_END (see test_window.py). All data is still
loaded, so the ATR, EMA and 1-hour trend are the same on every run.

Run on the Mac:  cd backtest  then  uv run python nia_backtest.py
"""
import os

import pandas as pd

import nia_settings as s
import nia_strategy as ns
import test_window

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
LABEL = "MNQ"                      # trades are MNQ (QQQ x 41 stand-in)


def dashboard_columns(trades, mode):
    """Adds the columns every Zaya strategy's trade file has, for the chosen
    test (A or B), so Results, Trades, History and Compare all work."""
    t = trades.copy()
    p = f"{mode}_"
    t["symbol"] = LABEL
    t["side"] = t["direction"]
    t["contracts"] = 1
    t["exit_time"] = t[p + "exit_time"]
    t["avg_exit_price"] = t[p + "exit_fill"]
    t["exit_reason"] = t[p + "exit_reason"]
    t["profit"] = t[p + "net_usd"]                  # dollars after commission and slippage
    t["r_multiple"] = t[p + "net_R"]                # net R (what the pass bar uses)
    t["price_r"] = t[p + "price_R"]
    t["initial_risk"] = t["risk_usd"]               # dollars at risk, so profit / initial_risk = net R
    d = t["direction"].map({"long": 1, "short": -1})
    t["target_1"] = t["entry_price"] + d * t["stop_points"]   # +1R (where Test B moves the stop)
    t["target_2"] = t["target_price"]                         # the 2R target
    t["hit_target_1"] = t["exit_reason"] == "target"
    t["commission"] = 2 * s.COMMISSION_PER_SIDE
    # Slippage in dollars: 1 tick in, and 1 tick out unless the 2R limit filled.
    tick_usd = s.SLIPPAGE_TICKS * s.TICK_SIZE * s.POINT_VALUE
    t["slippage_cost"] = tick_usd + (t["exit_reason"] != "target") * tick_usd
    t["gross_profit"] = (t["profit"] + t["commission"] + t["slippage_cost"]).round(2)
    t["test"] = mode
    return t


def pass_bar(t):
    """The four checks of rulebook section 10, worked out in net R."""
    R = t["r_multiple"]
    years = t["entry_time"].astype(str).str[:4]
    by_year = R.groupby(years).sum()
    cum = R.cumsum()
    max_dd = float((cum.cummax().clip(lower=0) - cum).max())
    return {"trades": len(t), "avg_R": float(R.mean()), "years_up": int((by_year > 0).sum()),
            "max_dd_R": max_dd}


def main():
    """Runs the test and writes the results files."""
    mode = s.TEST_MODE.upper()
    if mode not in ("A", "B"):
        raise SystemExit('TEST_MODE must be "A" (fixed stop) or "B" (breakeven).')
    first = max(s.TEST_START, test_window.START or s.TEST_START)
    last = min(s.TEST_END, test_window.END or s.TEST_END)
    print(f"Nia 2.0 v1.1, Test {mode} ({'fixed stop' if mode == 'A' else 'breakeven at +1R'}), "
          f"trades from {first} to {last}")
    print(f"Note: QQQ prices x {s.QQQ_TO_MNQ} stand in for MNQ until real MNQ data is added.")

    minutes = ns.load_minutes("2016-01-01", s.TEST_END)        # all data, so indicators never change
    trades, skipped, _, _, _ = ns.run_test(minutes, first, last)
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.join(RESULTS, f"nia_trades_{LABEL}.csv")
    if trades.empty:
        pd.DataFrame().to_csv(out, index=False)
        print("No trades.")
    else:
        t = dashboard_columns(trades, mode)
        t.to_csv(out, index=False)
        pb = pass_bar(t)
        print(f"Trades: {pb['trades']}  |  average {pb['avg_R']:+.3f}R  |  years up {pb['years_up']} of "
              f"{t['entry_time'].astype(str).str[:4].nunique()}  |  max drawdown {pb['max_dd_R']:.1f}R")
    skipped.to_csv(os.path.join(RESULTS, f"nia_skipped_{LABEL}.csv"), index=False)
    n_slope = int((skipped["reason"] == "slope").sum()) if len(skipped) else 0
    print(f"Setups ended by the slope filter: {n_slope}  |  skipped by the cost filter: {len(skipped) - n_slope}")
    print(f"Every trade saved to results/nia_trades_{LABEL}.csv")
    print("\nReminder: past results do not guarantee future results.")


if __name__ == "__main__":
    main()
