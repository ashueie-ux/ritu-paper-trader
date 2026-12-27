# Evening run (weekdays after the close)

1. `python3 -m trader.run fetch` (about 3 minutes in a fresh container, so allow 10)
   - If the newest price date is not today and today was a trading day, NSE is late. Carry on; tomorrow's run catches up and marks the session late.
2. For each `DECIDE:` line, find out why the held stock jumped. Look for an exchange filing or two news reports. The ledger will not move until every question is answered.
   - Demerger or similar: `python3 -m trader.run mark-gap SYMBOL DATE demerger`
   - Real price move: `python3 -m trader.run mark-gap SYMBOL DATE real`
   - You cannot tell: do not guess. Send the failure email and stop.
3. For each `CHECK:` line about a stock in `state/ledger.json`, mention it in the final message of the run. Change nothing.
4. `python3 -m trader.run close`
5. Commit and push. Then send the email if one is ready.
