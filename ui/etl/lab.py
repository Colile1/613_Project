# lab.py : the Fraud Lab - payments a visitor designs, sent through the live pipeline
# plan() turns a form into payments spread over simulated seconds, merge() mixes
# them into the background traffic, and explain() reports what each fraud rule
# saw. Lab payments carry a _lab marker so they never count as evaluation data.

import uuid
from datetime import timedelta

from simulator.schema import MERCHANT_CATEGORIES, CITIES
from ui.etl import transform
from ui.etl.alerts import category_baseline
from ui.etl.generator import iso

LIMITS = {"amount": (1.0, 50000.0), "count": (1, 12), "gap_s": (0, 60)}
WARM_UP_S = 120        # the amount rule needs at least one closed minute of history
BROKEN_FIELDS = ["", "transaction_id", "merchant_category"]

SCENARIOS = [
    {"key": "normal", "title": "Buy groceries", "text": "One ordinary payment. Nothing should fire.",
     "form": {"amount": 450, "category": "grocery", "count": 1, "gap_s": 0, "broken": ""}},
    {"key": "card_testing", "title": "Test a stolen card", "text": "Ten small online payments, one second apart.",
     "form": {"amount": 25, "category": "online", "count": 10, "gap_s": 1, "broken": ""}},
    {"key": "big_spend", "title": "Cash out", "text": "One very large ATM withdrawal.",
     "form": {"amount": 9500, "category": "atm", "count": 1, "gap_s": 0, "broken": ""}},
    {"key": "slow", "title": "Stay under the radar", "text": "Seven small payments, a full minute apart.",
     "form": {"amount": 25, "category": "online", "count": 7, "gap_s": 60, "broken": ""}},
    {"key": "malformed", "title": "Send bad data", "text": "A payment with its merchant category missing.",
     "form": {"amount": 300, "category": "fuel", "count": 1, "gap_s": 0, "broken": "merchant_category"}},
]


# Pure function: limits a number to an allowed range, keeping the range's type.
def clamp(value, low, high):
    return max(low, min(type(low)(float(value)), high))


# Pure function: a safe form from untrusted input.
def clean_form(raw):
    form = {key: clamp(raw.get(key, low), low, high) for key, (low, high) in LIMITS.items()}
    form["category"] = raw.get("category") if raw.get("category") in MERCHANT_CATEGORIES else "online"
    form["broken"] = raw.get("broken") if raw.get("broken") in BROKEN_FIELDS else ""
    return form


# Pure function: a card with no payment in the recent events, so earlier traffic cannot trigger an alert.
def quiet_card(cards, events, rng, recent=8000):
    busy = {ev["card_id"] for ev in events[-recent:]}
    return rng.choice([c for c in cards if c not in busy] or list(cards))


# Pure function: {second: [payment, ...]} for one lab run.
def plan(form, card_id, run_id, rng):
    planned, city = {}, rng.choice(CITIES)
    for i in range(form["count"]):
        payment = {
            "transaction_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)), "card_id": card_id,
            "merchant_id": f"MERCH-{rng.randint(1, 20):03d}", "merchant_category": form["category"],
            "amount": round(form["amount"], 2), "currency": "ZAR", "location": dict(city),
            "is_duplicate": False, "_timing": "on_time", "_malformed": form["broken"] or None,
            "_fraud_injected": False, "_burst": False, "_lab": run_id,
        }
        if form["broken"]:
            payment[form["broken"]] = None
        planned.setdefault(i * form["gap_s"], []).append(payment)
    return planned


# Pure function: hands background payments on the lab card to its neighbour, so the
# verdict depends only on the visitor's own payments.
def keep_card_free(events, planned, cards):
    card_id = next(iter(planned.values()))[0]["card_id"]
    for ev in events:
        if ev["card_id"] == card_id:
            ev["card_id"] = cards[(cards.index(card_id) + 1) % len(cards)]
    return events


# Pure function: adds lab payments to one second of traffic and renumbers it in arrival order.
def merge(events, payments, start, first_seq):
    for i, payment in enumerate(payments):
        moment = iso(start + timedelta(milliseconds=(i + 1) * 900 // (len(payments) + 1)))
        payment.update(event_time=moment, ingestion_time=moment)
    merged = sorted(events + payments, key=lambda e: e["ingestion_time"])
    for i, ev in enumerate(merged):
        ev["sequence_number"] = first_seq + i + 1
    return merged, first_seq + len(merged)


# Pure function: largest number of these payments inside one sliding window.
def busiest_window(payments, window_s):
    times = [p["_ts"] for p in payments]
    size = timedelta(seconds=window_s)
    return max((sum(1 for t in times if end - size < t <= end) for end in times), default=0)


# Pure function: (amount, (average, payments)) of the payment furthest above its category average.
def closest_to_limit(valid, payments):
    pairs = [(ev["amount"], category_baseline(valid, ev["merchant_category"], ev["_ts"])) for ev in payments]
    known = [(amount, base) for amount, base in pairs if base]
    return max(known, key=lambda p: p[0] / p[1][0]) if known else (pairs[0][0] if pairs else 0, None)


# Pure function: sequence numbers of a card's payments that raised an alert of one velocity rule.
def flagged(docs, card):
    return {d["id"].rsplit("_", 1)[1] for d in docs if d["card_id"] == card}


# Pure function: what one velocity rule saw - the busiest window against its limit.
def velocity_view(good, rows, key, window_s, threshold):
    return {"fired": any(r[key] for r in rows), "seen": busiest_window(good, window_s), "threshold": threshold, "window_s": window_s}


# Pure function: what the pipeline did with one lab run, in numbers a person can check.
def explain(events, result, policy, run_id):
    mine = [ev for ev in events if ev.get("_lab") == run_id]
    good = [ev for ev in mine if transform.is_valid(ev)]
    docs = result["collections"]
    card = mine[0]["card_id"]
    velocity, slow = flagged(docs["velocity"], card), flagged(docs["slow_velocity"], card)
    amount_ids = {d["transaction_id"] for d in docs["high_amount"] if d["card_id"] == card}
    closest, base = closest_to_limit(transform.payments(events), good)
    rows = [{"n": i + 1, "event_time": ev["event_time"], "amount": ev["amount"], "category": ev["merchant_category"],
             "dead_letter": transform.dead_letter_detail(ev), "velocity": str(ev["sequence_number"]) in velocity,
             "slow_velocity": str(ev["sequence_number"]) in slow,
             "high_amount": ev["transaction_id"] in amount_ids and ev["transaction_id"] is not None}
            for i, ev in enumerate(mine)]
    first = next((r["n"] for r in rows if r["velocity"] or r["slow_velocity"] or r["high_amount"]), None)
    return {
        "card_id": card, "payments": rows, "caught": first is not None, "caught_at": first,
        "dead_lettered": len(mine) - len(good),
        "velocity": velocity_view(good, rows, "velocity", policy["velocity_window_s"], policy["velocity_threshold"]),
        "slow_velocity": velocity_view(good, rows, "slow_velocity", policy["slow_velocity_window_s"], policy["slow_velocity_threshold"]),
        "high_amount": {"fired": any(r["high_amount"] for r in rows), "amount": closest,
                        "baseline": round(base[0], 2) if base else None, "baseline_count": base[1] if base else 0,
                        "limit": round(base[0] * policy["amount_multiplier"], 2) if base else None,
                        "multiplier": policy["amount_multiplier"]},
    }
