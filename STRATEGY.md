# Strategy — BTC Ledger: Trade 3 Assets, Keep the Most BTC

The score is the final BTC multiplied by one minus the worst drawdown of
the equity curve, so this bot is built defence-first: it would rather sit
in BTC than bleed, and it only risks capital while a trend is firmly
established. It trades ETH, SOL and RAY against BTC on 15-minute candles,
at most one decision per candle, and keeps an exact integer replica of its
own ledger (balance, quantities, pending orders) so position sizing always
matches what the engine will compute.

## Entry — patient trend confirmation

An asset becomes a candidate only after 96 of its candles (24 h) are in.
The bot buys 33% of total equity in it when all three hold:

- the close is above the 96-step simple moving average,
- the close is above the close 96 steps earlier (positive 24 h momentum),
- the 96-step average itself is rising versus 16 steps ago (this filters
  bear-market rallies, where price can poke above a still-falling average).

There is no rebalancing and no averaging in or out: one entry per trend,
sized once. At most three positions of 33% can be open, and a buy is never
placed when the replica says the engine would reject it for lack of BTC
(the spend would exceed the BTC balance minus buys still waiting to fill).

## Exit — slow, buffered, and final

A position is sold in full (100%) only after a 32-step minimum hold, and
only when the trend has genuinely broken:

- the close falls more than 3% below the 96-step moving average, or
- the close falls more than 5% below the highest close since entry
  (a trailing stop on the position's own peak).

The wide buffers are deliberate: on the practice window the assets cross a
bare moving average dozens of times, and every round trip costs 0.6% in
fees, so exits that fire on noise are the single biggest way to lose.

## The equity brake

The bot tracks its own equity peak from its replica. If equity falls more
than 3.5% below that peak, every position is sold back to BTC and buying
pauses for 32 steps. The brake ignores the minimum hold: protecting the
drawdown term of the score outranks any single position.

## The probe trade

A prize requires at least one filled trade of the bot's own. If no order
has filled by step 200 of 288, the bot places a single 20% buy (the
minimum trade size) in the asset whose candle it is answering, once. In a
flat market this costs roughly the two 0.3% fees on 20% of equity and
nothing more; in any market with a real trend the probe never fires,
because the trend rules have already traded.

## Determinism

Every decision is a pure function of the candle lines received so far —
integer ledger math plus float signal math in a fixed order. No clocks,
no randomness, no environment access: two runs on the same candles give
byte-identical decisions.

## Practice-window behaviour

On the kit's practice window (2026-12-01 → 2026-12-04) the bot makes
exactly three trades — one 33% entry per asset during the confirmed
uptrend — and finishes at 1.0806 BTC with a worst drawdown of 2.51%,
for a score of 1.0534 BTC (verified with the kit's own `grade-local`).
Stress replays of the same window transformed — mirrored into a
downtrend, shuffled into chop, crashed 15% mid-window, and frozen flat —
score 0.909 / 0.987 / 0.871 / 0.998 respectively: the bot loses a little
when there is nothing to earn, and never blows up.
