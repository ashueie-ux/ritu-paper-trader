"""Commands the scheduled agents run. See AGENTS.md for when each one is used.

  python3 -m trader.run fetch [--from-start]  download prices and corporate actions; list what needs a decision
  python3 -m trader.run mark-gap S D K        record a price jump in a held stock as "demerger" or "real"
  python3 -m trader.run close                 process every new session, then write the dashboard and the email
  python3 -m trader.run live F                compare today's opening prices in JSON file F with the plan; write the morning email
  python3 -m trader.run weekly                write the weekly email
  python3 -m trader.run records               rebuild the database, the Excel report and the dashboard from the ledger
  python3 -m trader.run verify                replay the whole ledger from the first session and compare (auditor)
  python3 -m trader.run review                print paper results and gate 6 progress
  python3 -m trader.run propose ID --base ID --set key=value --why TEXT
"""
import argparse, copy, json, os, sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from . import data as D, engine, ledger, records, report, review, risk, signals
from .records import log

ROOT = D.ROOT
STATE, OUT, CONFIG = ROOT / "state", ROOT / "out", ROOT / "config"
WINDOW_DAYS = 800  # calendar days of prices each run needs: 106 weeks and a margin


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def write(path, obj):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def now_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata"))


def config():
    return read(CONFIG / "books.json")


def next_session(last):
    """The first trading day after `last`, from the exchange calendar."""
    cal = read(CONFIG / "holidays.json")
    d = date.fromisoformat(str(last)) + timedelta(1)
    while str(d) not in cal["special_sessions"] and (d.weekday() > 4 or str(d) in cal["holidays"]):
        d += timedelta(1)
    return str(d)


def load_state(cfg):
    s = read(STATE / "ledger.json")
    if s is None:
        s = ledger.start_state(cfg, read(STATE / "start.json"))
    for b in cfg["books"]:
        if b["id"] not in s["books"]:
            raise SystemExit(f"Book {b['id']} is not in the ledger. Adding a book needs the owner's approval and its own change.")
        if s["books"][b["id"]]["params"] != b["params"]:
            raise SystemExit(f"Book {b['id']}: the rules in config differ from the frozen rules in the ledger. Changed rules need a new book.")
    return s


def follow_renames(state):
    ren = D.read_renames()
    if not len(ren):
        return
    for pl in state["plans"] + state["contacts"]:
        pl["symbol"] = D.renamed(pl["symbol"], state["last"], ren)
    for b in state["books"].values():
        for s in list(b["positions"]):
            new = D.renamed(s, state["last"], ren)
            if new != s:
                b["positions"][new] = b["positions"].pop(s)


def held(state):
    out = {}
    for b in state["books"].values():
        for s, x in b["positions"].items():
            out[s] = min(out.get(s, "9999"), x["entry_date"])
    return out


def check_coverage(p):
    n = p.traded.sum(axis=1)
    if n[-1] < 0.9 * np.median(n[-22:-1]):
        raise D.DataError(f"Only {n[-1]} stocks traded on {p.dates[-1].date()}, usually about {int(np.median(n[-22:-1]))}")


def universe_lookup(p):
    """Dated top 500. A stored snapshot is always used again; a new half-year is ranked once and stored."""
    saved = {}
    f = STATE / "universe.csv"
    if f.exists():
        d = D.pd.read_csv(f, keep_default_na=False, usecols=["effective", "symbol"])
        saved = {k: set(g.symbol) for k, g in d.groupby("effective")}
    ren, fresh = D.read_renames(), []

    def get(t):
        first = signals.refresh_index(p.dates, t)
        key = f"{p.dates[t].year}-{'01' if p.dates[t].month < 7 else '07'}"
        if key not in saved:
            rank = signals.rank_universe(p, first)
            saved[key] = {s for s, _ in rank}
            fresh.extend({"effective": key, "rank": i, "symbol": s, "median_value": round(v), "calculated_to": str(p.dates[first - 1].date())} for i, (s, v) in enumerate(rank, 1))
        return saved[key] | {D.renamed(s, f"{key}-01", ren) for s in saved[key]}
    return get, fresh


# ---------------------------------------------------------------- evening

