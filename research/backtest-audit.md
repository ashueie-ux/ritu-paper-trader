# Backtest audit, 27 December 2026

**Verdict: not proven. Fit for paper trading, not for real money.** The rules are clear and the engine is right, but the backtest fails gates 2 and 4 and has no unseen years left for gate 5.

Under the framework used here, failing gate 2 or 4 means a strategy is rejected for real money. It runs on paper because the owner asked for a forward test, and because paper trading is the only clean test left.

This audit was made by the session that wrote the code, so it is not independent. The audit agent's runs are.

## Results

Yearly return and worst fall, medians of 8 random orderings (4 for ten years). ₹10 lakh, whole shares, 0.20% cost per side.

| | 2017 to 2021 | Dec 2021 to Dec 2026 | Ten years |
|---|---:|---:|---:|
| **B**, quiet retest | 12.1%, fall 37.1% | 16.4%, fall 20.1% | 12.5%, fall 37.6% |
| A, no filter | 10.0%, fall 40.1% | 15.6%, fall 21.6% | 11.2%, fall 40.7% |
| C, B above 200-day average | 12.0%, fall 39.0% | 15.8%, fall 20.7% | 12.9%, fall 38.9% |
| Nifty 500, price only | 16.1%, fall 38.2% | 10.1%, fall 18.8% | 13.0%, fall 38.3% |
| Nifty 500 with dividends (TRI) | 17.5%, fall 38.1% | 11.1%, fall 18.6% | 14.2%, fall 38.1% |

- **B beat A in both halves**, on return and on worst fall. That is why it is the default.
- **Over ten years B did not beat the index.** It trailed badly in the first half and led in the second. With dividends the index made 14.2% a year against 12.5% for B. The books leave their own dividends out, so the true gap is somewhat smaller than that.
- **The 200-day rule made little difference.** C earned slightly more over ten years with a slightly larger fall, and did a little worse in the recent half.

## By year

| | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 37.6% | -20.4% | 0.8% | 9.1% | 35.5% | 2.8% | 43.4% | 17.4% | -2.3% | 10.0% |
| B | 34.1% | -11.4% | -4.1% | 11.6% | 43.9% | -1.7% | 51.7% | 19.6% | -3.6% | 8.3% |
| Nifty 500, price | 35.9% | -3.4% | 7.7% | 16.7% | 30.2% | 3.0% | 25.8% | 15.2% | 6.7% | -0.9% |

One continuous run per ordering, 12 orderings.

## Gates, book B

| Check | Needed | Result | Status |
|---|---|---|---|
| Rules can be computed | Yes | Yes | PASS |
| Engine matches the original study | Yes | All 1,854 entries. For seed 0, return and worst fall in both halves | PASS |
| Closed trades | 200 | 235 | PASS |
| Average result per trade | Above 0R | +0.70R | PASS |
| Winning years | 65% | 60% | FAIL |
| Delisted stocks included | Yes | 6 of 2,674 stocks end early, so most failures are missing | FAIL |
| Costs doubled | Positive | +0.68R | PASS |
| Best 5% of trades removed | Positive | +0.45R | PASS |
| Each setting moved about 20% either way | Positive | All 14 cases, both halves | PASS |
| Beats random entries | 95% | 99.4% overall. 44% in 2017 to 2021, 100% since | PASS |
| Probability of overfitting | Below 20% | 60% | FAIL |
| Deflated Sharpe probability | Above 95% | 93% to 94% | FAIL |
| One run on unseen years | Yes | Both halves were used to choose the rules | UNKNOWN |

Per trade over ten years, B won 61% of the time, with an average win of 63% and an average loss of 34%.

## How it was tested

1. The live signal and ledger code was run on the owner's saved Dhan prices and compared with his `selection-tests` files.
2. Settings moved: 104, 20 and 52 weeks, 40 slots, the quarter sale, the 10% trail and the 1.10 volume cap.
3. Random entries: each of the 1,854 buys was replaced by a random top-500 stock on the same day, with the same percentage stop and target and the same exits. 1,000 rounds, compared on average result per trade.
4. Overfitting: the 255 filter combinations and 7 score rules from the owner's study plus the plain rules, daily returns 2017 to 2026, 16 blocks, 12,870 splits.
5. Deflated Sharpe used 263 and 470 attempts. About 470 is a count of the variants listed in the owner's study notes, so it is an estimate.

## NSE prices against Dhan prices

The live system uses NSE's free daily files. On 58 sessions from October to December 2026, 46 trades were identical in price and quantity on both sources. Dhan prices gave three more buys, all of one stock on the edge of the top 500.

Yahoo's split list had missed four bonus issues that fell on the same day as a split, Bosch on 23 December 2026 among them. NSE's own corporate-action list is now checked every evening.

This is a research tool, not investment advice.
