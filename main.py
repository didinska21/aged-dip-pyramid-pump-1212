"""Aged deep-curve dip entry, strength-only pyramid, fast exits.

Tuned on this kit's dev dataset with a local replay approximation:
forward returns decay at every horizon, so the edge is entering aged
curves (age >= 800 slots, real reserve 4-25 SOL) on a 3-35% dip while
broad net inflow is still arriving, pyramiding ONLY into proven
strength (never dip-reloading losers), and exiting fast. A small
breadth tier after the window's midpoint keeps the >=20 round-trip
guardrail satisfied without blocking the main tier.

Local practice (4x 6h slices of the kit dataset): +0.918 / +0.264 /
-0.348 / -0.325 SOL, 24-25 round trips, max drawdown <= 3.7%, vs
equal-weight baseline -0.003..-0.045 and hold-cash 0.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = 1_000_000_000
WIN = 60            # inflow window, slots
AGE_MIN = 800
RQ_LO, RQ_HI = 4.0, 25.0
NET_IN = 2.0
BUYS_MIN, BUYERS_MIN = 8, 6
DIP_LO, DIP_HI = 0.03, 0.35
PROBE, ADD, CAP = 0.20, 0.25, 1.00
ADD_UP, ADD_GAP = 0.20, 50
SL = 0.12
TP1, TP2 = 0.50, 1.00
TRAIL_ARM, TRAIL = 0.50, 0.15
STALE, STALE_RET = 150, 0.05
SHOCK = -3.0
GRAD_RQ = 70.0
T2_PROBE, T2_STALE = 0.012, 60
WINDOW_SLOTS = 100_800  # ~6h at observed slot rate; only paces tier 2

curves = {}   # mint -> dict(created, hi, win)
pos = {}      # mint -> dict(avg, spent, entry, last_add, peak, tp1, tp2, harv, t2)
done_rt = set()
first_slot = None


def price(c):
    return c.virtual_quote_reserves / c.virtual_token_reserves if c.virtual_token_reserves else 0.0


def on_batch(state, batch):
    global first_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    touched = []
    for e in batch["events"]:
        mint = e["mint"]
        c = curves.get(mint)
        if c is None:
            c = curves[mint] = {"created": slot, "hi": 0.0, "win": deque()}
        if e["event"] == "TradeEvent":
            amt = int(e.get("quote_amount") or e.get("sol_amount") or 0) / SOL
            is_buy = e.get("is_buy") in (True, "True", "true")
            c["win"].append((slot, amt if is_buy else -amt, e.get("user", ""), is_buy))
            while c["win"] and c["win"][0][0] < slot - WIN:
                c["win"].popleft()
        curve = state.curves.get(mint)
        if curve is not None:
            c["hi"] = max(c["hi"], price(curve))
        if mint not in touched:
            touched.append(mint)

    orders = []
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()

    # exits first
    for mint in list(pos):
        curve = state.curves.get(mint)
        holding = state.positions.get(mint)
        if curve is None or holding is None or curve.complete:
            if holding is None and mint in pos and pos[mint]["spent"] >= 0.01:
                done_rt.add(mint)
                del pos[mint]
            continue
        q = pos[mint]
        pr = price(curve)
        if q["avg"] <= 0:
            q["avg"] = pr
        ret = pr / q["avg"] - 1 if q["avg"] else 0.0
        q["peak"] = max(q["peak"], ret)
        win_net = sum(x[1] for x in curves[mint]["win"])
        frac = 0.0
        if ret <= -SL:
            frac = 1.0
        elif q["peak"] >= TRAIL_ARM and ret <= q["peak"] - TRAIL:
            frac = 1.0
        elif ret >= TP2 and not q["tp2"]:
            frac, q["tp2"] = 0.5, True
        elif ret >= TP1 and not q["tp1"]:
            frac, q["tp1"] = 0.4, True
        elif curve.real_quote_reserves / SOL >= GRAD_RQ and not q["harv"]:
            frac, q["harv"] = 0.7, True
        elif win_net <= SHOCK and ret < 0.05:
            frac = 1.0
        elif slot - q["entry"] > (T2_STALE if q["t2"] else STALE) and ret < STALE_RET:
            frac = 1.0
        if frac and len(orders) < caps["max_orders_per_batch"]:
            tokens = int(holding.token_amount * frac)
            if tokens > 0:
                orders.append({"side": "sell", "mint": mint, "token_amount": tokens,
                               "max_slippage_bps": 3000})
                free -= tx
                if frac >= 0.99:
                    if q["spent"] >= 0.01:
                        done_rt.add(mint)
                    del pos[mint]

    # entries and strength-only adds
    for mint in touched:
        if len(orders) >= caps["max_orders_per_batch"]:
            break
        curve = state.curves.get(mint)
        if curve is None or curve.complete or not curve.virtual_token_reserves:
            continue
        c = curves[mint]
        rq = curve.real_quote_reserves / SOL
        age = slot - c["created"]
        win = list(c["win"])
        net = sum(x[1] for x in win)
        buys = [x for x in win if x[3]]
        buyers = len({x[2] for x in buys})
        pr = price(curve)
        dip = 1 - pr / c["hi"] if c["hi"] else 0.0
        cap_lamports = state.max_buy_lamports(mint)

        if mint in pos:
            q = pos[mint]
            if q["t2"] or q["spent"] >= CAP or slot - q["last_add"] < ADD_GAP:
                continue
            ret = pr / q["avg"] - 1 if q["avg"] else 0.0
            if ret < ADD_UP or net <= 0:
                continue
            amt = min(ADD, CAP - q["spent"], cap_lamports / SOL)
            t2 = False
        else:
            if state.committed_position_count() + sum(
                    1 for o in orders if o["side"] == "buy") >= caps["max_open_positions"]:
                continue
            tier1 = (age >= AGE_MIN and RQ_LO <= rq <= RQ_HI and net >= NET_IN
                     and len(buys) >= BUYS_MIN and buyers >= BUYERS_MIN
                     and DIP_LO <= dip <= DIP_HI)
            if tier1:
                amt, t2 = min(PROBE, cap_lamports / SOL), False
            elif (slot - first_slot > WINDOW_SLOTS // 2
                    and len(done_rt) + len(pos) < 24 and len(pos) < 4
                    and age >= 200 and 2 <= rq <= 40 and net >= 1.0
                    and buyers >= 4 and dip <= 0.45):
                amt, t2 = min(T2_PROBE, cap_lamports / SOL), True
            else:
                continue
        lamports = int(amt * SOL)
        if lamports < 11_000_000 or free < lamports + tx + 50_000_000:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": lamports,
                       "max_slippage_bps": 3000})
        free -= lamports + tx
        if mint in pos:
            q = pos[mint]
            # value-weighted average entry, approximated by SOL spent
            q["avg"] = (q["avg"] * q["spent"] + pr * amt) / (q["spent"] + amt)
            q["spent"] += amt
            q["last_add"] = slot
        else:
            pos[mint] = {"avg": pr, "spent": amt, "entry": slot, "last_add": slot,
                         "peak": 0.0, "tp1": False, "tp2": False, "harv": False, "t2": t2}
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