def open_questions(p, state):
    """Jumps in held stocks that nobody has explained yet."""
    mine = held(state)
    seen = D.read_adjustments()
    seen = seen[seen.kind != "split"]  # a jump that is still there after a split was applied is a question too
    known = set(zip(seen.symbol, seen.date.astype(str)))
    ask, auto = [], []
    for s, d, f in D.find_gaps(p):
        if (s, d) not in known:
            (ask if s in mine and d > mine[s] else auto).append((s, d, f))
    return ask, auto


def fetch(from_start=False):
    cfg = config()
    state = load_state(cfg)
    today = now_ist().date()
    base = date.fromisoformat(cfg["start_after"]) if from_start else min(today, date.fromisoformat(state["last"]))
    D.DAILY.mkdir(parents=True, exist_ok=True)
    D.refresh_reference()
    new = D.update(today, start=base - timedelta(WINDOW_DAYS))
    p = D.load()
    check_coverage(p)
    value = np.median(np.nan_to_num(p.raw_close * p.raw_volume)[-126:], axis=0)
    names = {p.syms[j] for j in np.argsort(-value)[:800]} | set(held(state)) | {x["symbol"] for x in state["plans"] + state["contacts"]}
    errors = D.refresh_splits(sorted(names), p.dates[0].date())
    # Yahoo can miss an event, so NSE's own list has the last word
    newest = {a[:2]: a for d in p.dates[-6:] for a in D.nse_actions(d.date())}  # a later list can add a bonus to a split
    for line in D.reconcile(p, sorted(newest.values())):
        print(line)
    p = D.load()
    ask, auto = open_questions(p, state)
    D.mark_unexplained(auto)
    D.update_tri(date.fromisoformat(cfg["start_after"]), today)
    print(f"Prices up to {p.dates[-1].date()} ({p.traded[-1].sum()} stocks). Sessions downloaded: {len(new)}.")
    if errors:
        print(f"Split check failed for {len(errors)} stocks: {errors[:3]}")
    for s, d, f in ask:
        print(f"DECIDE: held stock {s} opened {f - 1:+.1%} on {d}. Find out why, then run mark-gap {s} {d} demerger|real")


def close():
    cfg, ctl, lim = config(), read(CONFIG / "control.json"), read(CONFIG / "limits.json")
    p = D.load()
    check_coverage(p)
    state = load_state(cfg)
    follow_renames(state)
    ask, _ = open_questions(p, state)
    if ask:
        raise D.DataError("Unexplained price jump in a holding: " + ", ".join(f"{s} on {d}" for s, d, _ in ask) + ". Run mark-gap first.")
    days = [str(d.date()) for d in p.dates]
    if state["last"] not in days:
        raise D.DataError(f"Prices do not reach back to the last processed session, {state['last']}")
    todo = [d for d in days if d > state["last"]]
    plan = read(STATE / "plan.json", {})
    lookup, fresh = universe_lookup(p)
    rows = {k: [] for k in ("trades", "skips", "plans", "equity", "holdings")}
    alerts, nxt = [], next_session(days[-1])
    index = {d: t for t, d in enumerate(days)}
    for rec in ledger.run(p, state, todo, D.read_adjustments(), lookup, nxt, lambda d: (ctl["halt_buys"], ctl["halt_all"])):
        d = rec["date"]
        late = int(plan.get("for") != d)  # nobody published this session's orders before it opened
        rows["trades"] += [{**x, "late": late} for x in rec["trades"]]
        rows["skips"] += rec["skips"]
        rows["plans"] += records.plan_rows(d, "contact", rec["contacts"]) + records.plan_rows(d, "new", rec["plans"])
        rows["plans"] += [{"date": d, "event": "retired", "plan": x["plan"], "symbol": x["symbol"], "reason": x["reason"]} for x in rec["retired"]]
        for bid, b in state["books"].items():
            rows["equity"].append({"date": d, "book": bid, "equity": round(b["equity"], 2), "cash": round(b["cash"], 2), "holdings": len(b["positions"]),
                                   "drawdown": round(1 - b["equity"] / b["peak"], 5), "nifty500": round(float(p.index[index[d]]), 2), "halt": rec["halt"], "late": late})
            rows["holdings"] += records.snapshot(b, d)
            why = risk.must_halt(bid, rec["moves"][bid], b, lim, d)
            if why and not ctl["halt_buys"]:
                ctl["halt_buys"], ctl["note"] = True, why
                write(CONFIG / "control.json", ctl)
        alerts += rec["alerts"] + ([f"{d} was processed late. Its trades are marked late and are not a timely record."] if late else [])
    lookup(len(p.dates) - 1)
    for k, v in rows.items():
        log(k, v)
    log("universe", fresh)
    write(STATE / "ledger.json", state)
    if ctl["halt_buys"] or ctl["halt_all"]:
        alerts.append("Safety switch is on: " + (ctl["note"] or "set by hand"))
    write(STATE / "plan.json", make_plan(state, days[-1], nxt, ctl))
    records.audit("close", "ok", len(todo), len(rows["trades"]), f"plan for {nxt}")
    alerts = extras(days[-1], list(dict.fromkeys(alerts)))
    if todo:
        report.evening_email(rows["trades"], alerts)
    else:
        print("No new session. Dashboard refreshed, no email.")


