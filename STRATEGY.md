# Strategy: slow-trend entry, concentrated core, portfolio drawdown stop

## The scoring problem

Score = final BTC x (1 - worst drawdown). The drawdown factor is sticky: once the
equity curve has dipped 5% below its peak, the factor is 0.95 for the rest of the
run no matter how well the bot recovers. So the bot is built to (a) capture a real
trend, (b) keep its worst dip shallow, and (c) never churn: every round trip costs
0.6% in fees (0.3% each way) and every fill is at the *next* candle's open, so the
bot only trades when the signal is strong enough to survive both.

## What the practice window taught

The practice window (Dec 1-4, 288 fifteen-minute candles) is an up market for the
alts against BTC: ETH/BTC +9.5%, SOL/BTC +7.1%, RAY/BTC +9.9%, with ETH the
least volatile (worst single-asset drawdown 1.8%, vs 3.6% SOL and 4.7% RAY).
Three facts from replaying that window with an exact replica of the house ledger:

- The house momentum baseline (buy 20% on an up candle, sell all on a down
  candle) scores **0.62** with a 21% drawdown: 15-minute returns are slightly
  negatively autocorrelated, so candle-chasing whipsaws itself to death.
- Plain buy-and-hold (33% each) scores **1.054**; a 60/20/20 ETH/SOL/RAY split
  scores **1.064**. The trend is worth riding, but only with slow confirmation.
- A slow-trend gate (enter when close is above its 48-candle average and the
  16-candle average is above the 48) plus a 3% portfolio drawdown stop scores
  **1.069 on practice** (final 1.090 BTC, worst drawdown 1.9%, 3 trades) and
  **0.907 on a mirrored (sign-flipped) practice window** where plain buy-and-hold
  scores 0.817. The stop costs nothing when the market rises and saves ~9 points
  when it falls.

## Rules

1. **Entry (per asset, independent).** Enter only when the close is above the
   48-candle (12h) simple moving average AND the 16-candle (4h) average is above
   the 48-candle average. No entry in the first 48 candles: the bot waits ~12h
   for a trend to prove itself instead of guessing the open.
2. **Size.** Buy 60% of total holdings into ETH, 20% into SOL, 20% into RAY.
   The split follows the practice window's risk-adjusted moves (ETH calmest and
   joint-best) while keeping the book diversified. A buy is only sent when the
   bot's own cash, net of buys still waiting to fill, covers the spend.
3. **Exits.** Sell 100% of a position when either (a) the portfolio drawdown
   from its equity peak reaches 3%, or (b) the asset falls 6% below its own peak
   price (a single-asset crash too small to trip the portfolio stop). After a
   drawdown exit that asset is locked out for 24 candles (6h) so a flickering
   signal cannot buy straight back into the same fall.
4. **Eligibility fallback.** An entry with no filled trade ranks below every
   entry that traded and takes no prize. If no trade has filled by the 240th
   candle, buy 20% of holdings in ETH on the next ETH line, whatever the trend
   says. The cost in a falling market is ~0.4% of holdings; the cost of zero
   trades is the whole prize.
5. **No re-entry churn.** There is no take-profit and no re-entry on every
   dip: positions are held through noise and only the two stops above can close
   them. In the practice window the bot trades 3 times in 72 hours.

## Bookkeeping

The bot replicates its own ledger with exact integer arithmetic: cash, quantities
per asset, pending orders, and total holdings (cash + positions at latest closes).
A pending order fills only when the asset's next line closes exactly one step
later, at that line's open less the 0.3% fee; a later line means the replay
rejected it and the cash reservation is released. The entry signal uses only
float averages of past closes; the ledger math never touches a float, so the two
runs the grader performs are byte-identical.

## Practice results (exact house-ledger replica)

| window | score (BTC) | final BTC | worst DD | trades |
|---|---|---|---|---|
| practice Dec 1-4 | 1.0693 | 1.0900 | 1.90% | 3 |
| mirrored practice (down market) | 0.9068 | 0.9533 | 4.87% | 6 |
| reversed practice | 0.9799 | 0.9964 | 1.65% | 3 |

For comparison on the same windows: buy-and-hold 60/20/20 scores 1.064 / 0.817 /
n/a; the house momentum baseline scores 0.621 on practice. The final window is
unseen, so the bot is tuned for the worst case across the three windows, not for
the practice number alone.
