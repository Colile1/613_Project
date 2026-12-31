# model_study.py : do the fraud rules need to be a model?
# Trains a logistic regression (standard library only) on three seeds of labelled
# traffic and compares it with the three rules on three other seeds. The model's
# alert threshold is set on the training seeds so that it raises as many false
# alerts there as the rules do. Writes docs/decisions/model_study_results.md.
# Run from the project root:  python -m ui.etl.model_study

import math
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

from ui.etl import evaluation
from ui.etl.alerts import category_amount_alerts
from ui.etl.slow_velocity_study import SECONDS, normal_payments, simulate, window_sizes
from ui.etl.transform import DEFAULT_POLICY as POLICY

OUT = Path(__file__).resolve().parents[2] / "docs" / "decisions" / "model_study_results.md"
TRAIN_SEEDS, TEST_SEEDS = [1, 2, 3], [11, 42, 99]
WORKERS = 3
INPUTS = ["payments in 5 min", "payments in 10 min", "times above category average (log)", "times below category average (log)"]
MODELS = [("Model, same inputs as the rules", 3), ("Model, also sees unusually small amounts", 4)]


# Pure function: one row per payment - inputs, whether each approach may judge it, and its label.
def rows_of(payments):
    five = window_sizes(payments, POLICY["velocity_window_s"])
    ten = window_sizes(payments, POLICY["slow_velocity_window_s"])
    ratios = {d["transaction_id"]: d["amount"] / d["rolling_avg"] for d in category_amount_alerts(payments, 0, None)}
    normal, kinds, rows = normal_payments(payments), evaluation.ended_attacks(payments), []
    for ev in payments:
        ratio = ratios.get(ev["transaction_id"], 1.0)
        kind = "spike" if ev["_fraud_injected"] else kinds.get(ev.get("_attack"))
        if kind is None and id(ev) not in normal:
            continue            # attack still under way, or a payment on a card that was just attacked
        rows.append({"x": [five[id(ev)], ten[id(ev)], max(0.0, math.log(ratio)), max(0.0, -math.log(ratio))], "kind": kind,
                     "case": ev["_attack"] if ev.get("_attack") else ev["transaction_id"],
                     "rules": five[id(ev)] > POLICY["velocity_threshold"] or ten[id(ev)] > POLICY["slow_velocity_threshold"]
                     or ratio > POLICY["amount_multiplier"]})
    return rows


def run(seed, folder):
    return rows_of(simulate(seed, folder))


# Pure function: solves a small linear system by Gaussian elimination.
def solve(matrix, vector):
    a = [row[:] + [v] for row, v in zip(matrix, vector)]
    n = len(a)
    for i in range(n):
        pivot = max(range(i, n), key=lambda r: abs(a[r][i]))
        a[i], a[pivot] = a[pivot], a[i]
        for r in range(i + 1, n):
            factor = a[r][i] / a[i][i]
            a[r] = [x - factor * y for x, y in zip(a[r], a[i])]
    out = [0.0] * n
    for i in reversed(range(n)):
        out[i] = (a[i][n] - sum(a[i][j] * out[j] for j in range(i + 1, n))) / a[i][i]
    return out


# Pure function: the model's score (log-odds of fraud) for one payment.
def predict(weights, x):
    return weights[0] + sum(w * v for w, v in zip(weights[1:], x))


# Pure function: logistic regression by Newton's method with a small ridge penalty.
# Equal rows are merged with a count first, because most payments look alike.
def fit(rows, inputs, steps=15, ridge=1.0):
    groups = {}
    for r in rows:
        key = tuple(round(v, 2) for v in r["x"][:inputs])
        seen = groups.setdefault(key, [0, 0])
        seen[0] += 1
        seen[1] += r["kind"] is not None
    size = inputs + 1
    weights = [0.0] * size
    for _ in range(steps):
        gradient = [-ridge * w for w in weights]
        hessian = [[ridge * (i == j) for j in range(size)] for i in range(size)]
        for key, (n, fraud) in groups.items():
            x = (1.0, *key)
            p = 1 / (1 + math.exp(-max(-30.0, min(30.0, predict(weights, key)))))
            error, spread = fraud - n * p, n * p * (1 - p)
            for i in range(size):
                gradient[i] += error * x[i]
                for j in range(size):
                    hessian[i][j] += spread * x[i] * x[j]
        weights = [w + d for w, d in zip(weights, solve(hessian, gradient))]
    return weights


