"""Risk manager. Plain Python, no input from a language model.

The frozen rules have no sector cap or portfolio stop, so most limits here only warn. Two switch buying off until the
owner decides: a one-day move that looks like bad data, and a fall deep enough that the strategy should be retired.
"""
from . import engine


def sectors(b, sector):
    out = {}
    for s, x in b["positions"].items():
        k = sector.get(s) or "Unmapped"
        out[k] = out.get(k, 0) + x["qty"] * x["last"]
    return [{"sector": k, "value": round(v), "share": v / b["equity"]} for k, v in sorted(out.items(), key=lambda i: -i[1])]


def open_risk(b):
    """Share of the book lost if every holding fell to the level that sells it. Gaps can make it worse."""
    return sum(x["qty"] * max(0.0, x["last"] - engine.threshold(b["params"], x)) for x in b["positions"].values()) / b["equity"]


def warnings(b, label, sector, lim):
    out, fall = [], 1 - b["equity"] / b["peak"]
    hit = [w for w in lim["warn_drawdown"] if fall >= w]
    if hit:
        out.append(f"{label}: down {fall:.1%} from its peak. Buying stops for a retirement decision at {lim['retire_drawdown']:.0%}.")
    if len(b["positions"]) >= 8:  # a few holdings are always concentrated
        out += [f"{label}: {x['sector']} is {x['share']:.0%} of the book." for x in sectors(b, sector) if x["share"] > lim["warn_sector"] and x["sector"] != "Unmapped"]
    if open_risk(b) > lim["warn_open_risk"]:
        out.append(f"{label}: {open_risk(b):.1%} of the book is at risk down to the sell levels.")
    stale = sorted(s for s, x in b["positions"].items() if x["idle"] >= 5)
    if stale:
        out.append(f"{label}: no trading for five sessions or more: {', '.join(stale)}.")
    return out


def must_halt(book_id, move, b, lim, day):
    """The reason to switch buying off, or None."""
    if abs(move) > lim["daily_move_alarm"]:
        return f"Automatic stop on {day}: book {book_id} moved {move:+.1%} in one day. Check the data."
    if 1 - b["equity"] / b["peak"] >= lim["retire_drawdown"]:
        return f"Automatic stop on {day}: book {book_id} is {1 - b['equity'] / b['peak']:.1%} below its peak, past the retirement limit. The owner decides."
    return None
