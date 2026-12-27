"""The acceptance cases from the frozen rulebook."""
import numpy as np
import pytest

from trader import engine, signals
from .fixtures import B, CONTACT, PARAMS, PLAN, bar, book, history, panel


def breakout(**k):
    p = panel(history(**k))
    return signals.new_plans(p, signals.Weeks(p.dates), len(p.dates) - 1)


def test_close_at_the_level_is_no_breakout():
    assert breakout(last_high=104, last_close=100) == []


def test_breakout_freezes_the_latest_candle_and_levels():
    x, = breakout()
    assert (x["zone_low"], x["zone_high"], x["stop"], x["target"]) == (98, 100, 80, 140)


def test_second_week_above_the_level_is_not_fresh():
    p = panel(history() + [(102, 103, 101, 102.4, 1000)] * 5)
    assert signals.new_plans(p, signals.Weeks(p.dates), len(p.dates) - 1) == []


def test_one_missing_session_or_a_price_break_blocks_the_breakout():
    bars = history()
    bars[200] = (np.nan,) * 5
    p = panel(bars)
    assert signals.new_plans(p, signals.Weeks(p.dates), len(p.dates) - 1) == []
    p = panel(history())
    p.breaks = {"X": {300}}
    assert signals.new_plans(p, signals.Weeks(p.dates), len(p.dates) - 1) == []


def test_zero_width_wick_is_rejected():
    bars = history()
    bars[90 * 5 + 1:90 * 5 + 5] = [(96, 100, 96, 100, 1000)] * 4
    p = panel(bars)
    assert signals.new_plans(p, signals.Weeks(p.dates), len(p.dates) - 1) == []


def test_levels_are_kept_in_prices_as_traded_before_a_later_split():
    p = panel(history())
    p.factor[:] = 0.5
    for k in ("open", "high", "low", "close"):
        setattr(p, k, getattr(p, "raw_" + k) * 0.5)
    x, = signals.new_plans(p, signals.Weeks(p.dates), len(p.dates) - 1)
    assert (x["zone_low"], x["zone_high"], x["stop"], x["target"]) == (98, 100, 80, 140)


def look(o, h, l, c, week_final=False, universe=("X",), plans=None):
    p = panel([(110, 111, 109, 110, 1000)] * 30 + [(o, h, l, c, 1000)], start="2026-01-05")
    return signals.advance(p, plans or [dict(PLAN)], 30, week_final, set(universe))


def test_first_touch_uses_up_the_plan():
    keep, contact, _ = look(98.5, 99, 97, 98)
    assert not keep and contact[0]["symbol"] == "X" and contact[0]["volume_ratio"] == 1.0


@pytest.mark.parametrize("o,h,l,c,final,why", [(139, 141, 99, 120, False, "target"), (82, 83, 78, 79, True, "stop")])
def test_plan_dies_at_target_or_weekly_stop(o, h, l, c, final, why):
    keep, contact, gone = look(o, h, l, c, final)
    assert not keep and not contact and why in gone[0]["reason"]


def test_gap_through_the_zone_is_not_a_touch():
    assert len(look(96, 97, 95, 96)[0]) == 1


def test_touch_outside_the_top_500_is_consumed():
    keep, contact, gone = look(98.5, 99, 97, 98, universe=())
    assert not keep and not contact and "top 500" in gone[0]["reason"]


def test_oldest_plan_wins_on_the_same_day():
    _, contact, gone = look(98.5, 99, 97, 98, plans=[{**PLAN, "id": "X:2", "breakout": "2026-01-09"}, dict(PLAN)])
    assert [c["id"] for c in contact] == ["X:1"] and gone[0]["plan"] == "X:2"


def test_breakout_week_cannot_be_its_own_retest():
    keep, contact, _ = look(98.5, 99, 97, 98, plans=[{**PLAN, "breakout": str(panel([(1,) * 5] * 31, start="2026-01-05").dates[30].date())}])
    assert len(keep) == 1 and not contact


def test_open_outside_the_zone_is_rejected_once():
    b = book()
    tr, sk = engine.step(b, "2026-01-09", {"X": bar(101)}, [CONTACT], False)
    assert not tr and "outside the zone" in sk[0]["reason"]


