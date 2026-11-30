# ZayaImari

A Python trading bot that finds and trades a 5-minute supply-and-demand day trading setup on its own. Testing on Alpaca (QQQ/SPY) first, then moving to AMP Futures (NQ/ES).

## How to run the backtest
1. Open a Terminal and type `zaya` to jump into the project
2. Install the add-ons (first time only): `uv sync`
3. Go to the backtest folder: `cd backtest`
4. Run it: `uv run python backtest.py`

Results print on screen and every trade is saved to `backtest/results/`.

## Secret keys
Put your Alpaca PAPER keys in a file named `.env` in this folder:

```
ALPACA_API_KEY=your-key
ALPACA_SECRET_KEY=your-secret
```

The `.env` file is never uploaded to GitHub.
