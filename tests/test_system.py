"""Ledger replay, records, review lock, data parsing."""
import copy, json

import pandas as pd
import pytest

from trader import data, ledger, records, report, review, risk, run, status
from .fixtures import B, PARAMS, bar, book, history, panel

CFG = {"capital": 1000000, "start_after": "", "books": [{"id": "A", "params": PARAMS}, {"id": "B", "params": B}]}
NONE = pd.DataFrame(columns=["symbol", "date", "factor", "kind", "source"])


def world():
    after = [(103, 104, 101, 103, 1000)] * 5 + [(101, 102, 99, 99.5, 900), (99, 101, 98, 100, 1000), (100, 141, 99, 140, 1000), (141, 150, 140, 149, 1000), (149, 151, 148, 150, 1000)]
    after += [(150, 151, 133, 134, 1000)] * 5 + [(132, 133, 131, 132, 1000)] * 2
    p = panel(history() + after)
    days = [str(d.date()) for d in p.dates]
    return p, days, {**CFG, "start_after": days[525]}


def go(p, days, cfg, state=None, adj=NONE, nxt="2030-01-01"):
    state = state or ledger.start_state(cfg, {"plans": [], "contacts": []})
    recs = list(ledger.run(p, state, [d for d in days if d > state["last"]], adj, lambda t: {"X"}, nxt, lambda d: (False, False)))
    return state, recs


def test_breakout_to_exit_through_the_whole_pipeline():
    p, days, cfg = world()
    s, recs = go(p, days, cfg)
    t = [(x["book"], x["side"], x["price"], x["reason"].split(",")[0]) for r in recs for x in r["trades"]]
    assert t == [("A", "BUY", 99, f"retest on {days[535]}"), ("B", "BUY", 99, f"retest on {days[535]}"), ("A", "SELL", 141, "target reached"), ("B", "SELL", 141, "target reached"),
                 ("A", "SELL", 132, "weekly close 10% below the peak"), ("B", "SELL", 132, "weekly close 10% below the peak")]


def test_later_prices_never_change_earlier_decisions():
    p, days, cfg = world()
    _, whole = go(p, days, cfg)
    for cut in range(531, len(days)):
        q = panel([tuple(float(a[t, 0]) for a in (p.raw_open, p.raw_high, p.raw_low, p.raw_close, p.raw_volume)) for t in range(cut)])
        _, part = go(q, days[:cut], cfg, nxt=days[cut])
        assert part == whole[:len(part)]


def test_stopping_and_restarting_gives_the_same_ledger():
    p, days, cfg = world()
    whole, _ = go(p, days, cfg)
    s = ledger.start_state(cfg, {"plans": [], "contacts": []})
    for d in [d for d in days if d > s["last"]]:
        s = json.loads(json.dumps(s))
        list(ledger.run(p, s, [d], NONE, lambda t: {"X"}, "2030-01-01", lambda d: (False, False)))
    assert s == json.loads(json.dumps(whole))


def test_split_during_a_waiting_plan_and_a_holding():
    p, days, cfg = world()
    want, _ = go(p, days, cfg)
    q = copy.deepcopy(p)
    k = 537  # the split takes effect while the stock is held
    for f in ("raw_open", "raw_high", "raw_low", "raw_close"):
        getattr(q, f)[k:] /= 2
    q.factor[:k] = 0.5
    for f in ("open", "high", "low", "close"):
        setattr(q, f, getattr(q, "raw_" + f) * q.factor)
    adj = pd.DataFrame([("X", days[k], 0.5, "split", "test")], columns=NONE.columns)
    got, _ = go(q, days, cfg, adj=adj)
    assert got["books"]["A"]["cash"] == pytest.approx(want["books"]["A"]["cash"], abs=150)  # a quarter of an odd holding rounds differently


def test_holiday_shortens_the_week():
    p, days, cfg = world()
    s = ledger.start_state(cfg, {"plans": [], "contacts": []})
    q = panel([tuple(float(a[t, 0]) for a in (p.raw_open, p.raw_high, p.raw_low, p.raw_close, p.raw_volume)) for t in range(526, 530)], start="2025-12-15")
    recs = list(ledger.run(q, {**s, "last": "2025-12-14"}, [str(d.date()) for d in q.dates], NONE, lambda t: set(), "2025-12-22", lambda d: (False, False)))
    assert [r["week_final"] for r in recs] == [False, False, False, True]  # Friday is a holiday


def test_unplanned_holiday_closes_the_week_before_the_next_open():
    p, days, cfg = world()
    keep = [t for t in range(len(days)) if t not in (529, 539)]  # two Fridays nobody expected to lose
    q = panel([(1,) * 5] * len(keep))
    for f in ("raw_open", "raw_high", "raw_low", "raw_close", "raw_volume", "open", "high", "low", "close", "volume", "traded", "factor"):
        setattr(q, f, getattr(p, f)[keep])
    q.dates, d = p.dates[keep], [days[t] for t in keep]
    planned, _ = go(q, d, cfg)
    s = ledger.start_state(cfg, {"plans": [], "contacts": []})
    for i, day in enumerate(d):
        if day > s["last"]:
            r = panel([(1,) * 5] * (i + 1))
            for f in ("raw_open", "raw_high", "raw_low", "raw_close", "raw_volume", "open", "high", "low", "close", "volume", "traded", "factor"):
                setattr(r, f, getattr(q, f)[:i + 1])
            r.dates = q.dates[:i + 1]
            wrong = str((q.dates[i] + pd.offsets.BDay(1)).date())  # what a calendar without the holiday would say
            list(ledger.run(r, s, [day], NONE, lambda t: {"X"}, wrong, lambda d: (False, False)))
    assert {k: v["cash"] for k, v in s["books"].items()} == {k: v["cash"] for k, v in planned["books"].items()}
    assert planned["books"]["A"]["cash"] != 1000000 and s["plans"] == planned["plans"]


