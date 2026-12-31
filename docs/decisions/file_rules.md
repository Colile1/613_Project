# Decision: rules for a file of payments

**Decided:** 31 December 2026. Results: [file_rules_results.md](file_rules_results.md).

## Question

Which rules and limits should check a CSV that somebody loads, when nothing is known about their business?

## Decision

| Rule | Starting limit |
|---|---|
| Many payments in 5 minutes | More than 5 on one card |
| Many payments in 10 minutes | More than 6 on one card |
| Unusually large amount | More than 8 times the usual amount, and among the largest 2% of the file |
| Same payment twice | Same card, amount and shop within 10 minutes |

"Usual" is the middle amount of earlier payments: of the card, or of the category, whichever is higher. So an amount is flagged only when it is unusual for this customer and for this kind of purchase. Every limit can be changed on the page.

A fifth rule, payments outside opening hours, is off until the user sets the hours. In the Sparkov data 86% of the fraud happens between 22:00 and 04:00, against 23% of honest payments, so switching it on by default would have made the scores look better. That is how its authors wrote their simulator, not a fact about shops.

## Why not the live pipeline's amount rule

It compares a payment with the last 10 minutes of its category. A small shop is often quiet for longer than that, so the rule would have nothing to compare with.

## How the limits were chosen

The first choice was 5 times the usual amount. On this project's own simulated traffic it looked perfect: all 53 labelled spikes caught and no false alerts. On the public Sparkov card data it flagged 3.1% of honest payments, about 31 in every 1,000.

A limit of 8, applied only to the largest 2%, finds the same stolen cards with less than half the false alerts. It was chosen on seven weeks of the data and then scored on five later weeks it had never seen: 25 of 26 stolen cards found, 1.23% of honest payments flagged.

Counting only the largest 1% scored better still, and was rejected because it follows the way fraud amounts are spread in this one data set.

## What this does not show

- Only 6% of the alerts in the unseen weeks were fraud. That is why every alert needs a person, and why the page calls this screening and not proof.
- The amount rule found most stolen cards but fewer than half of the fraud payments. Small fraud payments are missed.
- The two rules that count payments, and the rule for the same payment twice, found nothing in this data, which holds no rapid card testing. They are tested on this project's own simulated attacks only.
- Sparkov data is simulated too, by other people. The best known real data set (ULB, 2013) has no card column, so none of the card rules can run on it.
