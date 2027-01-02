# Audits

## 2 January 2027 (first audit, sessions 28 December 2026 to 1 January 2027)

**Verdict: FAIL.** The cash, holdings and all nine booked trades are right. The list of plans the ledger started from is not: one valid plan was thrown out by mistake, and two plans are waiting that the live rules would not have created. One of those two, HEGAM, is a conditional buy for 4 January in books A and B.

| Step | Result | Evidence |
|---|---|---|
| 1. Tests | PASS | 35 passed |
| 2. Replay from raw NSE prices | PASS, with a blind spot | `VERIFY OK`, 5 sessions. No `DECIDE:` line. A second replay, written for this audit without the `trader` code, gave the same cash, equity, trades and retests on all five days. It disagreed on one waiting plan, finding 1 |
| 3. Rules unchanged | PASS | The engine, signals, ledger code, books, limits and `start.json` have one commit, d9011f0, made before the first session |
| 4a. Trade prices | PASS | 9 trades in 3 stocks, all checked. COFORGE 2180.00, LAURUSLABS 2841.00 and DATAPATTNS 4932.00 match the opening prices from Yahoo and from the NSE connector. Groww was not connected |
| 4b. Levels of the traded plans | PASS | Zone, stop and target of all three recalculated from weekly candles and equal |
| 4c. Other plans | FAIL | Findings 1 to 3. All 14 plans created on 1 January are right, and so are 62 starting plans |
| 4d. Starting plans from before the week of 30 October 2026 | UNKNOWN | 22 plans. The downloaded prices are too short to recalculate them |
| 5. Skips, run log, late marks | PASS | No late session and every evening run was ok. One failure: the morning run of 28 December (Groww sign-in expired), since given an NSE fallback. All 18 skips follow the rules |
| Top 500 lists | PASS | Both half-year lists recalculated, no differences |
| Research claims | UNKNOWN | See below |

### Findings

1. **HIGH: a split was applied twice to BOSCHLTD:1404.** `state/start.json` already holds this plan at prices after the split and bonus of 23 December (target 3817), but its `applied` list is empty. On 28 December `_actions` in `trader/ledger.py` multiplied it by 0.05 again, which made the target 190.85. The stock traded near 2800, so the plan was ended as "reached the target before a retest". That did not happen. With the date marked as applied, the same code keeps the plan waiting (zone 2540.00 to 2623.75, stop 1985.25, target 3817.00). The lowest price since is 2745, so no trade has been missed yet. It is the only starting plan with a split between its breakout and 24 December.
2. **HIGH: HEGAM:1404 should not exist under section 6 of the rules.** The stock fell 64% at the open on its demerger, 7 September 2026. `data/adjustments.csv` records that as unexplained, and section 6 says no breakout counts until such a jump is 105 weeks old. The live code run on that week does not create the plan. It is in `start.json`, which was made from another price source. It had its retest on 1 January, so books A and B will buy on 4 January if it opens between 293.36 and 317.40.
3. **LOW: OLIL:1403 and KRISHNADEF:1404 also fail the live data rule.** NSE's main-board files hold no price for them before 26 November 2026 and 30 December 2025, and the rules need 105 full weeks. KRISHNADEF has already ended without a trade. OLIL is still waiting but is not in the top 500, so it cannot be bought before July.
4. **MEDIUM: `verify` cannot see findings 1 to 3.** It repeats the same code from the same `start.json`, and compares plan names but not their levels, and not `trades.csv`.
5. **LOW: the change of 28 December to `trader/run.py` and the morning job is not in `research/log.csv`.** The commit says the owner asked for it. It changes no trading rule.
6. **LOW: the 31% retirement limit is described as 1.5 times the recent backtest's worst fall.** For book B that is 30.2% (1.5 x 20.1%). Book B also fell 37.6% in the ten-year test, so a repeat would trip the limit.

### Research claims (first audit only)

- **Not reproducible from this repository: UNKNOWN.** The backtest code, its prices, the trade list and the 263 variants are not here. That covers the returns, the 1,854 matching entries, the 235 trades, the R figures, the random-entry test, the overfitting figure and `expected.json`. "The engine is right" therefore rests on the builder's word.
- **Index figures: PASS.** Recalculated from Yahoo and NSE Indices. Ten years: 13.0% a year on price and 14.2% with dividends. Every calendar year agrees within 0.1 point.
- **The 16.4% a year for book B since December 2021 needs a caveat.** Each half starts again from cash. The report's own by-year table, one continuous run, compounds to about 13.3% a year for 2022 to 2026 (book A also about 13.3%, against 15.6%). It is still ahead of the index, but by less. On that table B has almost no lead over A in the recent half.
- **"Beats random entries: PASS" is generous.** The result was 44% in 2017 to 2021, no better than chance. The pass comes from the later years only.
- **Small mismatches:** the Deflated Sharpe figure is "93% to 94%" in one file and "93%" in the other, and the average result is +0.70R in the report but 0.717R in `expected.json`, which used more orderings.
- The overall verdict of the backtest audit, not proven and paper only, stands.

### Needs the owner

- Before the open on 4 January: whether HEGAM may trade. Leaving it breaks section 6. `halt_buys` in `config/control.json` stops it, along with every other buy.
- Whether to put the BOSCHLTD plan back and remove OLIL. Both change the ledger, so they need approval and a line in `research/log.csv`.

Nothing was changed by this audit.
