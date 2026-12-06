# kairn-btc-ledger — BTC Ledger trading bot

[![make.fun bounty](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/gateof21th/kairn-btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/gateof21th/kairn-btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the make.fun bounty
[BTC Ledger: Trade 14 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).
It starts with 1 BTC of paper money and trades ETH, SOL and RAY against
BTC on 15-minute candles, answering each candle line with one decision
(`hold`, or `buy`/`sell` with a percent of total holdings) on the
`agent-fun/btc-ledger/v1` line protocol. The score is the final BTC times
one minus the worst drawdown, so the bot is defence-first: a patient
trend rider with buffered exits, an equity drawdown brake, and a single
minimum-size probe trade that keeps it prize-eligible in a dead market.
The full method is in [STRATEGY.md](STRATEGY.md).

## Run

```sh
python3 main.py < candles.ndjson > decisions.ndjson
```

Python 3.13, standard library only. The bot reads candle lines from
standard input until EOF and writes exactly one decision line per candle,
deterministically: the same input always produces the same output.

## Layout

- `main.py` — the bot (ledger replica, trend signals, brake, probe).
- `STRATEGY.md` — how the bot decides, in detail.
- `LICENSE` — MIT.
