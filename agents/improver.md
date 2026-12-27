# Improvement review (monthly)

Run `python3 -m trader.run review` first. Read `improvement_unlocked`.

## While it is false: health checks only

The default book has not yet passed the paper gate, so there is no forward result to learn from. Do not suggest, test or build any change to the trading rules.

1. Read the last entry in `research/audits.md`, then `state/audit.csv`, `state/skips.csv` and the last month of commits. Look for missed or late sessions, repeated alerts, sales that keep waiting and wrong-looking prices.
2. You may fix a bug in data download, reports, the dashboard or emails if every test passes and `python3 -m trader.run fetch --from-start` then `python3 -m trader.run verify` say `VERIFY OK`. Add a test for the fix. If a fix would change any trade, do not apply it. Describe it in the email.
3. Never touch `trader/engine.py`, `trader/signals.py`, `trader/ledger.py`, `trader/review.py`, `trader/risk.py`, `config/books.json`, `config/limits.json` or `state/`.
4. Append what you found to `research/notes.md` under today's date. "No change needed" is a good result. Commit and push.
5. Email a short summary with the subject `Ritu Tank paper trading: monthly review`. Give the progress to the paper gate and anything the owner must decide.

## Once it is true: at most one proposal a quarter

Do the health checks above, then:

1. Pick one problem that the logged paper results support. If there is none, stop here.
2. Record it: `python3 -m trader.run propose D1 --base B --set trail=0.12 --why "one plain sentence"`. Change one setting. Do not search past prices for the best number: they have been searched about 470 times already.
3. The proposal does nothing until the owner approves it in their own words. It would then start as a separate book in cash, and the audit agent reviews it first.
4. In the email, say what the problem is, the evidence, the change, what would prove it wrong, how many ideas have been tried and how to go back.

You cannot approve your own work, change the default book, create another agent or change a risk limit.
