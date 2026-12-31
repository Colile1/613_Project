# evaluation.py : how good are the fraud rules on the current session?
# The generator labels the fraud it injects (_attack for card testing,
# _fraud_injected for amount spikes). The rules never see those labels; here
# they are the ground truth for recall, precision and the money at stake.

from ui.etl import transform
from ui.etl.alerts import category_amount_alerts
from ui.etl.threshold import attack_kind, window_counts

MULTIPLIERS = [1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 15]


# Pure function: a / b, or None when there is nothing to divide by.
def ratio(a, b):
    return a / b if b else None


# Pure function: events the rules can be judged on (query payments, past the watermark, not from the Fraud Lab).
def judged(events, wm):
    return [ev for ev in transform.payments(events) if not ev.get("_lab") and (wm is None or ev["_ts"] <= wm)]


# Pure function: {attack id: kind} of the attacks that have ended. A slow attack still under way is not judged yet.
def ended_attacks(valid):
    return {ev["_attack"]: attack_kind(ev) for ev in valid if ev.get("_attack") and not ev.get("_attack_left")}


# Pure function: (attacks caught, right alerts, false alerts) of one velocity rule.
# An alert is right when its window contains attack payments.
def velocity_outcome(valid, window_s, threshold):
    fired = [label for count, label in window_counts(valid, window_s) if count > threshold]
    wrong = sum(1 for label in fired if label is None)
    return {label for label in fired if label not in (None, "near")}, len(fired) - wrong, wrong


# Pure function: one velocity rule against the kind of attack it is meant for. Recall counts attacks.
def score_velocity(rule, target, outcome, attacks):
    caught_ids, right, wrong = outcome
    caught = len(caught_ids & attacks)
    return {"rule": rule, "target": target, "fraud": len(attacks), "caught": caught,
            "alerts": right + wrong, "false_alerts": wrong,
            "recall": ratio(caught, len(attacks)), "precision": ratio(right, right + wrong)}


# Pure function: (amount / baseline, is fraud, amount) for every payment that has a baseline.
def amount_ratios(valid, wm):
    fraud = {(ev["transaction_id"], ev["amount"]) for ev in valid if ev["_fraud_injected"]}
    return [(d["amount"] / d["rolling_avg"], (d["transaction_id"], d["amount"]) in fraud, d["amount"])
            for d in category_amount_alerts(valid, 0, wm) if d["rolling_avg"]]


# Pure function: amount rule at one multiplier. Spikes without a baseline count as missed.
def score_amount(ratios, spikes, multiplier):
    hits = [(is_fraud, amount) for r, is_fraud, amount in ratios if r > multiplier]
    right = sum(1 for is_fraud, _ in hits if is_fraud)
    return {"rule": "HIGH_AMOUNT", "target": "Amount spikes", "fraud": len(spikes), "caught": right,
            "alerts": len(hits), "false_alerts": len(hits) - right,
            "recall": ratio(right, len(spikes)), "precision": ratio(right, len(hits)),
            "zar_caught": round(sum(a for is_fraud, a in hits if is_fraud), 2)}


# Pure function: the full scorecard plus the multiplier trade-off curve.
def evaluate(events, wm, policy):
    valid = judged(events, wm)
    spikes = [ev["amount"] for ev in valid if ev["_fraud_injected"]]
    ratios = amount_ratios(valid, wm)
    amount = score_amount(ratios, spikes, policy["amount_multiplier"])
    curve = [{"multiplier": m, **{k: v for k, v in score_amount(ratios, spikes, m).items() if k in ("recall", "precision", "false_alerts")}}
             for m in MULTIPLIERS]
    kinds = ended_attacks(valid)
    fast = velocity_outcome(valid, policy["velocity_window_s"], policy["velocity_threshold"])
    slow = velocity_outcome(valid, policy["slow_velocity_window_s"], policy["slow_velocity_threshold"])
    rules = [score_velocity("VELOCITY", "Fast card testing", fast, {a for a, kind in kinds.items() if kind == "fast"}),
             score_velocity("SLOW_VELOCITY", "Slow card testing", slow, {a for a, kind in kinds.items() if kind == "slow"}), amount]
    return {"payments": len(valid), "rules": rules, "curve": curve,
            "attacks": {"fraud": len(kinds), "caught": len((fast[0] | slow[0]) & set(kinds))},
            "multiplier": policy["amount_multiplier"],
            "without_baseline": len(spikes) - sum(1 for _, is_fraud, _ in ratios if is_fraud), "zar_at_risk": round(sum(spikes), 2), "zar_caught": amount["zar_caught"]}