def make_plan(state, last, nxt, ctl):
    """Paper orders for the next opening. Buys are conditional: the stock must open inside its zone."""
    out = {"as_of": last, "for": nxt, "waiting": len(state["plans"]), "books": {}}
    for bid, b in state["books"].items():
        P, pos = b["params"], b["positions"]
        sell = [{"symbol": s, "qty": x["qty"] if x["queue"] == "full" else int(x["original"] * P["partial"]), "close": x["last"], "reason": x["why"]} for s, x in pos.items() if x["queue"]]
        buy = [{"symbol": c["symbol"], "zone_low": round(c["zone_low"], 2), "zone_high": round(c["zone_high"], 2), "stop": round(c["stop"], 2), "target": round(c["target"], 2),
                "close": c["close"], "qty": int(b["equity"] / P["slots"] / (c["zone_high"] * (1 + engine.COST)))}
               for c in state["contacts"] if c["symbol"] not in pos and engine.passes(P, c) is None]
        out["books"][bid] = {"sell": [] if ctl["halt_all"] else sell, "buy": [] if ctl["halt_all"] or ctl["halt_buys"] else buy}
    return out


def extras(last, alerts):
    """The dashboard, the Excel report and the database. The ledger is already saved, so a failure here is reported and never blocks it."""
    write(STATE / "alerts.json", {"date": last, "alerts": alerts})
    for name, build in (("Excel report", report.excel_report), ("database", records.build_db)):
        try:
            build()
        except Exception as e:
            alerts.append(f"The {name} could not be updated ({type(e).__name__}: {e}). The ledger is not affected.")
            write(STATE / "alerts.json", {"date": last, "alerts": alerts})
    report.dashboard()
    return alerts


def rebuild():
    saved = read(STATE / "alerts.json", {"date": "", "alerts": []})
    print("\n".join(extras(saved["date"], saved["alerts"])) or "Records rebuilt.")


# ---------------------------------------------------------------- the rest

def live(path):
    px, plan = json.loads(Path(path).read_text()), read(STATE / "plan.json")
    if plan["for"] != str(now_ist().date()):
        print(f"The saved plan is for {plan['for']}, not today. No email.")
        return
    # NSE's feed keeps showing the last session until the new one starts, so an NSE price needs today's time stamp.
    stale = [s for s, v in px.items() if v.get("source") == "NSE" and str(v.get("time", ""))[:10] != plan["for"]]
    px = {s: v for s, v in px.items() if s not in stale}
    if stale:
        print(f"NSE prices not from today, ignored: {', '.join(stale)}")
    if not px and any(b["buy"] or b["sell"] for b in plan["books"].values()):
        raise D.DataError("no opening price from today, from Groww or NSE")
    bad = [s for s, v in px.items() if not v.get("open") or not v.get("prev_close") or abs(v["open"] / v["prev_close"] - 1) > 0.21]
    write(STATE / "live_opens.json", {"date": plan["for"], "open": {s: v["open"] for s, v in px.items() if s not in bad}, "source": {s: v.get("source", "Groww") for s, v in px.items() if s not in bad}})
    report.morning_email(plan, px, bad)


