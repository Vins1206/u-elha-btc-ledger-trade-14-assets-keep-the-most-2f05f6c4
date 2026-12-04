# BTC Ledger bot: slow-trend entry, concentrated core, portfolio drawdown stop.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON candle line in per asset on stdin,
# exactly one decision line out per line, nothing else on either stream:
#   in:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#   out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}  (N whole, 20..100)
# Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit. Volume is
# always "0". Lines arrive per 15-minute step in the order ETH, SOL, RAY. Read until
# end of input, then exit. Pure standard library, fully deterministic: no randomness,
# no clock, no network, no files. The same input lines always give the same answers.
#
# Strategy (see STRATEGY.md for the full reasoning):
#   1. WAIT for trend confirmation. Per asset, enter only when the close is above
#      its 48-candle (12h) simple moving average AND the 16-candle average is above
#      the 48-candle average. The practice window taught that 15-minute momentum
#      whipsaws (the house momentum baseline loses ~38% there): entries wait ~12h
#      for a real trend, then ride it.
#   2. CONCENTRATE where the risk-adjusted move is best. Buys are 60% of total
#      holdings into ETH, 20% into SOL, 20% into RAY (ETH had the shallowest
#      drawdown and the joint-best rise in the practice window; the split keeps the
#      book diversified instead of betting everything on one pool).
#   3. PROTECT the score's drawdown factor. The score is final BTC times
#      (1 - worst drawdown), and the worst drawdown is sticky: once the equity
#      curve has dipped 5% from its peak, the factor is 0.95 forever. So the bot
#      tracks its own equity (cash + positions at latest closes, with fills
#      replicated exactly as the replay does them) and sells everything when the
#      portfolio drawdown from its peak reaches 3%. A 6% trailing stop per asset
#      covers a single-asset crash that is too small to trip the portfolio stop.
#      After a drawdown exit the asset is locked out for 24 candles (6h) so a
#      flickering signal cannot buy straight back into the same fall.
#   4. GUARANTEE at least one filled trade. An entry with no filled trade ranks
#      below every entry that traded and takes no prize, however good its score.
#      If no trade has filled by step 240 (48 steps left), buy 20% of holdings in
#      ETH on the next ETH line, whatever the trend says.
#
# The bot replicates its own ledger (cash, quantities, pending orders) with exact
# integer arithmetic, mirroring the replay: a buy spends floor(E * pct / 100) pBTC
# and fills at the next candle's open less the 0.3% fee; a sell of 100% closes the
# whole position at the next open less the fee. A pending order fills only when the
# asset's next line closes exactly one step (15 minutes) later; a later line means
# the order was rejected (no candle) and the reservation is released. A buy is
# only sent when the cash left after pending buys covers its spend, so the replay
# never rejects it for insufficient BTC.

import json
import sys

STEP_MS = 15 * 60_000
START_PBTC = 10 ** 12
FEE_NUM = 9970  # 0.3% fee: keep 9970 of every 10000
SLOW_N = 48    # 12 hours of 15-minute candles
FAST_N = 16    # 4 hours
DD_STOP = 0.03          # sell everything at 3% portfolio drawdown from peak
TRAIL_STOP = 0.06       # sell one asset 6% below its own peak price
DD_LOCKOUT = 24         # candles to wait before re-entering after a drawdown exit
COOL = 2                # candles to wait before re-entering after any exit
FALLBACK_STEP = 240     # step by which at least one trade must have filled
FALLBACK_PCT = 20
SPLITS = {"ETH": 60, "SOL": 20, "RAY": 20}
HOLD = {"action": "hold"}


def sma(values, n):
    """Simple moving average of the last n values (None when not enough history)."""
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


