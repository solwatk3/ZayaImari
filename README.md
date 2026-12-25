# ZayaImari

A Python trading bot that finds and trades a 5-minute supply-and-demand day trading setup on its own. Testing on Alpaca (QQQ/SPY) first, then moving to AMP Futures (NQ/ES).

## How to run the backtest
1. Open a Terminal and type `zaya` to jump into the project
2. Install the add-ons (first time only): `uv sync`
3. Go to the backtest folder: `cd backtest`
4. Run it: `uv run python backtest.py`

Results print on screen and every trade is saved to `backtest/results/`.

There are two strategies:
- **Supply & Demand** (5-minute, QQQ and SPY): `uv run python backtest.py`, settings in `backtest/settings.py`
- **EMA Cross, Version 1** (1-minute, MNQ using QQQ as a stand-in): `uv run python ema_backtest.py`, settings in `backtest/ema_settings.py`

The dashboard has a Strategy switch in the tab bar to flip between them.

## The dashboard
A local web page to see results, star trades for mentor review, change settings, run the backtest and save to GitHub.

- Open it: Cmd+Space, type **Zaya**
- Or in Terminal: `zaya` then `.venv/bin/python dashboard/server.py`
- It only runs on this Mac and stops by itself after 2 hours of no use
- **Make mentor package** (Trades tab) asks for a name, then builds `mentor-packages/<strategy>/<date> <name>/` (PDF, HTML, images and data, all in one folder, no zip): a PDF report, the same report as a web page that works on iPad, every chart as a picture, and the trades as spreadsheets. Send the PDF and HTML by email, text or AirDrop. Uses the fpdf2 add-on (run `uv sync` once after pulling)

## Secret keys
Put your Alpaca PAPER keys in a file named `.env` in this folder:

```
ALPACA_API_KEY=your-key
ALPACA_SECRET_KEY=your-secret
```

The `.env` file is never uploaded to GitHub.
