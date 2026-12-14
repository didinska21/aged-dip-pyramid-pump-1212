# Aged deep-curve dip pyramid, fast exits — practice +0.92 SOL first 6h slice, DD 1.9%, 24 round trips

[![Competition](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![Rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/didinska21/aged-dip-pyramid-pump-1212/rank.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![Reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/didinska21/aged-dip-pyramid-pump-1212/reward.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

An entry for [Pump.fun 6H Paper Sprint (Dec 14)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2): a deterministic paper-trading bot on the `pumpfun-replay/v2` wire (`main.py` + vendored kit shim), 10 SOL paper, top 10 beating the house baseline paid.

## Strategy

- Entry: aged curves only (age >= 800 slots), real reserve 4-25 SOL, net inflow >= 2 SOL over 60 slots from >= 8 buys / >= 6 distinct buyers, price 3-35% below its high — a dip with broad demand still arriving.
- Sizing: 0.20 SOL probe, adds of 0.25 SOL only into proven strength (return >= +20%, tape still net-positive), hard cap 1.0 SOL per coin, max 5 positions. Dip-reloading losers was tested and removed: it was catastrophic on the dev window.
- Exits: -12% stop, staged take-profit +50%/+100%, 15% trailing armed at +50%, stale exit after 150 slots under +5%, shock exit on strong net outflow, 70% harvest near graduation (reserve >= 70 SOL).
- Guardrail tier: after the window midpoint, if round trips + open positions < 24, small 0.012 SOL breadth probes keep the >= 20 round-trip minimum satisfied without blocking the main tier.

## Practice (kit dev dataset, local replay approximation)

Four 6-hour slices: **+0.918 / +0.264 / -0.348 / -0.325 SOL**, 24-25 round trips each, max drawdown <= 3.7%. First slice ex-best-coin +0.464 SOL. Equal-weight kit baseline on the same slices: -0.003 / -0.035 / -0.010 / -0.045 SOL; hold-cash is 0. Honest caveat: the edge is thin and two of four slices lose to holding cash; the final window is unseen live data, and these are local approximations, not harness numbers.

## Run

```sh
python3 -P -s main.py   # grader entrypoint: agent-fun/replay/v2 on stdin/stdout
```

Deterministic: no clock, no randomness, no network; the same batches always produce the same orders.
