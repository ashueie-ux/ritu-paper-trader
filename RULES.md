# Paper-trading rules, version 1

**Frozen on 27 December 2026, before the first session on 28 December 2026.**

These are the rules of "RTSTOCKVIEW weekly candle support, frozen paper study 1.0", which the owner chose after his own backtests, plus the answers a daily system needs for missing prices, splits and holidays. They are a mechanical reading inspired by the public posts of RTSTOCKVIEW. They are not that trader's own entries.

No real orders are placed. The system has no broker order code.

## 1. What runs

Each book starts with ₹10,00,000 of virtual money and sees the same prices on the same days.

| Book | Role | Rule | What it answers |
|---|---|---|---|
| **A** | Control | Weekly retest, no extra filter | How do the plain rules do? |
| **B** | Default | A, and volume on the retest day at most 1.10 times its 20-day average | Does a quiet retest work better, as it did in the backtest? |
| **C** | Comparison | B, and the retest close above the 200-day average | Does the owner's 200-day rule help? |

Books A and B are the frozen study. Book C was added on 27 December 2026 because the owner's standing rule is to buy only above the 200-day average, and the frozen study leaves it out.

The yardstick is the Nifty 500 with dividends (TRI). When NSE Indices cannot be read, the dashboard shows the price-only index and says so. The books themselves leave out dividends, interest on cash and tax.

## 2. The breakout

Checked once a week, after the week's last session. The stock needs a valid price on every session of the 105 weeks before.

1. **Level:** the highest weekly high of the 104 weeks before this one.
2. **Breakout:** this week closes above the level, and last week did not close above its own level.
3. **Zone:** from the top of the body of the candle that set the level (the higher of its open and close) up to the level. If several candles share the high, the latest one counts.
4. **Stop:** the lowest low of the last 20 weeks, this week included.
5. **Target:** the level plus the distance from the level down to the lowest low of the 52 weeks before.

All four numbers are frozen at once. A candle with no upper wick gives no plan. A plan has no expiry date.

## 3. The retest

From the next session on, each plan is checked once a day in this order:

1. No valid price that day, or an unexplained price jump: the plan ends.
2. The high reaches the target, or a week closes below the stop: the plan ends.
3. The day's range touches the zone: the plan is used up. It gets **one** chance to buy, at the next session's open, if the stock is in the top 500 that day.

If two plans for one stock touch on the same day, the older one counts.

**Top 500:** ranked each January and July by median daily traded value over the 126 sessions before. The dated list is stored in `state/universe.csv`.

## 4. Buying

At the open after the retest, once queued sales are done:

- The opening price must be inside the zone. Otherwise there is no trade and no second try.
- One holding per stock and at most 40 stocks.
- Order size is 1/40 of the book's value at the last close, in whole shares, rounded down with the 0.20% cost included. Fewer than four shares is skipped.
- With more candidates than free slots, a seeded random order decides (NumPy PCG64, seed 0, saved between runs). This is how the backtest did it.
- Buying stops for the day when cash covers less than a quarter of an order.

## 5. Selling

- **Before the target:** a weekly close below the stop sells everything at the next open. Falls during the week do not count.
- **Target reached:** the first daily close at or above the target sells a quarter at the next open.
- **After the target:** a weekly close more than 10% below the highest weekly close sells the rest at the next open. The original stop still applies.

Every trade is filled at NSE's official opening price and charged 0.20%. A stock locked at one price all day is not filled. Its sale waits for the next session, but a missed buy is gone.

## 6. When something unusual happens

| Situation | What happens |
|---|---|
| Split or bonus | Shares, cost and all frozen levels are adjusted. Part shares become cash. Yahoo and NSE's own list are compared, and NSE wins when its factor fits the opening price better |
| A held stock opens more than 21.5% down or 45% up with no explanation | The ledger stops until an agent has found out why |
| The same jump in a stock not held | Its plans end, and no new breakout counts until the jump is 105 weeks old |
| Company changes its symbol | Holdings and plans follow it |
| A run is missed | The next run processes each missed session in order and marks its trades **late**. They are not a timely record |
| An unplanned holiday ends a week early | The week is closed first, then the next session is processed |
| Prices are missing or look incomplete | Nothing is traded and an email says so |

## 7. Risk limits

The frozen rules have no sector cap and no portfolio stop. These limits were set before the first session:

| Limit | Action |
|---|---|
| A book moves more than 12% in one day | Buying switches off until a person checks the data |
| A book falls 31% from its peak, 1.5 times the recent backtest's worst fall | Buying switches off and the owner decides whether to retire it |
| Down 10% or 15% from the peak | Warning |
| One sector above 25% of a book, or more than 6% at risk down to the sell levels | Warning |

**Off switch:** set `halt_buys` or `halt_all` to `true` in `config/control.json`. The first stops new buys, the second freezes everything.

The 6% warning will come on in normal running. Stops here are 20-week lows, so 40 full positions carry far more open risk than the usual 1% per trade guide allows. That is how the strategy was tested.

## 8. How it can improve

1. The **audit agent** rebuilds the whole ledger from raw prices every month and looks for errors. It cannot change anything.
2. The **improvement agent** only does health checks until book B passes the **paper gate**: 63 sessions, 30 closed trades, and results inside the range the backtest predicts. The code refuses any proposal before that.
3. After the gate it may propose one change a quarter. A proposal starts trading, as a separate book, only when the owner approves it.
4. No agent can change the default book, the risk limits or the ledger.

## 9. Records

| Record | Where |
|---|---|
| Ledger | `state/ledger.json`, `state/*.csv` |
| Starting point | `state/start.json`, the plans that were waiting after 24 December 2026 |
| Audit log | `state/audit.csv`: each run, with fingerprints of the prices and rules used |
| Database | `state/paper.db` (SQLite), rebuilt from the text files each evening |
| Excel report | `docs/paper-trading.xlsx` |

## 10. Is it proven?

No. See [the backtest audit](research/backtest-audit.md). Several checks failed, and paper trading is the real test.

This is a research tool, not investment advice.