class Bot:
    def __init__(self):
        self.hist = {a: [] for a in SPLITS}
        self.qty = {a: 0 for a in SPLITS}
        self.cash = START_PBTC
        self.latest = {}
        self.pend = {}
        self.pend_spend = 0
        self.peak_eq = START_PBTC
        self.held = {a: False for a in SPLITS}
        self.peak_px = {a: 0 for a in SPLITS}
        self.last_exit = {a: -999 for a in SPLITS}
        self.dd_lock_until = {a: -1 for a in SPLITS}
        self.filled_trades = 0

    def equity(self):
        """Total holdings: cash plus every position at its latest close, no fee."""
        total = self.cash
        for asset, q in self.qty.items():
            if q > 0 and asset in self.latest:
                total += (q * self.latest[asset]) // 10 ** 12
        return total

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        open_s, close_s = c.get("open"), c.get("close")
        if asset not in self.hist or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        open_px, close_px = int(open_s), int(close_s)

        # Settle the order decided on this asset's previous line: it filled at
        # this candle's open only when this is the very next step; a later line
        # means the replay rejected it and nothing changed.
        pending = self.pend.get(asset)
        if pending is not None:
            side, amount, decided_t = pending
            if t == decided_t + STEP_MS:
                if side == "buy":
                    qty = ((amount * FEE_NUM // 10000) * 10 ** 12) // open_px
                    if qty > 0:
                        self.cash -= amount
                        self.pend_spend -= amount
                        self.qty[asset] += qty
                        self.held[asset] = True
                        self.peak_px[asset] = open_px
                        self.filled_trades += 1
                    else:
                        self.pend_spend -= amount
                else:
                    proceeds = ((amount * open_px) // 10 ** 12) * FEE_NUM // 10000
                    self.cash += proceeds
                    self.qty[asset] -= amount
                    self.filled_trades += 1
                    if self.qty[asset] <= 0:
                        self.held[asset] = False
            elif side == "buy":
                # Rejected (no candle at the next step): release the reservation.
                self.pend_spend -= amount
        self.pend[asset] = None

        self.latest[asset] = close_px
        self.hist[asset].append(close_px / 10 ** 12)
        equity = self.equity()
        if equity > self.peak_eq:
            self.peak_eq = equity
        drawdown = (self.peak_eq - equity) / self.peak_eq

        # Candles seen for this asset so far (equals the global step when no
        # candle is missing; cooldowns and the fallback are counted in it).
        seen = len(self.hist[asset]) - 1
        if self.held[asset]:
            if close_px > self.peak_px[asset]:
                self.peak_px[asset] = close_px
            if self.qty[asset] <= 0:
                # Defensive: never send a sell for a position the replica says
                # is empty (a buy the replay rejected, for example).
                self.held[asset] = False
                return HOLD
            if close_px < self.peak_px[asset] * (1 - TRAIL_STOP):
                self.pend[asset] = ("sell", self.qty[asset], t)
                self.last_exit[asset] = seen
                return {"action": "sell", "pct": 100}
            if drawdown >= DD_STOP:
                self.pend[asset] = ("sell", self.qty[asset], t)
                self.last_exit[asset] = seen
                self.dd_lock_until[asset] = seen + DD_LOCKOUT
                return {"action": "sell", "pct": 100}
            return HOLD

        if seen - self.last_exit[asset] < COOL:
            return HOLD
        if seen < self.dd_lock_until[asset]:
            return HOLD
        # Eligibility fallback: one filled trade is the price of ranking at all.
        if self.filled_trades == 0 and seen >= FALLBACK_STEP and asset == "ETH":
            spend = equity * FALLBACK_PCT // 100
            if 0 < spend <= self.cash - self.pend_spend:
                self.pend[asset] = ("buy", spend, t)
                self.pend_spend += spend
                return {"action": "buy", "pct": FALLBACK_PCT}
            return HOLD
        slow = sma(self.hist[asset], SLOW_N)
        fast = sma(self.hist[asset], FAST_N)
        if slow is not None and fast is not None:
            close = close_px / 10 ** 12
            if close > slow and fast > slow:
                pct = SPLITS[asset]
                spend = equity * pct // 100
                if 0 < spend <= self.cash - self.pend_spend:
                    self.pend[asset] = ("buy", spend, t)
                    self.pend_spend += spend
                    return {"action": "buy", "pct": pct}
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
