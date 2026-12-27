"""Runs finished sessions through the signals and the books, in order. Used by the evening run and by the auditor's replay.

Nothing here reads or writes a file, so the same prices always give the same ledger.
"""
import numpy as np

from . import engine, signals


def start_state(cfg, watch):
    books = {b["id"]: engine.new_book(b["id"], b["params"], cfg["capital"]) for b in cfg["books"]}
    return {"last": cfg["start_after"], "books": books, "plans": watch["plans"], "contacts": watch["contacts"], "final_week": watch.get("final_week")}


def bars_on(p, t):
    return {p.syms[j]: tuple(float(x[t, j]) for x in (p.raw_open, p.raw_high, p.raw_low, p.raw_close)) for j in np.flatnonzero(p.traded[t])}


def _actions(state, day, adjustments, alerts):
    """Move frozen levels, shares and costs onto the new price basis when a split or bonus takes effect."""
    mine = {x["symbol"] for x in state["plans"] + state["contacts"]} | {s for b in state["books"].values() for s in b["positions"]}
    for a in adjustments[adjustments.symbol.isin(mine)].itertuples():
        when = str(a.date)
        if a.kind == "unexplained" or a.factor == 1 or when > day:
            continue
        for pl in state["plans"] + state["contacts"]:
            if pl["symbol"] == a.symbol and when > pl["breakout"] and when not in pl["applied"]:
                engine.rescale(pl, a.factor, ("zone_low", "zone_high", "stop", "target", "close"))
                pl["applied"].append(when)
        for b in state["books"].values():
            x = b["positions"].get(a.symbol)
            if x and when > x["entry_date"] and when not in x["applied"]:
                engine.corporate_action(b, a.symbol, a.factor, late=b["last_date"] is not None and when <= b["last_date"])
                x["applied"].append(when)
                alerts.append(f"Book {b['id']}: {a.symbol} {a.kind} on {when} applied to the holding, price factor {a.factor:.4g}")


def run(p, state, days, adjustments, universe_for, next_session, halts):
    """Process every session in `days`. Yields one record per session.

    universe_for(t) gives the dated top 500, halts(day) gives (halt_buys, halt_all) and next_session is the first
    trading day after the newest stored session.
    """
    wk = signals.Weeks(p.dates)
    index = {str(d.date()): t for t, d in enumerate(p.dates)}
    for day in days:
        t = index[day]
        ahead = str(p.dates[t + 1].date()) if t + 1 < len(p.dates) else next_session
        final = signals.week_id(ahead) != wk.id[t]
        rec = {"date": day, "week_final": final, "trades": [], "skips": [], "retired": [], "contacts": [], "plans": [], "alerts": [], "moves": {}}
        if state["final_week"] == int(wk.id[t]):
            rec["alerts"].append(f"{day} was an extra session in a week that had already been closed. The week was closed again. Add such days to special_sessions.")
        if t > 0 and state["last"] == str(p.dates[t - 1].date()) and wk.id[t] != wk.id[t - 1] != state["final_week"]:
            # an unplanned holiday: the calendar expected one more session, so last week is closed now, before today's open
            for b in state["books"].values():
                engine.close_week(b)
            state["plans"] = [x for x in state["plans"] if x["breakout"] >= state["last"] or p.raw_close[t - 1, p.col[x["symbol"]]] >= x["stop"]]
            rec["plans"] += signals.new_plans(p, wk, t - 1, {x["id"] for x in state["plans"]})
            state["plans"] = state["plans"] + rec["plans"]
            rec["alerts"].append(f"The week of {state['last']} ended earlier than the calendar said. It was closed before processing {day}.")
        _actions(state, day, adjustments, rec["alerts"])
        live = [c for c in state["contacts"] if t > 0 and c["contact"] == str(p.dates[t - 1].date())]
        bars, (hb, ha) = bars_on(p, t), halts(day)
        for b in state["books"].values():
            before = b["equity"]
            tr, sk = engine.step(b, day, bars, live, final, hb, ha)
            rec["trades"] += tr
            rec["skips"] += sk
            rec["moves"][b["id"]] = b["equity"] / before - 1
        state["plans"], state["contacts"], rec["retired"] = signals.advance(p, state["plans"], t, final, universe_for(t))
        rec["contacts"] = list(state["contacts"])
        if final:
            fresh = signals.new_plans(p, wk, t, {x["id"] for x in state["plans"]})
            rec["plans"] = rec["plans"] + fresh
            state["plans"] = state["plans"] + fresh
            state["final_week"] = int(wk.id[t])
        state["last"] = day
        rec["halt"] = int(hb or ha)
        yield rec
