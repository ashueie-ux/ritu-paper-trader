"""Validator and improvement gate. Paper results against what the backtest predicts, and the lock on new versions."""
import csv, json
from datetime import date

import pandas as pd

from . import data as D

CFG, LIMITS = D.ROOT / "config" / "books.json", D.ROOT / "config" / "limits.json"
LOG, EXPECTED = D.ROOT / "research" / "log.csv", D.ROOT / "research" / "expected.json"
MAX_CHALLENGERS, DAYS_BETWEEN = 1, 91
RANGES = {"trail": (0.05, 0.20), "partial": (0.0, 0.5), "slots": (20, 60), "volume_cap": (0.8, 1.5)}


def _table(name, cols):
    f = D.ROOT / "state" / f"{name}.csv"
    return pd.read_csv(f) if f.exists() else pd.DataFrame(columns=cols)


def expected(book, sessions):
    """The 5% to 95% range of the backtest over the longest stored horizon that has been completed. None before the first."""
    if not EXPECTED.exists():
        return None
    e = json.loads(EXPECTED.read_text())["books"].get(book, {})
    done = [int(k) for k in e.get("horizons", {}) if int(k) <= sessions]
    return {"sessions": max(done), **e["horizons"][str(max(done))]} if done else None


def results():
    cfg, g6 = json.loads(CFG.read_text()), json.loads(LIMITS.read_text())["gate6"]
    eq, tr = _table("equity", ["date", "book", "equity"]), _table("trades", ["book", "closed", "pnl", "r", "pnl_pct"])
    out = []
    for b in cfg["books"]:
        e = eq[eq.book == b["id"]].equity.astype(float)
        s = pd.concat([pd.Series([float(cfg["capital"])]), e], ignore_index=True)
        done = tr[(tr.book == b["id"]) & (tr.closed == 1)]
        n, win = len(e), done[done.pnl > 0]
        loss = done[done.pnl <= 0]
        r = {"id": b["id"], "sessions": n, "return": float(s.iloc[-1] / s.iloc[0] - 1), "max_fall": float((1 - s / s.cummax()).max()), "closed": len(done),
             "win_rate": len(win) / len(done) if len(done) else None, "avg_win": float(win.pnl_pct.mean()) if len(win) else None,
             "avg_loss": float(loss.pnl_pct.mean()) if len(loss) else None, "expectancy_r": float(done.r.mean()) if len(done) else None}
        x = expected(b["id"], n)
        inside = None
        if x:
            h = s.iloc[-1 - x["sessions"]:]
            ret, fall = float(h.iloc[-1] / h.iloc[0] - 1), float((1 - h / h.cummax()).max())
            inside = x["return_p5"] <= ret <= x["return_p95"] and fall <= x["fall_p95"]
        r["expected"], r["inside"] = x, inside
        r["gate6"] = {f"at least {g6['sessions']} sessions": n >= g6["sessions"], f"at least {g6['trades']} closed trades": len(done) >= g6["trades"],
                      "inside the backtest's range": bool(inside)}
        r["gate6_passed"] = all(r["gate6"].values())
        out.append(r)
    return out


def unlocked():
    d = json.loads(CFG.read_text())["default"]
    return any(r["id"] == d and r["gate6_passed"] for r in results())


def log(day, action, bid, why):
    fresh = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        if fresh:
            w.writerow(["date", "action", "id", "why"])
        w.writerow([day, action, bid, why])


def propose(bid, base, change, why, day):
    """Record a new version for the owner to decide on. It never starts trading by itself."""
    if not unlocked():
        raise SystemExit("LOCKED: the default book has not passed gate 6 (3 months, 30 closed trades, inside the backtest's range). No new version may be proposed yet.")
    cfg = json.loads(CFG.read_text())
    books = {b["id"]: b for b in cfg["books"]}
    if bid in books or not bid.isalnum() or base not in books:
        raise SystemExit("The ID is taken or not plain letters and digits, or the base book does not exist")
    path = D.ROOT / "research" / "proposals.json"
    old = json.loads(path.read_text()) if path.exists() else []
    if any((date.fromisoformat(day) - date.fromisoformat(x["date"])).days < DAYS_BETWEEN for x in old):
        raise SystemExit("One proposal per quarter at most")
    if sum(b["role"] == "challenger" and not b.get("retired") for b in books.values()) >= MAX_CHALLENGERS:
        raise SystemExit("A challenger is already running")
    k, v = change.split("=", 1)
    v = json.loads(v)
    if k == "above_200dma" and isinstance(v, bool):
        pass
    elif k not in RANGES or isinstance(v, bool) or not isinstance(v, (int, float)) or not RANGES[k][0] <= v <= RANGES[k][1]:
        raise SystemExit(f"Allowed: one of {RANGES} or above_200dma=true/false")
    params = {**books[base]["params"], k: v}
    if any(b["params"] == params for b in books.values()):
        raise SystemExit("These rules are already running")
    old.append({"date": day, "id": bid, "base": base, "change": change, "why": why, "params": params, "status": "waiting for the owner"})
    path.write_text(json.dumps(old, indent=1) + "\n")
    log(day, "proposed", bid, f"{change} from {base}: {why}")
    print(f"{bid} is recorded as a proposal. It starts only after the owner approves it.")


def show():
    print(json.dumps({"improvement_unlocked": unlocked(), "books": results()}, indent=1))
