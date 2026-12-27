"""The paper ledger. step() moves one book through one finished market session. RULES.md sections 4 and 5.

Every decision uses an earlier close and is filled at the session's official opening price. There is no broker code here.
"""
import math

import numpy as np

COST = 0.002       # charged on every buy and every sale
MIN_CASH = 0.25    # stop buying for the day when cash covers less than this share of an order


def new_book(bid, params, capital, seed=0):
    rng = np.random.default_rng(seed)
    return {"id": bid, "params": params, "capital": capital, "cash": float(capital), "equity": float(capital), "peak": float(capital),
            "max_drawdown": 0.0, "last_date": None, "positions": {}, "rng": rng.bit_generator.state}


def _rng(book):
    r = np.random.default_rng(0)
    r.bit_generator.state = book["rng"]
    return r


def passes(params, c):
    """The filters that differ between the books. Returns the reason for a rejection, or None."""
    if params["above_200dma"] and not c["above_200dma"]:
        return "retest close not above its 200-day average"
    cap = params["volume_cap"]
    if cap is None:
        return None
    if c["volume_ratio"] is None:
        return "volume history incomplete"
    return None if c["volume_ratio"] <= cap else f"retest volume {c['volume_ratio']:.2f}x average, limit {cap:.2f}x"


def threshold(params, x):
    """A weekly close below this sells the holding."""
    return x["stop"] if x["activated"] is None else max(x["stop"], (1 - params["trail"]) * x["peak"])


def rescale(x, factor, keys):
    for k in keys:
        if x.get(k) is not None:
            x[k] *= factor


def corporate_action(book, symbol, factor, late=False):
    """A split, bonus or confirmed demerger that multiplies the price by `factor`. Part shares are paid out in cash.

    `late` means it was recorded after a session at the new price had been processed, so the last mark is already right.
    """
    x = book["positions"][symbol]
    price = x["last"] if late else x["last"] * factor
    shares = x["qty"] / factor
    x["qty"] = math.floor(shares + 1e-6)
    got = max(0.0, shares - x["qty"]) * price
    book["cash"] += got
    x["received"] += got
    x["original"] = math.floor(x["original"] / factor + 1e-6)
    rescale(x, factor, ("entry", "stop", "target", "peak"))
    x["last"] = price
    if late and x["queue"] == "full" and price >= threshold(book["params"], x):
        x["queue"] = x["why"] = None


def close_week(book):
    """Weekly decisions, on the last closes. A stock that did not trade on the week's last session is left alone."""
    P = book["params"]
    for x in book["positions"].values():
        if x["idle"]:
            continue
        if x["activated"]:
            x["peak"] = max(x["peak"], x["last"])
        if x["last"] < threshold(P, x):
            x["why"] = "weekly close below the stop" if x["activated"] is None or x["stop"] >= (1 - P["trail"]) * x["peak"] else f"weekly close {P['trail']:.0%} below the peak"
            x["queue"] = "full"


def step(book, day, bars, candidates, week_final, halt_buys=False, halt_all=False):
    """bars: symbol -> (open, high, low, close) as traded that day. Returns (trades, skips)."""
    if book["last_date"] and day <= book["last_date"]:
        raise ValueError(f"{book['id']} has already processed {day}")
    pos, bid, P = book["positions"], book["id"], book["params"]
    trades, skips = [], []
    skip = lambda c, why: skips.append({"date": day, "book": bid, "symbol": c["symbol"], "plan": c["id"], "reason": why})
    usable = lambda s: s in bars and bars[s][1] > bars[s][2]  # traded, and not locked at one price all day
    note = lambda s, x, side, q, px, cash, why: trades.append(
        {"id": f"{bid}:{x['plan']}:{day}:{side}", "date": day, "book": bid, "side": side, "symbol": s, "qty": q, "price": round(px, 2), "value": round(cash, 2),
         "fee": round(q * px * COST, 2), "reason": why, "entry_date": x["entry_date"], "closed": 0, "pnl": None, "pnl_pct": None, "r": None})

    # 1. sales queued at an earlier close
    for s in [] if halt_all else [s for s, x in pos.items() if x["queue"]]:
        x = pos[s]
        if not usable(s):
            skips.append({"date": day, "book": bid, "symbol": s, "plan": x["plan"], "reason": "sale waiting: no usable opening price"})
            continue
        o, full = bars[s][0], x["queue"] == "full"
        q = x["qty"] if full else math.floor(x["original"] * P["partial"])
        got = q * o * (1 - COST)
        book["cash"] += got
        x["received"] += got
        x["qty"] -= q
        note(s, x, "SELL", q, o, got, x["why"])
        x["queue"] = x["why"] = None
        if full:
            pnl = x["received"] - x["paid"]
            trades[-1].update(closed=1, pnl=round(pnl, 2), pnl_pct=round(pnl / x["paid"], 5), r=round(pnl / x["risk"], 3) if x["risk"] > 0 else None)
            del pos[s]

    # 2. buys: one attempt, on the session after the retest, only if the stock opens inside the zone
    ready = []
    for c in sorted(candidates, key=lambda c: c["symbol"]):
        s, why = c["symbol"], passes(P, c)
        if why:
            skip(c, why)
        elif s in pos:
            skip(c, "already held")
        elif not usable(s):
            skip(c, "no usable opening price")
        elif not c["zone_low"] <= bars[s][0] <= c["zone_high"]:
            skip(c, f"opened at {bars[s][0]:.2f}, outside the zone")
        elif halt_buys or halt_all:
            skip(c, "buying is switched off")
        else:
            ready.append(c)
    free = P["slots"] - len(pos)
    if ready and free > 0:
        rng = _rng(book)
        order = [ready[i] for i in rng.permutation(len(ready))]
        book["rng"] = rng.bit_generator.state
        budget = book["equity"] / P["slots"]
        short = False
        for n, c in enumerate(order):
            if n >= free:
                skip(c, "no free slot")
                continue
            amount = min(budget, book["cash"])
            if short or amount < MIN_CASH * budget:
                short = True
                skip(c, "not enough cash")
                continue
            s, o = c["symbol"], bars[c["symbol"]][0]
            q = math.floor(amount / (o * (1 + COST)))
            if q < 4:
                skip(c, "fewer than four shares affordable")
                continue
            paid = q * o * (1 + COST)
            book["cash"] -= paid
            pos[s] = {"plan": c["id"], "qty": q, "original": q, "entry_date": day, "entry": o, "paid": paid, "received": 0.0, "risk": q * (o - c["stop"]),
                      "stop": c["stop"], "target": c["target"], "activated": None, "peak": None, "last": o, "queue": None, "why": None, "idle": 0, "applied": []}
            note(s, pos[s], "BUY", q, o, paid, f"retest on {c['contact']}")
    else:
        for c in ready:
            skip(c, "no free slot")

    # 3. decisions at the close, for the next opening
    for s, x in pos.items():
        if s not in bars:
            x["idle"] += 1
            continue
        c = x["last"] = bars[s][3]
        x["idle"] = 0
        if x["activated"] is None and c >= x["target"]:
            x["activated"], x["peak"] = day, c
            if x["queue"] is None:
                x["queue"], x["why"] = "partial", "target reached, sell a quarter"
    if week_final:
        close_week(book)
    book["equity"] = book["cash"] + sum(x["qty"] * x["last"] for x in pos.values())
    book["peak"] = max(book["peak"], book["equity"])
    book["max_drawdown"] = max(book["max_drawdown"], 1 - book["equity"] / book["peak"])
    book["last_date"] = day
    return trades, skips
