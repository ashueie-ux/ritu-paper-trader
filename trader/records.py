"""Permanent records: the SQLite database, the audit log and daily snapshots.

The text files in state/ are the ledger. The database is rebuilt from them on every evening run, so it can never
disagree with the ledger and a damaged copy costs nothing.
"""
import csv, hashlib, json, os, sqlite3, subprocess
from datetime import datetime, timezone

from . import data as D, engine

STATE = D.ROOT / "state"
CONFIG = D.ROOT / "config"
FIELDS = {
    "trades": ["id", "date", "book", "side", "symbol", "qty", "price", "value", "fee", "reason", "entry_date", "closed", "pnl", "pnl_pct", "r", "late"],
    "skips": ["date", "book", "symbol", "plan", "reason"],
    "plans": ["date", "event", "plan", "symbol", "breakout", "zone_low", "zone_high", "stop", "target", "volume_ratio", "above_200dma", "reason"],
    "equity": ["date", "book", "equity", "cash", "holdings", "drawdown", "nifty500", "halt", "late"],
    "holdings": ["date", "book", "symbol", "qty", "entry_date", "entry", "last", "stop", "target", "peak", "sells_below", "queue"],
    "universe": ["effective", "rank", "symbol", "median_value", "calculated_to"],
    "audit": ["time_utc", "command", "result", "prices_to", "prices_sha256", "rules_sha256", "code", "sessions", "trades", "detail"],
}
TEXT = {"id", "date", "book", "side", "symbol", "reason", "entry_date", "plan", "event", "breakout", "queue", "effective", "calculated_to", "time_utc", "command",
        "result", "prices_to", "prices_sha256", "rules_sha256", "code", "detail"}


def log(name, rows):
    path = STATE / f"{name}.csv"
    fresh = not path.exists()
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, FIELDS[name], lineterminator="\n")
        if fresh:
            w.writeheader()
        w.writerows(rows)


def snapshot(b, day):
    """One row per holding at the close of `day`."""
    n = lambda v: None if v is None else round(v, 2)
    return [{"date": day, "book": b["id"], "symbol": s, "qty": x["qty"], "entry_date": x["entry_date"], "entry": n(x["entry"]), "last": n(x["last"]), "stop": n(x["stop"]),
             "target": n(x["target"]), "peak": n(x["peak"]), "sells_below": n(engine.threshold(b["params"], x)), "queue": x["queue"]} for s, x in sorted(b["positions"].items())]


def plan_rows(day, event, plans, reason=""):
    keys = ("symbol", "breakout", "volume_ratio", "above_200dma")
    return [{"date": day, "event": event, "plan": x["id"], "reason": reason, **{k: x.get(k) for k in keys},
             **{k: round(x[k], 2) for k in ("zone_low", "zone_high", "stop", "target")}} for x in plans]


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else ""


def audit(command, result, sessions=0, trades=0, detail=""):
    """One line per command that can change the ledger: what ran, on which prices, rules and code."""
    days = D.sessions()
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=D.ROOT, capture_output=True, text=True).stdout.strip()
    log("audit", [{"time_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "command": command, "result": result,
                   "prices_to": str(days[-1]) if days else "", "prices_sha256": _sha(D.DAILY / f"{days[-1]}.csv.gz") if days else "",
                   "rules_sha256": _sha(CONFIG / "books.json"), "code": code, "sessions": sessions, "trades": trades,
                   "detail": " ".join(str(detail).split())[:300]}])


def build_db(path=None):
    """Write state/paper.db from the text files. Built beside the old copy and swapped in only when complete."""
    path = path or STATE / "paper.db"
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    try:
        for name, cols in FIELDS.items():
            db.execute(f'CREATE TABLE {name} ({", ".join(f"""\"{c}\" {"TEXT" if c in TEXT else "NUMERIC"}""" for c in cols)})')
            f = STATE / f"{name}.csv"
            if f.exists():
                with open(f, newline="") as h:
                    rows = [[r[c] if r[c] != "" else None for c in cols] for r in csv.DictReader(h)]
                db.executemany(f'INSERT INTO {name} VALUES ({",".join("?" * len(cols))})', rows)
        db.execute("CREATE TABLE books (id TEXT PRIMARY KEY, role TEXT, label TEXT, created TEXT, retired TEXT, params TEXT, cash NUMERIC, equity NUMERIC, last_date TEXT)")
        led = json.loads((STATE / "ledger.json").read_text())["books"] if (STATE / "ledger.json").exists() else {}
        for p in json.loads((CONFIG / "books.json").read_text())["books"]:
            s = led.get(p["id"], {})
            db.execute("INSERT INTO books VALUES (?,?,?,?,?,?,?,?,?)", (p["id"], p["role"], p["label"], p["created"], p.get("retired"),
                       json.dumps(p["params"], sort_keys=True), s.get("cash"), s.get("equity"), s.get("last_date")))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("the new database failed its integrity check")
    finally:
        db.close()
    os.replace(tmp, path)
    return path
