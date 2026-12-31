# File rules on public data: results

Written by `python -m ui.screening.public_study`. All four rules are on in every row.

## Part used to choose the limits

148,122 payments from 2020-06-21 to 2020-08-11, 641 of them fraud.

| Limits | Stolen cards found | Fraud payments flagged | Honest payments flagged | Alerts that are fraud |
|---|---|---|---|---|
| 8 times usual, largest 2% (used) | 65 of 68 | 270 of 641 | 1.18% | 13% |
| 5 times usual, any amount | 65 of 68 | 285 of 641 | 3.10% | 6% |
| 8 times usual, any amount | 65 of 68 | 270 of 641 | 1.55% | 11% |
| 5 times usual, largest 2% | 65 of 68 | 276 of 641 | 1.77% | 10% |

## Part the limits had never seen

147,748 payments from 2020-11-29 to 2020-12-31, 258 of them fraud.

| Limits | Stolen cards found | Fraud payments flagged | Honest payments flagged | Alerts that are fraud |
|---|---|---|---|---|
| 8 times usual, largest 2% (used) | 25 of 26 | 112 of 258 | 1.23% | 6% |
| 5 times usual, any amount | 25 of 26 | 119 of 258 | 3.12% | 3% |
| 8 times usual, any amount | 25 of 26 | 112 of 258 | 1.58% | 5% |
| 5 times usual, largest 2% | 25 of 26 | 115 of 258 | 1.86% | 4% |
