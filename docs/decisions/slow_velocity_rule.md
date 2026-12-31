# Decision record: a second velocity window

| | |
|---|---|
| **Status** | Accepted, 2026-12-31 |
| **Decision** | Keep query 4 and add query 7: alert when a card makes more than 6 payments in 10 minutes |
| **Affects** | `asa/query.sql` query 7, `ui/etl/alerts.py`, `ui/etl/warehouse.py`; new alert type `SLOW_VELOCITY` |
| **Evidence** | `slow_velocity_results.md` (reproduce with `python -m ui.etl.slow_velocity_study`) |

## Problem

Query 4 fires above 5 payments in 5 minutes. A fraudster who tests a stolen card once a minute never has more than 5 payments in one window. The "Stay under the radar" attack in the Fraud Lab did exactly this and got through.

## Method

The simulator now also produces slow attacks: one card, 6-12 online payments of R5 to R60, spaced 30-120 seconds apart. Ten candidate windows were measured on the same traffic over three seeds. The target is the one set for query 4: at most 1% of normal payments may alert, counting both velocity rules together.

## Options

| Rule, next to query 4 | Slow attacks caught | Normal payments that alert |
|---|---|---|
| None (query 4 alone) | 69% | 0.12% |
| More than 6 in 7 min | 85% | 0.17% |
| **More than 6 in 10 min (chosen)** | **98%** | **0.55%** |
| More than 7 in 15 min | 98% | 0.98% |
| More than 8 in 15 min | 92% | 0.36% |
| More than 5 in 10 min, only payments up to R100 | 100% | 0.12% |

- **More than 6 in 7 min** has fewer false alerts but misses one slow attack in seven.
- **More than 7 in 15 min** catches the same share as the chosen rule with nearly twice the false alerts, and sits at the edge of the target.
- **Counting only small payments** looks perfect and was rejected. The simulator almost never makes a normal payment under R100, so the test cannot show what the rule would cost on real cards, where small payments are common. It is worth testing on public card data (item 17 in `docs/improvements.md`).

## Consequences

- The two velocity rules together raise more than four times as many false alerts as query 4 alone, 0.55% of normal payments against 0.12%. This is the price of catching slow attacks.
- A fast attack now raises both alert types. The analyst queue groups alerts by card, so it still shows one row.
- Six payments a minute apart, or payments spaced further apart than about 100 seconds, still get through. Any count over a fixed window has such a limit.
- Query 7 keeps 10 minutes of state per card instead of 5. Its cost in streaming units has not been measured on Azure.
