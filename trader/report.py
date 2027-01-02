"""Dashboard page and the emails. All text from data files is escaped before it reaches HTML."""
import json
from html import escape

import pandas as pd

from . import data as D, engine, records, review, risk

ROOT = D.ROOT
STATE, OUT, DOCS, CONFIG = ROOT / "state", ROOT / "out", ROOT / "docs", ROOT / "config"
URL = "https://ashueie-ux.github.io/ritu-paper-trader/"


def _json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _csv(name):
    p = STATE / f"{name}.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame(columns=records.FIELDS[name])


def skip_group(reason):
    """Drops the per-stock numbers from a skip reason, so that the same reason counts together."""
    if reason.startswith("opened at "):
        return "opened outside the buy zone"
    if reason.startswith("retest volume "):
        return "retest volume above the limit"
    return reason


def rupees(x):
    """Indian digit grouping: 12,34,567."""
    n = f"{abs(round(x))}"
    head, tail = n[:-3], n[-3:]
    while len(head) > 2:
        tail, head = head[-2:] + "," + tail, head[:-2]
    return ("-" if x < 0 else "") + "₹" + (head + "," if head else "") + tail


def pct(x, sign=True):
    return "" if x is None or pd.isna(x) else f"{x:+.1%}" if sign else f"{x:.1%}"


def _sector_map():
    d = pd.read_csv(D.SECTORS, keep_default_na=False)
    return dict(zip(d.symbol, d.sector))


def _benchmarks(cfg, dates):
    """Growth of 100 for the Nifty 500, with dividends (TRI) where NSE Indices could be read, and without."""
    base, out = cfg["start_after"], {"price": [], "tri": []}
    ix = pd.read_csv(D.INDEX).set_index("date").nifty500 if D.INDEX.exists() else pd.Series(dtype=float)
    tri = pd.read_csv(D.TRI).set_index("date").tri if D.TRI.exists() else pd.Series(dtype=float)
    for k, x in (("price", ix), ("tri", tri)):
        out[k] = [round(float(x[d] / x[base]) * 100, 3) if base in x.index and d in x.index else None for d in dates]
    return out


def gather():
    cfg, lim, sec = _json(CONFIG / "books.json", {}), _json(CONFIG / "limits.json", {}), _sector_map()
    led = _json(STATE / "ledger.json", None)
    state = led or {"books": {b["id"]: engine.new_book(b["id"], b["params"], cfg["capital"]) for b in cfg["books"]}, "plans": _json(STATE / "start.json", {"plans": []})["plans"]}
    eq, res = _csv("equity"), {r["id"]: r for r in review.results()}
    dates = sorted(eq.date.unique())
    out = {"plan": _json(STATE / "plan.json", {}), "alerts": _json(STATE / "alerts.json", {"alerts": []}), "books": [], "warnings": [], "dates": dates, "start": cfg["start_after"],
           "default": cfg["default"], "benchmark": _benchmarks(cfg, dates), "unlocked": review.unlocked(), "gates": _json(ROOT / "research" / "gates.json", [])}
    out["as_of"] = out["plan"].get("as_of")
    for p in cfg["books"]:
        b, r = state["books"][p["id"]], res[p["id"]]
        mine = eq[eq.book == p["id"]].set_index("date").equity
        hold = [{"symbol": s, "sector": sec.get(s) or "Unmapped", "qty": x["qty"], "entry_date": x["entry_date"], "entry": round(x["entry"], 2), "last": round(x["last"], 2), "value": round(x["qty"] * x["last"]),
                 "gain": (x["received"] + x["qty"] * x["last"]) / x["paid"] - 1, "target": round(x["target"], 2), "activated": x["activated"], "sells_below": round(engine.threshold(b["params"], x), 2),
                 "gap": x["last"] / engine.threshold(b["params"], x) - 1, "queue": x["queue"]} for s, x in b["positions"].items()]
        if not p.get("retired"):
            out["warnings"] += risk.warnings(b, p["label"], sec, lim)
        out["books"].append({**{k: p.get(k) for k in ("id", "label", "role", "why", "retired")}, **{k: r[k] for k in ("sessions", "closed", "win_rate", "avg_win", "avg_loss", "expectancy_r", "gate6", "gate6_passed", "inside", "expected")},
                             "capital": b["capital"], "equity": b["equity"], "cash": b["cash"], "return": b["equity"] / b["capital"] - 1, "max_fall": b["max_drawdown"], "fall_now": 1 - b["equity"] / b["peak"],
                             "open_risk": risk.open_risk(b), "sectors": risk.sectors(b, sec), "holdings": sorted(hold, key=lambda h: -h["value"]),
                             "curve": [round(float(mine[d]) / b["capital"] * 100, 3) if d in mine.index else None for d in dates]})
    last = {k: v[-1] if v else None for k, v in out["benchmark"].items()}
    out["nifty"] = {k: None if v is None else v / 100 - 1 for k, v in last.items()}
    out["waiting"] = [{k: x[k] for k in ("symbol", "breakout")} | {k: round(x[k], 2) for k in ("zone_low", "zone_high", "stop", "target")} for x in sorted(state["plans"], key=lambda x: x["breakout"], reverse=True)]
    clean = lambda d: json.loads(d.to_json(orient="records"))
    out["trades"], out["skips"] = clean(_csv("trades").iloc[::-1].head(200)), clean(_csv("skips").iloc[::-1].head(100))
    log = ROOT / "research" / "log.csv"
    out["research"] = clean(pd.read_csv(log).iloc[::-1]) if log.exists() else []
    return out


