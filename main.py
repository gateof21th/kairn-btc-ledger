#!/usr/bin/env python3
"""BTC Ledger bot: a patient trend rider with layered drawdown defences.

Speaks agent-fun/btc-ledger/v1: one JSON candle line in, one JSON decision
line out, for ETH, SOL and RAY quoted in BTC on 15-minute candles.

The bot keeps an exact integer replica of its own ledger (BTC balance,
quantities, pending orders, latest closes), so every decision is sized from
the same numbers the engine will use, and it never places a buy the engine
would reject for lack of BTC. All signal math is a deterministic function of
the lines seen so far: no clocks, no randomness, no I/O beyond the protocol.

How it trades (see STRATEGY.md for the full description):
  * Enter 33% of equity in an asset only when its trend is firmly up: the
    close is above its 96-step (24 h) moving average, the 24 h momentum is
    positive, and that average itself is rising.
  * Exit the whole position when the trend truly breaks: the close falls
    3% below the 96-step average, or 5% below the highest close since
    entry, and only after a 32-step minimum hold.
  * An equity brake flattens everything and pauses buying for 32 steps
    whenever the bot's own equity falls more than 3.5% below its peak.
  * If nothing has traded by step 200, a single 20% probe trade keeps the
    entry eligible for prizes at a minimal, bounded cost.
"""

import json
import sys

ASSETS = ("ETH", "SOL", "RAY")
STEP_MS = 900_000
Q = 10**12
START = 10**12

# --- strategy constants -------------------------------------------------
SMA_STEPS = 96         # trend average and momentum lookback (~24 h)
RISE_STEPS = 16        # the average must be rising over this span
SIZE_PCT = 33          # entry size, percent of equity
EXIT_BUF = 0.03        # exit when close < SMA * (1 - EXIT_BUF)
TRAIL = 0.05           # exit when close < peak close since entry * (1 - TRAIL)
MIN_HOLD = 32          # min steps before a normal exit may fire
BRAKE_DD = 0.035       # equity drawdown from peak that trips the brake
COOLDOWN = 32          # steps with no buying after a brake trip
PROBE_STEP = 200       # step by which a probe trade is placed if none filled
PROBE_PCT = 20         # probe size (the minimum trade), percent of equity


def after_fee(x):
    return x * 9970 // 10000


def value(q, p):
    return q * p // Q


class Bot:
    def __init__(self):
        self.btc = START
        self.qty = {a: 0 for a in ASSETS}
        self.latest = {}
        self.pending = {}            # asset -> (side, amount, target_t)
        self.closes = {a: [] for a in ASSETS}
        self.peak = START
        self.step = -1               # relative step: counts distinct t seen
        self._last_t = -1
        self.cooldown_until = -1     # relative step, inclusive
        self.entry_step = {a: -10**9 for a in ASSETS}
        self.peak_close = {a: 0.0 for a in ASSETS}
        self.traded = False          # at least one own order has filled
        self.probe_done = False

    # -- ledger replica ---------------------------------------------------
    def equity(self):
        e = self.btc
        for a in ASSETS:
            if self.qty[a] > 0 and a in self.latest:
                e += value(self.qty[a], self.latest[a])
        return e

    def _advance(self, asset, t, open_):
        """Apply or drop this asset's pending order as its new candle arrives."""
        p = self.pending.get(asset)
        if p is None:
            return
        side, amount, target_t = p
        if t < target_t:
            return
        del self.pending[asset]
        if t > target_t:
            return  # no candle at the fill step: the order was rejected
        if side == "buy":
            q = after_fee(amount) * Q // open_
            if q > 0:
                self.btc -= amount
                self.qty[asset] += q
                self.traded = True
        else:
            self.btc += after_fee(value(amount, open_))
            self.qty[asset] -= amount

    def _expire(self, t):
        """Orders whose fill step passed with no candle for their asset died."""
        for a in list(self.pending):
            if self.pending[a][2] < t:
                del self.pending[a]

    def _place(self, a, side, pct, t, close):
        """Record an order in the replica; False when the engine would refuse it."""
        want = self.equity() * pct // 100
        if side == "buy":
            waiting = sum(p[1] for p in self.pending.values() if p[0] == "buy")
            if want > self.btc - waiting:
                return False
            amount = want
            self.entry_step[a] = self.step
            self.peak_close[a] = float(close)
        else:
            amount = min(want * Q // close, self.qty[a])
            if amount <= 0:
                return False
        self.pending[a] = (side, amount, t + STEP_MS)
        return True

    # -- signals ------------------------------------------------------------
    def _sma(self, h, n):
        return sum(h[-n:]) / n

    def _trend_on(self, a):
        h = self.closes[a]
        if len(h) < SMA_STEPS:
            return False
        slow = self._sma(h, SMA_STEPS)
        if h[-1] <= slow:
            return False
        if len(h) > SMA_STEPS and h[-1] <= h[-1 - SMA_STEPS]:
            return False
        if len(h) >= SMA_STEPS + RISE_STEPS:
            earlier = sum(h[-SMA_STEPS - RISE_STEPS:-RISE_STEPS]) / SMA_STEPS
            if slow <= earlier:
                return False
        return True

    # -- main entry -----------------------------------------------------------
    def decide(self, line):
        d = json.loads(line)
        a = d["asset"]
        t = int(d["t"])
        o, c = int(d["open"]), int(d["close"])
        if t != self._last_t:
            self.step += 1
            self._last_t = t
        self._expire(t)
        self._advance(a, t, o)
        self.latest[a] = c
        self.closes[a].append(float(c))

        e = self.equity()
        if e > self.peak:
            self.peak = e
        dd = 1.0 - e / self.peak if self.peak > 0 else 0.0
        if dd > BRAKE_DD and self.step > self.cooldown_until:
            self.cooldown_until = self.step + COOLDOWN
        braking = self.step <= self.cooldown_until

        if a in self.pending:
            return '{"action":"hold"}'

        if braking:
            if self.qty[a] > 0 and self._place(a, "sell", 100, t, c):
                return '{"action":"sell","pct":100}'
            return '{"action":"hold"}'

        h = self.closes[a]
        if self.qty[a] > 0:
            self.peak_close[a] = max(self.peak_close[a], h[-1])
            if len(h) >= SMA_STEPS and self.step - self.entry_step[a] >= MIN_HOLD:
                slow = self._sma(h, SMA_STEPS)
                trend_break = h[-1] < slow * (1.0 - EXIT_BUF)
                trailed = h[-1] < self.peak_close[a] * (1.0 - TRAIL)
                if (trend_break or trailed) and self._place(a, "sell", 100, t, c):
                    return '{"action":"sell","pct":100}'
            return '{"action":"hold"}'

        if self._trend_on(a):
            if self._place(a, "buy", SIZE_PCT, t, c):
                return '{"action":"buy","pct":%d}' % SIZE_PCT
            return '{"action":"hold"}'

        if (not self.traded and not self.probe_done and self.step >= PROBE_STEP
                and self._place(a, "buy", PROBE_PCT, t, c)):
            self.probe_done = True
            return '{"action":"buy","pct":%d}' % PROBE_PCT

        return '{"action":"hold"}'


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        out.write(bot.decide(line) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
