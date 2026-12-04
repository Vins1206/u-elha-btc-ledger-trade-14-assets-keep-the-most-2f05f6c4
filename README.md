[![BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Vins1206/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Vins1206/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger bot

A trading bot for the [BTC Ledger](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
bounty ($50, top 3). It starts with 1 paper BTC and trades ETH, SOL and RAY
against BTC on 15-minute candles, scored on final BTC times (1 - worst drawdown).

How it decides (full reasoning in [STRATEGY.md](STRATEGY.md)):

- **Waits for a real trend.** Enters an asset only when its close is above the
  48-candle average and the 16-candle average is above the 48. Fast
  candle-chasing whipsaws on this data (the house momentum baseline loses ~38%
  on the practice window), so the bot waits ~12 hours for confirmation.
- **Concentrates where it is calmest.** Buys 60% of holdings into ETH, 20% into
  SOL, 20% into RAY.
- **Protects the drawdown factor.** Sells everything if the portfolio dips 3%
  below its equity peak, or one asset 6% below its own peak. After a drawdown
  exit the asset sits out 24 candles.
- **Guarantees a trade.** If nothing has filled by candle 240, it buys 20% in
  ETH, because an entry with no filled trade cannot win a prize.

Practice-window result (exact replica of the house ledger): score **1.0693 BTC**,
final 1.0900 BTC, worst drawdown 1.90%, 3 trades. On a mirrored (falling)
practice window it scores 0.9068 where buy-and-hold scores 0.817.

## Run it

```sh
python3 main.py < candles.ndjson > decisions.ndjson
```

One JSON candle line in per asset on stdin, exactly one decision line out per
line (`{"action":"hold"}` or `{"action":"buy","pct":N}` /
`{"action":"sell","pct":N}`), then exit at end of input. Pure Python standard
library, deterministic: the same lines always give the same answers.

## Grade it locally

```sh
node kit/cli/makefun.mjs grade-local --kit kit --bot . --driver process
```
