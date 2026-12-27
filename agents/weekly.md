# Weekly report (Saturday)

1. `python3 -m trader.run weekly`
2. Send the email. There is nothing to commit.
3. If NSE has announced a trading session on a coming weekend or holiday, add its date to `special_sessions` in `config/holidays.json`, then commit and push. In December, add the new year's holidays from the NSE circular.

If the newest date in `state/equity.csv` is not the last trading day of the week, the evening runs have failed. Do the evening job first, then this one.
