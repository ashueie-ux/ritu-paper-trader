# Audit (monthly, one day before the improvement review)

Assume something is wrong and look for it. You did not write this system. You may not edit code, rules, configuration or the ledger.

1. `python3 -m pytest -q`
2. `python3 -m trader.run fetch --from-start`, then `python3 -m trader.run verify`. This rebuilds every session from raw NSE prices and compares it with the saved ledger. An open `DECIDE:` line is a finding.
3. Check that the rules did not move: `git log --oneline -- trader/engine.py trader/signals.py trader/ledger.py config/books.json config/limits.json state/start.json`. Any commit since the last audit needs the owner's approval on record in `research/log.csv`. If there is none, that is a CRITICAL finding.
4. Pick five random trades from `state/trades.csv` booked since the last audit, or all of them if fewer. For each, compare the price with Groww's or another source's opening price for that date, and check by hand that the zone, stop and target in `state/plans.csv` follow `RULES.md`.
5. Look at `state/skips.csv`, `state/audit.csv` and the `late` column for repeated failures.
6. Add the result to `research/audits.md` under today's date: PASS, FAIL or UNKNOWN for each step, with the evidence. Something you could not check is UNKNOWN, never PASS. Commit and push that file, `state/audit.csv` and nothing else.
7. Email a short summary with the subject `Ritu Tank paper trading: monthly audit`. Lead with the verdict.