def mark_gap(symbol, day, kind):
    f = [g for s, d, g in D.find_gaps(D.load()) if s == symbol and d == day]
    if not f or kind not in ("demerger", "real"):
        raise SystemExit("No unexplained jump for that stock and date, or the kind is not demerger/real")
    D.add_adjustments([(symbol, day, f[0] if kind == "demerger" else 1.0, kind, "checked by the evening agent")])


def verify():
    """Rebuild every session from the frozen start and the raw prices, and compare with the saved ledger."""
    cfg, saved = config(), read(STATE / "ledger.json")
    if saved is None or saved["last"] == cfg["start_after"]:
        print("VERIFY: nothing to check yet, no session has been processed.")
        return
    p = D.load()
    state = ledger.start_state(cfg, copy.deepcopy(read(STATE / "start.json")))
    days = [str(d.date()) for d in p.dates]
    if cfg["start_after"] not in days or signals.Weeks(p.dates).of(days.index(cfg["start_after"])) < signals.RESISTANCE + 1:
        raise D.DataError("Not enough price history. Run fetch --from-start first.")
    eq = D.pd.read_csv(STATE / "equity.csv")
    halt = dict(zip(eq.date, eq.halt.astype(bool)))
    todo = [d for d in days if cfg["start_after"] < d <= saved["last"]]
    follow_renames(state)
    n = sum(1 for _ in ledger.run(p, state, todo, D.read_adjustments(), universe_lookup(p)[0], next_session(saved["last"]), lambda d: (halt[d], False)))
    bad = []
    for bid, b in state["books"].items():
        s = saved["books"][bid]
        if abs(b["cash"] - s["cash"]) > 0.01 or abs(b["equity"] - s["equity"]) > 0.01:
            bad.append(f"book {bid}: replay equity {b['equity']:.2f}, ledger {s['equity']:.2f}")
        if {k: v["qty"] for k, v in b["positions"].items()} != {k: v["qty"] for k, v in s["positions"].items()}:
            bad.append(f"book {bid}: holdings differ")
        t = eq[(eq.book == bid)].equity
        if len(t) != len(todo) or abs(t.iloc[-1] - s["equity"]) > 0.011:
            bad.append(f"book {bid}: equity.csv does not end at the ledger's value")
    if {x["id"] for x in state["plans"]} != {x["id"] for x in saved["plans"]}:
        bad.append("waiting plans differ")
    records.audit("verify", "different" if bad else "ok", n, detail="; ".join(bad))
    print("VERIFY FAILED: " + "; ".join(bad) if bad else f"VERIFY OK: {n} sessions replayed, cash, equity, holdings and waiting plans all match.")
    if bad:
        sys.exit(3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("close", "weekly", "review", "records", "verify"):
        sub.add_parser(c)
    sub.add_parser("fetch").add_argument("--from-start", action="store_true")
    sub.add_parser("live").add_argument("file")
    g = sub.add_parser("mark-gap")
    for a in ("symbol", "day", "kind"):
        g.add_argument(a)
    n = sub.add_parser("propose")
    n.add_argument("id"), n.add_argument("--base", required=True), n.add_argument("--set", required=True), n.add_argument("--why", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "fetch":
            fetch(a.from_start)
        elif a.cmd == "live":
            live(a.file)
        elif a.cmd == "mark-gap":
            mark_gap(a.symbol, a.day, a.kind)
        elif a.cmd == "propose":
            review.propose(a.id, a.base, a.set, a.why, str(now_ist().date()))
        else:
            {"close": close, "weekly": report.weekly_email, "review": review.show, "records": rebuild, "verify": verify}[a.cmd]()
        if a.cmd in ("mark-gap", "propose"):
            records.audit(a.cmd, "ok", detail=json.dumps({k: v for k, v in vars(a).items() if k != "cmd"}))
    except D.DataError as e:
        if a.cmd in ("close", "verify"):
            records.audit(a.cmd, "stopped", detail=e)
        print(f"STOPPED, nothing was traded: {e}")
        sys.exit(2)


if __name__ == "__main__":
    main()