def test_volume_cap_and_200_day_rule():
    assert engine.passes(B, {**CONTACT, "volume_ratio": 110000 / 100000}) is None
    assert engine.passes(B, {**CONTACT, "volume_ratio": 110001 / 100000})
    assert engine.passes(B, {**CONTACT, "volume_ratio": None})
    assert engine.passes(PARAMS, {**CONTACT, "volume_ratio": None, "above_200dma": False}) is None
    assert engine.passes({**B, "above_200dma": True}, {**CONTACT, "above_200dma": False})


def bought(params=PARAMS):
    b = book(params)
    engine.step(b, "2026-01-09", {"X": bar(100)}, [CONTACT], False)
    return b


def test_full_life_of_the_worked_example():
    b = bought()
    x = b["positions"]["X"]
    assert x["qty"] == 249 and 1000000 - b["cash"] == pytest.approx(24949.80)
    engine.step(b, "2026-01-12", {"X": bar(139, 143, 138, 139)}, [], False)
    assert x["activated"] is None
    engine.step(b, "2026-01-13", {"X": bar(139, 141, 138, 140)}, [], False)
    assert x["peak"] == 140 and x["queue"] == "partial"
    tr, _ = engine.step(b, "2026-01-14", {"X": bar(142, c=158)}, [], False)
    assert tr[0]["qty"] == 62 and x["qty"] == 187 and x["peak"] == 140
    engine.step(b, "2026-01-16", {"X": bar(150)}, [], True)
    assert x["peak"] == 150 and engine.threshold(PARAMS, x) == 135
    engine.step(b, "2026-01-23", {"X": bar(135)}, [], True)
    assert x["queue"] is None
    engine.step(b, "2026-01-30", {"X": bar(134)}, [], True)
    tr, _ = engine.step(b, "2026-02-02", {"X": bar(132)}, [], False)
    assert tr[0]["closed"] and b["cash"] - 1000000 == pytest.approx(8471.224) and not b["positions"]


def test_stop_fills_at_the_gap_and_intraday_breach_does_nothing():
    b = bought()
    engine.step(b, "2026-01-12", {"X": bar(82, 83, 70, 81)}, [], True)
    assert b["positions"]["X"]["queue"] is None
    engine.step(b, "2026-01-19", {"X": bar(79)}, [], True)
    tr, _ = engine.step(b, "2026-01-20", {"X": bar(72)}, [], False)
    assert tr[0]["price"] == 72 and tr[0]["qty"] == 249


def test_full_exit_overrides_a_waiting_partial():
    b = bought()
    engine.step(b, "2026-01-13", {"X": bar(140)}, [], False)
    engine.step(b, "2026-01-16", {"X": (125.0, 125.0, 125.0, 125.0)}, [], True)  # locked all day: the partial could not be sold
    tr, _ = engine.step(b, "2026-01-19", {"X": bar(124)}, [], False)
    assert [t["qty"] for t in tr] == [249] and not b["positions"]


def test_three_affordable_shares_are_skipped():
    b = book()
    c = {**CONTACT, "zone_low": 7000, "zone_high": 8000, "stop": 5000, "target": 12000}
    _, sk = engine.step(b, "2026-01-09", {"X": bar(7500)}, [c], False)
    assert "four shares" in sk[0]["reason"]


def test_last_slot_uses_the_seeded_order_and_survives_a_restart():
    import json
    b = book({**PARAMS, "slots": 1})
    cs = [{**CONTACT, "id": f"{s}:1", "symbol": s} for s in "PQRS"]
    want = "PQRS"[np.random.default_rng(0).permutation(4)[0]]
    b = json.loads(json.dumps(b))
    engine.step(b, "2026-01-09", {s: bar(100) for s in "PQRS"}, cs, False)
    assert list(b["positions"]) == [want]


def test_same_session_twice_is_refused():
    b = bought()
    with pytest.raises(ValueError):
        engine.step(b, "2026-01-09", {"X": bar(100)}, [], False)


def test_split_rescales_shares_levels_and_value():
    b = bought()
    before = b["equity"]
    engine.corporate_action(b, "X", 0.5)
    x = b["positions"]["X"]
    assert x["qty"] == 498 and x["stop"] == 40 and x["target"] == 70 and x["last"] == 50
    assert b["cash"] + x["qty"] * x["last"] == pytest.approx(before)
