# Morning run (weekdays just after the open)

Groww comes first. If it is not connected, its sign-in has expired, or a call fails, use the NSE connector instead without asking anyone. An expired Groww sign-in is not a failed run: post no message, reconnect card or failure email about it.

1. Ask Groww `resolve_market_time_and_calendar` whether today is a trading day. If not, skip to the last step in `AGENTS.md`. Nothing to commit or send. If Groww is unavailable, go on: step 2 already uses NSE's holiday list.
2. Read `state/plan.json`. If its `for` date is not today, or no book has an order, skip to the last step in `AGENTS.md`.
3. Get live prices for every stock in the plan with Groww `get_ltp` (`segment` CASH, `query_type` Stocks, up to 10 symbols per call). Use only results whose key starts with `NSE-` and whose `symbol` matches exactly.
   - For every stock Groww did not give, call NSE `cm_get_stock_quote` (connector `Nseindia_MCP`, one symbol per call). Use it only if `symbol` matches exactly and `series` is EQ or BE. Take `openPrice`, `lastTradedPrice`, `preClosePrice` and `latestTimestamp`.
4. Save `out/live.json`. Leave out any stock you could not match.
   - From Groww: `{"SYMBOL": {"source": "Groww", "open": 0, "ltp": 0, "prev_close": 0}}`
   - From NSE: `{"SYMBOL": {"source": "NSE", "open": 0, "ltp": 0, "prev_close": 0, "time": "<latestTimestamp, copied exactly>"}}`
5. `python3 -m trader.run live out/live.json`. It ignores NSE prices that are not from today. If it prints `STOPPED`, wait two minutes, get the NSE quotes once more and repeat. If it stops again, the job has failed: send the failure email and say that both Groww and NSE were tried.
6. Commit and push. Then send the email if one is ready.

This run books no trades. The evening run does that at the official opening price.
