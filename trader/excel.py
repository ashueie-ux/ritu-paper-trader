"""The Excel performance report, docs/paper-trading.xlsx. Values only, so it also reads correctly in phone previews."""
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import data as D

RUPEE, PCT, PRICE = "#,##0", "0.0%", "#,##0.00"
HEAD, FILL = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3B57")


def number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return v if v not in ("", None) else None


def sheet(wb, title, cols, rows, empty="Nothing yet."):
    """cols: [(heading, number format or None)]"""
    ws = wb.create_sheet(title)
    ws.append([c for c, _ in cols])
    for c in ws[1]:
        c.font, c.fill, c.alignment = HEAD, FILL, Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str) and cell.data_type == "f":  # text from a data file is never a formula
                cell.data_type = "s"
    if not rows:
        ws.append([empty])
    for i, (h, fmt) in enumerate(cols, 1):
        letter = get_column_letter(i)
        if fmt:
            for cell in ws[letter][1:]:
                cell.number_format = fmt
        longest = max([len(h) * 0.7] + [len(str(r[i - 1])) if isinstance(r[i - 1], str) else 9 for r in rows])
        ws.column_dimensions[letter].width = min(60, longest + 3)
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    return ws


def build(d, path=None):
    """d is report.gather()."""
    path = path or D.ROOT / "docs" / "paper-trading.xlsx"
    live = [p for p in d["books"] if not p["retired"]]
    wb = Workbook()
    wb.remove(wb.active)
    ws = sheet(wb, "Summary", [("Book", None), ("Role", None), ("Value", RUPEE), ("Cash", RUPEE), ("Return", PCT), ("Fall from peak now", PCT), ("Worst fall", PCT), ("At risk to sell levels", PCT), ("Stocks", "0"),
                               ("Closed trades", "0"), ("Win rate", PCT), ("Average win", PCT), ("Average loss", PCT), ("Expectancy, R", "0.00"), ("Sessions", "0"), ("Paper gate passed", None)],
               [[p["label"], p["role"], p["equity"], p["cash"], p["return"], p["fall_now"], p["max_fall"], p["open_risk"], len(p["holdings"]), p["closed"], p["win_rate"], p["avg_win"], p["avg_loss"], p["expectancy_r"],
                 p["sessions"], "Yes" if p["gate6_passed"] else "Not yet"] for p in live])
    ws.append([])
    ws.append([f"Prices to {d['as_of']}. Virtual money only. No real orders are placed. Not investment advice."])

    names, B = [p["label"] for p in live], d["benchmark"]
    curve = [[day, *[p["curve"][i] for p in live], B["tri"][i], B["price"][i]] for i, day in enumerate(d["dates"])]
    ws = sheet(wb, "Growth of 100", [("Date", None), *[(n, "0.0") for n in names], ("Nifty 500 with dividends", "0.0"), ("Nifty 500 price only", "0.0")], curve, "Starts after the first session.")
    if len(curve) > 1:
        ch = LineChart()
        ch.title, ch.height, ch.width = "Growth of ₹100", 9, 22
        ch.add_data(Reference(ws, min_col=2, max_col=len(names) + 3, min_row=1, max_row=len(curve) + 1), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=len(curve) + 1))
        vals = [v for r in curve for v in r[1:] if v is not None]
        ch.y_axis.scaling.min, ch.y_axis.scaling.max = int(min(vals)) - 1, int(max(vals)) + 2
        ch.x_axis.delete = ch.y_axis.delete = False
        ch.x_axis.tickLblSkip = max(1, len(curve) // 8)
        for s in ch.series:
            s.smooth = False
        ws.add_chart(ch, f"{get_column_letter(len(names) + 5)}2")

    sheet(wb, "Holdings", [("Book", None), ("Stock", None), ("Sector", None), ("Bought", None), ("Shares", RUPEE), ("Price paid", PRICE), ("Last close", PRICE), ("Value", RUPEE), ("Gain", PCT), ("Target", PRICE),
                           ("Target reached", None), ("Sells on a weekly close below", PRICE), ("Above that level", PCT), ("Next open", None)],
          [[p["id"], h["symbol"], h["sector"], h["entry_date"], h["qty"], h["entry"], h["last"], h["value"], h["gain"], h["target"], h["activated"] or "No", h["sells_below"], h["gap"],
            {"full": "Sell all", "partial": "Sell a quarter"}.get(h["queue"], "Hold")] for p in live for h in p["holdings"]], "Nothing held yet.")
    sheet(wb, "Sectors", [("Book", None), ("Sector", None), ("Value", RUPEE), ("Share of book", PCT)], [[p["id"], x["sector"], x["value"], x["share"]] for p in live for x in p["sectors"]], "Nothing held yet.")
    plan = d["plan"].get("books", {})
    sheet(wb, "Next orders", [("For", None), ("Book", None), ("Order", None), ("Stock", None), ("Shares", RUPEE), ("Last close", PRICE), ("Zone low", PRICE), ("Zone high", PRICE), ("Why", None)],
          [[d["plan"]["for"], k, side, o["symbol"], o["qty"], o["close"], o.get("zone_low"), o.get("zone_high"), o.get("reason") or "Buy only if it opens inside the zone"]
           for k, v in plan.items() for side, group in (("SELL", v["sell"]), ("BUY", v["buy"])) for o in group], "No orders planned.")
    sheet(wb, "Waiting for a retest", [("Stock", None), ("Breakout week ended", None), ("Zone low", PRICE), ("Zone high", PRICE), ("Stop", PRICE), ("Target", PRICE)],
          [[x[k] for k in ("symbol", "breakout", "zone_low", "zone_high", "stop", "target")] for x in d["waiting"]], "No plans waiting.")
    sheet(wb, "Trades", [("Date", None), ("Book", None), ("Side", None), ("Stock", None), ("Shares", RUPEE), ("Price", PRICE), ("Value after costs", RUPEE), ("Profit", RUPEE), ("Result", PCT), ("R", "0.00"), ("Why", None), ("Booked late", None)],
          [[r["date"], r["book"], r["side"], r["symbol"], *(number(r[k]) for k in ("qty", "price", "value", "pnl", "pnl_pct", "r")), r["reason"], "Yes" if r["late"] else ""] for r in d["trades"]], "No trades yet.")
    sheet(wb, "Retests not bought", [("Date", None), ("Book", None), ("Stock", None), ("Why", None)], [[r["date"], r["book"], r["symbol"], r["reason"]] for r in d["skips"]])
    sheet(wb, "Backtest gates", [("Gate", None), ("Limit", None), ("Result", None), ("Status", None)], [[g["gate"], g["limit"], g["result"], g["status"]] for g in d["gates"]])
    sheet(wb, "Risk warnings", [("Warning", None)], [[a] for a in [*d["alerts"]["alerts"], *d["warnings"]]], "No warnings.")
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    wb.save(tmp)
    tmp.replace(path)
    return path