# Pure function: the score above which at most `allowed` normal payments alert.
def alert_threshold(weights, rows, allowed):
    normal = sorted((predict(weights, r["x"]) for r in rows if r["kind"] is None), reverse=True)
    return normal[allowed] if allowed < len(normal) else normal[-1]


# Pure function: cases caught per kind, false alerts, and how many payments an attack made before it was flagged.
def score(rows, fires):
    cases, false, normal = {}, 0, 0
    for r in rows:
        fired = fires(r)
        if r["kind"] is None:
            normal, false = normal + 1, false + fired
            continue
        case = cases.setdefault((r["kind"], r["case"]), {"payments": 0, "at": None})
        case["payments"] += 1
        if fired and case["at"] is None:
            case["at"] = case["payments"]
    out = {kind: (sum(1 for (k, _), c in cases.items() if k == kind and c["at"]), sum(1 for k, _ in cases if k == kind)) for kind in ("fast", "slow", "spike")}
    first = [c["at"] for (k, _), c in cases.items() if k != "spike" and c["at"]]
    return {**out, "false": false, "normal": normal, "median_at": median(first) if first else None}


# Pure function: one Markdown table row.
def table_row(label, s):
    share = [f"{s[kind][0]} of {s[kind][1]} ({s[kind][0] / max(1, s[kind][1]) * 100:.0f}%)" for kind in ("fast", "slow", "spike")]
    return f"| {label} | {' | '.join(share)} | {s['false'] / max(1, s['normal']) * 100:.2f}% | {s['median_at']:g} |"


# Pure function: the results document.
def to_markdown(results, weights):
    return "\n".join([
        "# Rules against a simple model - results", "",
        f"Generated by `python -m ui.etl.model_study`. Trained on seeds {', '.join(map(str, TRAIN_SEEDS))}, compared on seeds {', '.join(map(str, TEST_SEEDS))} "
        f"({SECONDS // 60} simulated minutes at 10 events/s each). Model: logistic regression. Its alert threshold is set on the training seeds to raise "
        "as many false alerts there as the rules. Attacks still under way at the end are not counted.", "",
        "| Approach | Fast attacks caught | Slow attacks caught | Amount spikes caught | Normal payments that alert | Attack flagged at payment (median) |",
        "|---|---|---|---|---|---|", *[table_row(label, s) for label, s in results], "",
        "Weights the models learned (log-odds of fraud per unit of input):", "",
        "| Input | " + " | ".join(label for label, _ in MODELS) + " |", "|---|" + "---|" * len(MODELS),
        *[f"| {name} | " + " | ".join(f"{w[i + 1]:.2f}" if i + 1 < len(w) else "not used" for w in weights) + " |" for i, name in enumerate(INPUTS)], ""])


# Output logic: prints and writes the results.
def display_results(markdown):
    OUT.write_text(markdown, encoding="utf-8")
    print(markdown)
    print("Written:", OUT)


def main():
    seeds = TRAIN_SEEDS + TEST_SEEDS
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(WORKERS) as pool:
        parts = list(pool.map(run, seeds, [folder] * len(seeds)))
    # Attack ids restart in every seed, so the seed becomes part of the case.
    for seed, rows in zip(seeds, parts):
        for r in rows:
            r["case"] = (seed, r["case"])
    train, test = (sum(group, []) for group in (parts[:len(TRAIN_SEEDS)], parts[len(TRAIN_SEEDS):]))
    allowed = score(train, lambda r: r["rules"])["false"]
    results, weights = [("The three rules (deployed)", score(test, lambda r: r["rules"]))], []
    for label, inputs in MODELS:
        w = fit(train, inputs)
        limit = alert_threshold(w, train, allowed)
        results.append((label, score(test, lambda r: predict(w, r["x"]) > limit)))
        weights.append(w)
    display_results(to_markdown(results, weights))


if __name__ == "__main__":
    main()
