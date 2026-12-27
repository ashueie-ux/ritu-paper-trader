# Ritu Tank paper trader

A cloud paper-trading test of a weekly breakout and retest strategy on Indian stocks. **No real orders are placed, and the strategy is not proven.**

- **[Dashboard](https://ashueie-ux.github.io/ritu-paper-trader/)**
- [Excel report](https://ashueie-ux.github.io/ritu-paper-trader/paper-trading.xlsx)
- [Trading rules](RULES.md)
- [Backtest audit](research/backtest-audit.md)

| When (IST) | Agent |
|---|---|
| Weekdays, just after the open | [Morning](agents/morning.md): checks opening prices against the plan |
| Weekdays, after the close | [Evening](agents/evening.md): finds breakouts, books paper trades, checks stops, plans the next orders |
| Saturday | [Weekly report](agents/weekly.md) |
| 2nd of the month | [Audit](agents/auditor.md): replays the ledger from raw prices and looks for errors |
| 3rd of the month | [Improvement](agents/improver.md): health checks only until the paper gate is passed |

| Code | Role |
|---|---|
| `trader/data.py` | Market data, splits and bonuses |
| `trader/signals.py` | Breakouts, plans and retests |
| `trader/engine.py`, `trader/ledger.py` | The books, and running sessions in order |
| `trader/risk.py` | Risk limits and warnings |
| `trader/review.py` | Paper gate and the lock on new versions |
| `trader/records.py`, `trader/excel.py`, `trader/report.py` | Database, audit log, Excel, dashboard and emails |
| `trader/run.py` | Commands the agents use |

To stop new buys, set `halt_buys` to `true` in [config/control.json](config/control.json).

Run the tests with `python3 -m pytest -q`. This is a research tool, not investment advice.
