# Decision record: keep rules, not a model

| | |
|---|---|
| **Status** | Accepted, 2026-12-31 |
| **Decision** | Keep the three rules. Do not add a machine-learning model on simulated data |
| **Affects** | Nothing in the pipeline; the study is `ui/etl/model_study.py` |
| **Evidence** | `model_study_results.md` (reproduce with `python -m ui.etl.model_study`) |

## Question

Would a simple model catch more fraud than the three rules, for the same number of false alerts?

## Method

A logistic regression was trained on three seeds of labelled traffic and compared with the rules on three other seeds. Its alert threshold was set on the training seeds so that it raises as many false alerts there as the rules do. Two versions were tested:

1. **Same inputs as the rules:** payments by the card in 5 and in 10 minutes, and how far the amount is above its category average.
2. **One more input:** how far the amount is *below* its category average.

## Result

| Approach | Fast attacks | Slow attacks | Amount spikes | Normal payments that alert | Attack flagged at payment (median) |
|---|---|---|---|---|---|
| **The three rules (deployed)** | 100% | 98% | 100% | 0.63% | 5 |
| Model, same inputs | 100% | 89% | 94% | 0.57% | 5 |
| Model, also sees small amounts | 100% | 100% | 100% | 0.75% | 1 |

- **With the same inputs the model is worse.** It adds everything into one score with one threshold, while each rule has its own limit for its own kind of fraud.
- **With small amounts the model looks almost perfect, and that is a warning.** It flags an attack at its first payment, before there is any pattern to see. It has learned that a small payment is fraud. The simulator draws ordinary payments from a distribution in which fewer than 1 in 50 000 is under R100, and draws attack payments between R5 and R60. On real cards small payments are common, so this score would not carry over.

## Decision

Keep the rules. On this data the model is either weaker, or strong for a reason that belongs to the simulator. The rules also run directly in Stream Analytics SQL, and an analyst can see why each one fired.

## When to revisit

With labelled public card data (item 17 in `docs/improvements.md`). Small amounts may still be a useful signal there, but only real traffic can show what they cost in false alerts.

## Limits of this comparison

- One simple model was tested. Tree-based models can set separate limits per input and could match the rules.
- The false-alert budget was set on the training seeds, so the shares on the test seeds differ slightly (0.57% to 0.75%).
- The rules' limits were chosen with seeds 11, 42 and 99, the same seeds used for the comparison. This favours the rules a little.