def excel_report():
    from . import excel  # openpyxl is only needed here, so a missing package cannot stop the ledger
    return excel.build(gather())


def dashboard():
    blob = json.dumps(gather(), ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    DOCS.mkdir(exist_ok=True)
    (DOCS / "index.html").write_text((ROOT / "trader" / "dashboard.html").read_text().replace("/*DATA*/null", blob))
    (DOCS / ".nojekyll").write_text("")


# ---------------------------------------------------------------- email

TD = 'style="padding:6px 10px 6px 0;border-bottom:1px solid #e5e5e5;text-align:left"'


def table(head, rows):
    h = "".join(f'<th {TD}>{escape(x)}</th>' for x in head)
    b = "".join("<tr>" + "".join(f"<td {TD}>{escape(str(x))}</td>" for x in r) + "</tr>" for r in rows)
    return f'<table style="border-collapse:collapse;font-size:14px">{"<tr>" + h + "</tr>"}{b}</table>'


def save_email(subject, parts):
    OUT.mkdir(exist_ok=True)
    body = "".join(parts) + f'<p><a href="{URL}">Open the dashboard</a> | <a href="{URL}paper-trading.xlsx">Download the Excel report</a></p><p style="color:#666;font-size:12px">Paper trading only. No real orders are placed.</p>'
    (OUT / "email.json").write_text(json.dumps({"subject": subject, "html": f'<div style="font-family:Arial,sans-serif;color:#191919;max-width:680px">{body}</div>'}, ensure_ascii=False))
    print(f"EMAIL READY: out/email.json | {subject}")


def h(text):
    return f'<h3 style="margin:20px 0 6px">{escape(text)}</h3>'


def lst(items):
    return "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>"


def grouped(rows):
    """Merge identical orders across books: [(row, [ids])]."""
    out = {}
    for bid, r in rows:
        out.setdefault((r["symbol"], r.get("side"), r.get("reason")), (r, []))[1].append(bid)
    return list(out.values())


def nifty_line(d):
    n = d["nifty"]
    if n["price"] is None:
        return ""
    return f"<p>Nifty 500 since start: {pct(n['tri'])} with dividends.</p>" if n["tri"] is not None else f"<p>Nifty 500 since start: {pct(n['price'])}, price only. The version with dividends was not available.</p>"


def score(d):
    return table(["Book", "Value", "Return", "Worst fall", "Stocks", "Cash"],
                 [[p["label"], rupees(p["equity"]), pct(p["return"]), pct(p["max_fall"], False), len(p["holdings"]), rupees(p["cash"])] for p in d["books"] if not p["retired"]]) + nifty_line(d)


def orders(plan):
    B = plan["books"]
    return grouped([(k, r) for k, v in B.items() for r in v["sell"]]), grouped([(k, r) for k, v in B.items() for r in v["buy"]])


def evening_email(trades, alerts):
    d = gather()
    sells, buys = orders(d["plan"])
    if not (trades or alerts or sells or buys):
        print("Quiet day: no trades, no orders, no alerts. No email.")
        return
    parts = [h("Needs attention"), lst(alerts)] if alerts else []
    if sells:
        parts += [h("Planned paper sales"), table(["Stock", "Last close", "Why", "Books"], [[r["symbol"], r["close"], r["reason"], ", ".join(ids)] for r, ids in sells])]
    if buys:
        parts += [h("Possible paper buys, only if the stock opens inside the zone"),
                  table(["Stock", "Last close", "Zone", "Stop", "Target", "Books"], [[r["symbol"], r["close"], f"{r['zone_low']} to {r['zone_high']}", r["stop"], r["target"], ", ".join(ids)] for r, ids in buys])]
    if trades:
        parts += [h(f"Filled at the open on {d['as_of']}"),
                  table(["", "Stock", "Price", "Result", "Why", "Books"], [[r["side"], r["symbol"], r["price"], pct(r["pnl_pct"]), r["reason"], ", ".join(ids)]
                        for r, ids in grouped([(t["book"], t) for t in trades])])]
    subject = f"Ritu Tank paper trading {d['as_of']}: {len(sells)} to sell, {len(buys)} to watch on {d['plan']['for']}" + (" | needs attention" if alerts else "")
    save_email(subject, parts + [h("Where things stand"), score(d)])


def morning_email(plan, px, bad):
    sells, buys = orders(plan)
    if not sells and not buys:
        print("No orders today. No email.")
        return
    rows = []
    for side, group in (("SELL", sells), ("BUY", buys)):
        for r, ids in group:
            v = px.get(r["symbol"])
            if not v or r["symbol"] in bad:
                rows.append([side, r["symbol"], "not available", "", "", ", ".join(ids)])
                continue
            what = "Sell at the open" if side == "SELL" else "Opened inside the zone" if r["zone_low"] <= v["open"] <= r["zone_high"] else "Opened outside the zone, no trade"
            rows.append([side, r["symbol"], v["open"], v.get("ltp", ""), what, ", ".join(ids)])
    inside = sum(r[4] == "Opened inside the zone" for r in rows)
    source = " and ".join(sorted({v.get("source", "Groww") for v in px.values()}))
    parts = [h(f"Today's paper orders at opening prices from {source}"), table(["", "Stock", "Opened", "Now", "What it means", "Books"], rows),
             "<p>Tonight's run books the trades at NSE's official opening price. A book with no free slot or cash can still miss a buy.</p>"]
    if bad:
        parts.append(f"<p>Price looked wrong and was ignored: {escape(', '.join(bad))}</p>")
    save_email(f"Ritu Tank paper trading {plan['for']}: {len(sells)} sales, {inside} of {len(buys)} buys opened in the zone", parts)


def weekly_email():
    d = gather()
    if not d["dates"]:
        print("No sessions yet. No email.")
        return
    last = pd.Timestamp(d["dates"][-1])
    monday = str((last - pd.Timedelta(days=last.weekday())).date())
    eq, tr, sk = _csv("equity"), _csv("trades"), _csv("skips")
    rows = []
    for p in d["books"]:
        e = eq[eq.book == p["id"]].set_index("date").equity
        if p["retired"] or not len(e[e.index >= monday]):
            continue
        before = e[e.index < monday]
        t = tr[(tr.book == p["id"]) & (tr.date >= monday)]
        rows.append([p["label"], pct(e.iloc[-1] / (before.iloc[-1] if len(before) else p["capital"]) - 1), pct(p["return"]), pct(p["max_fall"], False), int((t.side == "BUY").sum()), int((t.side == "SELL").sum()),
                     f"{pct(p['win_rate'], False)} ({pct(p['avg_win'])} / {pct(p['avg_loss'])})" if p["closed"] else "none closed", rupees(p["equity"])])
    parts = [h(f"Week of {monday}"), table(["Book", "This week", "Since start", "Worst fall", "Buys", "Sales", "Win rate (average win / loss)", "Value"], rows), nifty_line(d)]
    closed = tr[(tr.closed == 1) & (tr.date >= monday)]
    if len(closed):
        parts += [h("Closed this week"), table(["Stock", "Result", "Why", "Book"], [[r.symbol, pct(r.pnl_pct), r.reason, r.book] for r in closed.itertuples()])]
    w = sk[sk.date >= monday]
    if len(w):
        n = w.assign(reason=w.reason.map(skip_group)).groupby("reason").size().sort_values(ascending=False)
        parts += [h("Retests not bought"), lst([f"{k}: {v}" for k, v in n.items()])]
    b = next(p for p in d["books"] if p["id"] == d["default"])
    parts += [h("Progress to the paper gate"), lst([f"{k}: {'yes' if v else 'not yet'}" for k, v in b["gate6"].items()]), f"<p>Book {b['id']} has run {b['sessions']} sessions and closed {b['closed']} trades.</p>"]
    if d["alerts"]["alerts"] or d["warnings"]:
        parts += [h("Alerts and risk warnings"), lst(d["alerts"]["alerts"] + d["warnings"])]
    save_email(f"Ritu Tank weekly paper report, week of {monday}", parts)
