"""Weekly breakouts, frozen plans and the first retest. RULES.md sections 2 and 3.

All levels are kept in rupees as traded on the session being processed, so they can be compared directly with NSE prices.
Nothing here looks at a session later than the one it is given.
"""
import numpy as np
import pandas as pd

RESISTANCE, STOP, TARGET = 104, 20, 52  # weeks
UNIVERSE, TURNOVER = 500, 126
VOLUME_DAYS = 20


def week_id(day):
    """Number of the Monday-to-Sunday week a date falls in."""
    return (pd.Timestamp(day) - pd.Timestamp("2000-01-03")).days // 7


class Weeks:
    def __init__(self, dates):
        self.id = np.asarray((pd.DatetimeIndex(dates) - pd.Timestamp("2000-01-03")).days // 7)
        self.starts = np.r_[0, np.flatnonzero(np.diff(self.id)) + 1]

    def of(self, t):
        return int(np.searchsorted(self.starts, t, "right")) - 1


def new_plans(p, wk, t, known=()):
    """Fresh weekly breakouts in the completed week whose last session is t.

    A stock needs a valid bar on every session of the 105 weeks before the breakout, and no unexplained price jump in them.
    """
    k = wk.of(t)
    if k < RESISTANCE + 1:
        return []
    a = wk.starts[k - RESISTANCE - 1]
    at = wk.starts[k - RESISTANCE - 1:k + 1] - a
    with np.errstate(invalid="ignore"):
        hi = np.maximum.reduceat(p.high[a:t + 1], at)   # row 0 is week k-105, the last row is week k
        lo = np.minimum.reduceat(p.low[a:t + 1], at)
        wo = p.open[wk.starts[k - RESISTANCE - 1:k + 1]]
        wc = p.close[np.r_[wk.starts[k - RESISTANCE:k + 1] - 1, t]]
        level, before = hi[1:-1].max(axis=0), hi[:-2].max(axis=0)
        fresh = (wc[-1] > level) & (wc[-2] <= before) & np.isfinite(p.close[a:t + 1]).all(axis=0)
    out = []
    for j in np.flatnonzero(fresh):
        sym = p.syms[j]
        pid = f"{sym}:{wk.id[t]}"
        if pid in known or any(a <= g <= t for g in p.breaks.get(sym, ())):
            continue
        ref = RESISTANCE - int(np.argmax(hi[1:-1, j][::-1]))  # row of the latest week that set the level
        zone_low = max(wo[ref, j], wc[ref, j])
        stop = lo[-STOP:, j].min()
        target = 2 * level[j] - lo[-1 - TARGET:-1, j].min()
        if not 0 < stop < zone_low < level[j] < target:
            continue
        f = p.factor[t, j]  # from today's price basis back to the prices traded on session t
        out.append({"id": pid, "symbol": sym, "breakout": str(p.dates[t].date()), "zone_low": float(zone_low / f), "zone_high": float(level[j] / f),
                    "stop": float(stop / f), "target": float(target / f), "applied": []})
    return out


def volume_ratio(p, t, j):
    """Volume on session t against the mean of the 20 sessions before it. None if any of the 21 is missing."""
    v = p.volume[max(0, t - VOLUME_DAYS):t + 1, j]
    if len(v) < VOLUME_DAYS + 1 or not np.isfinite(v).all() or (v <= 0).any():
        return None
    return float(v[-1] / v[:-1].mean())


def above_200dma(p, t, j):
    """Close above the mean of the last 200 closes, that session included. False if any of them is missing."""
    c = p.close[max(0, t - 199):t + 1, j]
    return bool(len(c) == 200 and np.isfinite(c).all() and c[-1] > c.mean())


def advance(p, plans, t, week_final, universe):
    """Check every waiting plan against the finished session t. Returns (still waiting, contacts, retired)."""
    keep, contacts, retired, used = [], [], [], set()
    day = str(p.dates[t].date())
    out = lambda pl, why: retired.append({"date": day, "plan": pl["id"], "symbol": pl["symbol"], "reason": why})
    for pl in sorted(plans, key=lambda x: (x["breakout"], x["symbol"])):
        if pl["breakout"] >= day:
            keep.append(pl)
            continue
        sym = pl["symbol"]
        j = p.col.get(sym)
        if j is None or not p.traded[t, j]:
            out(pl, "no valid price that day")
        elif t in p.breaks.get(sym, ()):
            out(pl, "unexplained price jump")
        elif p.raw_high[t, j] >= pl["target"]:
            out(pl, "reached the target before a retest")
        elif week_final and p.raw_close[t, j] < pl["stop"]:
            out(pl, "weekly close below the stop")
        elif p.raw_low[t, j] <= pl["zone_high"] and p.raw_high[t, j] >= pl["zone_low"]:
            if sym not in universe:
                out(pl, "retest, but not in the top 500")
            elif sym in used:
                out(pl, "an older plan for the same stock had its retest that day")
            else:
                used.add(sym)
                contacts.append({**pl, "contact": day, "close": float(p.raw_close[t, j]), "volume_ratio": volume_ratio(p, t, j),
                                 "above_200dma": above_200dma(p, t, j)})
        else:
            keep.append(pl)
    return keep, contacts, retired


def refresh_index(dates, t):
    """Index of the first session of the half-year that session t belongs to."""
    d = dates[t]
    return int(dates.searchsorted(pd.Timestamp(d.year, 1 if d.month < 7 else 7, 1)))


def rank_universe(p, first):
    """Top 500 by median daily traded value over the 126 sessions before `first`. Ties go alphabetically."""
    if first < TURNOVER:
        raise ValueError(f"Only {first} sessions before {p.dates[first].date() if first < len(p.dates) else 'the refresh'}, {TURNOVER} needed")
    v = np.nan_to_num(p.raw_close[first - TURNOVER:first] * p.raw_volume[first - TURNOVER:first])
    m = np.median(v, axis=0)
    order = sorted(range(len(p.syms)), key=lambda j: (-m[j], p.syms[j]))[:UNIVERSE]
    return [(p.syms[j], float(m[j])) for j in order if m[j] > 0]