def test_nse_wording():
    assert data.purpose_factor("BONUS 2:1") == pytest.approx(1 / 3)
    assert data.purpose_factor("FVSPLT FRM RS 5 TO RE 1") == pytest.approx(0.2)
    assert data.purpose_factor("INTERIM DIVIDEND - RS 5") is None


def test_risk_limits():
    lim = json.loads((data.ROOT / "config" / "limits.json").read_text())
    b = book()
    assert risk.must_halt("A", 0.01, b, lim, "d") is None
    assert "one day" in risk.must_halt("A", -0.13, b, lim, "d")
    b["equity"] = 680000
    assert "retirement" in risk.must_halt("A", 0, b, lim, "d")


def test_proposals_are_locked_until_the_paper_gate(monkeypatch, tmp_path):
    monkeypatch.setattr(review, "LOG", tmp_path / "log.csv")
    monkeypatch.setattr(review, "unlocked", lambda: False)
    with pytest.raises(SystemExit, match="LOCKED"):
        review.propose("D", "B", "trail=0.12", "x", "2027-01-03")
    assert not (tmp_path / "log.csv").exists()


def test_paper_gate_needs_all_three(monkeypatch):
    n = 63
    eq = pd.DataFrame({"date": range(n), "book": "B", "equity": 1000000.0})
    tr = pd.DataFrame({"book": "B", "closed": 1, "pnl": [1.0] * 30, "r": 0.5, "pnl_pct": 0.1})
    monkeypatch.setattr(review, "_table", lambda name, cols: eq if name == "equity" else tr)
    assert review.unlocked()
    monkeypatch.setattr(review, "_table", lambda name, cols: eq if name == "equity" else tr.head(29))
    assert not review.unlocked()
    eq.loc[40:, "equity"] = 500000.0
    monkeypatch.setattr(review, "_table", lambda name, cols: eq if name == "equity" else tr)
    assert not review.unlocked()


def test_text_files_and_database_agree(monkeypatch, tmp_path):
    import sqlite3
    monkeypatch.setattr(records, "STATE", tmp_path)
    records.log("skips", [{"date": "2027-01-01", "book": "A", "symbol": "X", "plan": "X:1", "reason": "no free slot"}])
    db = sqlite3.connect(records.build_db(tmp_path / "t.db"))
    assert db.execute("SELECT count(*) FROM skips").fetchone() == (1,) and db.execute("SELECT count(*) FROM books").fetchone()[0] >= 3


def test_agent_status(tmp_path):
    (tmp_path / "docs").mkdir()
    status.record(tmp_path, "auditor", "start", "2027-01-02T00:00:00Z")
    status.record(tmp_path, "auditor", "failed", "2027-01-02T01:00:00Z")
    assert json.loads((tmp_path / "docs" / "agents.json").read_text())["auditor"] == {"state": "failed", "started": "2027-01-02T00:00:00Z", "finished": "2027-01-02T01:00:00Z"}


def test_morning_prices_fall_back_to_nse(monkeypatch, tmp_path, capsys):
    today = str(run.now_ist().date())
    order = {"symbol": "AAA", "zone_low": 95, "zone_high": 105, "stop": 80, "target": 130, "close": 100, "qty": 4}
    (tmp_path / "plan.json").write_text(json.dumps({"for": today, "books": {"B": {"sell": [], "buy": [order]}}}))
    monkeypatch.setattr(run, "STATE", tmp_path)
    monkeypatch.setattr(report, "OUT", tmp_path)
    quote = {"source": "NSE", "open": 101, "ltp": 102, "prev_close": 100, "time": today + " 09:34:10"}

    def live(px):
        (tmp_path / "live.json").write_text(json.dumps(px))
        run.live(tmp_path / "live.json")
        return json.loads((tmp_path / "email.json").read_text())["html"]

    html = live({"AAA": quote})
    assert "opening prices from NSE" in html and "Opened inside the zone" in html
    assert "opening prices from Groww" in live({"AAA": {"open": 101, "ltp": 102, "prev_close": 100}})
    (tmp_path / "email.json").unlink()
    for px in ({"AAA": {**quote, "time": "2020-01-01 16:00:27"}}, {"AAA": {k: v for k, v in quote.items() if k != "time"}}, {}):
        with pytest.raises(data.DataError):  # yesterday's price, no time stamp, nothing at all
            live(px)
    assert not (tmp_path / "email.json").exists()


@pytest.mark.parametrize("reason, group", [
    ("opened at 1542.00, outside the zone", "opened outside the buy zone"),
    ("retest volume 2.19x average, limit 1.10x", "retest volume above the limit"),
    ("retest close not above its 200-day average", "retest close not above its 200-day average"),
    ("no usable opening price", "no usable opening price")])
def test_skip_reasons_read_well_in_the_weekly_email(reason, group):
    assert report.skip_group(reason) == group
