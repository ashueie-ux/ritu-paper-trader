"""Synthetic prices. Prior resistance 100, its candle opened 96 and closed 98, 20-week low 80, 52-week low 60 (RULES.md section 8)."""
import types

import numpy as np
import pandas as pd

from trader import engine

PARAMS = {"slots": 40, "partial": 0.25, "trail": 0.10, "volume_cap": None, "above_200dma": False}
B = {**PARAMS, "volume_cap": 1.10}
PLAN = {"id": "X:1", "symbol": "X", "breakout": "2026-01-02", "zone_low": 98.0, "zone_high": 100.0, "stop": 80.0, "target": 140.0, "applied": []}
CONTACT = {**PLAN, "contact": "2026-01-08", "close": 99.0, "volume_ratio": 1.0, "above_200dma": True}


def panel(bars, start="2023-12-04", sym="X"):
    """bars: list of (open, high, low, close, volume) on consecutive weekdays from a Monday."""
    d = pd.bdate_range(start, periods=len(bars))
    a = [np.array([[b[k]] for b in bars], float) for k in range(5)]
    p = types.SimpleNamespace(dates=d, syms=[sym], col={sym: 0}, breaks={}, factors={}, factor=np.ones((len(bars), 1)), index=np.ones(len(bars)))
    p.raw_open, p.raw_high, p.raw_low, p.raw_close, p.raw_volume = a
    p.open, p.high, p.low, p.close, p.volume = (x.copy() for x in a)
    p.traded = np.isfinite(p.raw_close)
    return p


def history(last_high=102.5, last_close=102.0, weeks=106):
    """105 quiet weeks and the breakout week. The level is set twice: an old candle and, later, the 96 to 98 one."""
    out = []
    for w in range(weeks - 1):
        o, h, l, c = 85, 90, 82, 86
        if w == 40:
            o, h, l, c = 90, 100, 85, 91
        if w == 60:
            l = 60
        if w == 90:
            o, h, l, c = 96, 100, 84, 98
        if w == 95:
            l = 80
        out += [(o, h, l, o, 1000)] + [(o, max(o, c), min(o, c), c, 1000)] * 4
    return out + [(90, 95, 88, 94, 1000)] * 4 + [(95, last_high, 94, last_close, 1000)]


def book(params=PARAMS, seed=0):
    return engine.new_book("A", dict(params), 1000000, seed)


def bar(o, h=None, l=None, c=None):
    c = o if c is None else c
    return (o, max(o, c) + 1 if h is None else h, min(o, c) - 1 if l is None else l, c)
