# rules.py : the rules for a file of payments
# measure() does the slow work once: for every payment, the numbers the rules
# compare. flags() then applies any limits instantly, which is what makes it
# possible to try many limits in tuning.py.
# The two velocity rules count exactly like the live pipeline (etl/alerts.py).
# The amount rule differs on purpose: it looks back over earlier payments, not
# over 10 minutes, because a small shop is often quiet for longer than that.

from bisect import bisect_left, insort
from collections import defaultdict, deque
from datetime import datetime, timedelta

FAST_S, SLOW_S, REPEAT_S = 300, 600, 600
CARD_HISTORY, SHARED_HISTORY = (5, 50), (20, 200)      # (payments needed, payments remembered)
RULES = {"fast": "Many payments in 5 minutes", "slow": "Many payments in 10 minutes",
         "amount": "Unusually large amount", "repeat": "Same payment twice", "hours": "Outside opening hours"}
DEFAULTS = {"fast_on": True, "fast_limit": 5, "slow_on": True, "slow_limit": 6,
            "amount_on": True, "amount_limit": 8.0, "amount_floor": 0.0, "repeat_on": True,
            "hours_on": False, "open_from": 7, "open_to": 20}
LIMITS = {"fast_limit": (1, 1000), "slow_limit": (1, 1000), "amount_limit": (1.1, 1000), "amount_floor": (0, 1e9), "open_from": (0, 24), "open_to": (0, 24)}
LARGE_SHARE = 0.02      # only the largest 2% of the amounts in a file can be unusual (docs/decisions/file_rules.md)


# Keeps the most recent amounts of one group in order, so the middle one is quick to find.
class History:
    def __init__(self, needed, remembered):
        self.needed, self.remembered = needed, remembered
        self.recent, self.ordered = deque(), []

    def typical(self):
        n = len(self.ordered)
        return (self.ordered[(n - 1) // 2] + self.ordered[n // 2]) / 2 if n >= self.needed else None

    def add(self, amount):
        self.recent.append(amount)
        insort(self.ordered, amount)
        if len(self.recent) > self.remembered:
            del self.ordered[bisect_left(self.ordered, self.recent.popleft())]


# Pure function: how many of a card's payments fall in the window that ends at each payment.
def window_counts(payments, moments, window_s):
    size, windows, counts = timedelta(seconds=window_s), defaultdict(deque), []
    for payment, moment in zip(payments, moments):
        window = windows[payment["card"]]
        window.append(moment)
        while moment - window[0] >= size:
            window.popleft()
        counts.append(len(window))
    return counts


# Pure function: for each payment, (times its usual amount, usual amount, whose usual) or None.
# "Usual" is the middle amount of earlier payments: of the card, and of the category (of the
# whole file when there are no categories). The higher of the two counts, so an amount is
# flagged only when it is unusual for this customer and for this kind of purchase.
def amount_ratios(payments):
    cards, shared, out = defaultdict(lambda: History(*CARD_HISTORY)), defaultdict(lambda: History(*SHARED_HISTORY)), []
    for p in payments:
        groups = [("card", cards[p["card"]]), ("category", shared[p["category"]]) if p["category"] else ("file", shared[""])]
        known = [(typical, name) for name, group in groups if (typical := group.typical())]
        usual, whose = max(known, default=(None, None))
        out.append((p["amount"] / usual, usual, whose) if usual else None)
        for _, group in groups:
            group.add(p["amount"])
    return out


# Pure function: for each payment, the index of the same payment made just before it, or None.
def repeats(payments, moments):
    last, out = {}, []
    for i, p in enumerate(payments):
        key = (p["card"], p["amount"], p["merchant"])
        before = last.get(key)
        out.append(before if before is not None and p["amount"] > 0 and moments[i] - moments[before] <= timedelta(seconds=REPEAT_S) else None)
        last[key] = i
    return out


# Pure function: everything the rules compare, per payment. Payments must be in time order.
def measure(payments, has_time=True):
    moments = [datetime.fromisoformat(p["at"]) for p in payments]
    nothing = [0] * len(payments)
    return {"moments": moments, "amount": amount_ratios(payments), "has_time": has_time,
            "fast": window_counts(payments, moments, FAST_S) if has_time else nothing,
            "slow": window_counts(payments, moments, SLOW_S) if has_time else nothing,
            "repeat": repeats(payments, moments) if has_time else [None] * len(payments)}


# Pure function: the starting limits for a file. The smallest amount worth flagging depends on the
# file: 500 is large in a coffee shop and small at a car dealer. Rounded down to two figures.
def starting_settings(payments):
    amounts = sorted(p["amount"] for p in payments)
    floor = amounts[int(len(amounts) * (1 - LARGE_SHARE))]
    step = 10 ** (len(str(int(floor))) - 2) if floor >= 100 else 1
    return {**DEFAULTS, "amount_floor": float(floor // step * step)}


# Pure function: settings from a form, over the defaults and within their limits.
def clean_settings(values, base=None):
    out = dict(base or DEFAULTS)
    for key, value in (values or {}).items():
        if key in LIMITS:
            low, high = LIMITS[key]
            number = float(value)
            if not low <= number <= high:
                raise ValueError(f"{key} must be between {low:g} and {high:g}.")
            out[key] = type(DEFAULTS[key])(number)
        elif key in out:
            out[key] = bool(value)
    return out


# Pure function: is this hour outside opening hours? Hours may run past midnight (18 to 2).
def is_closed(hour, settings):
    start, end = settings["open_from"], settings["open_to"]
    return not start <= hour < end if start <= end else end <= hour < start


# Pure function: {payment index: [rules that fired]}, only for flagged payments.
def flags(payments, measured, settings):
    out = defaultdict(list)
    for rule in ("fast", "slow"):
        if settings[rule + "_on"]:
            for i, count in enumerate(measured[rule]):
                if count > settings[rule + "_limit"]:
                    out[i].append(rule)
    if settings["amount_on"]:
        for i, found in enumerate(measured["amount"]):
            if found and found[0] > settings["amount_limit"] and payments[i]["amount"] >= settings["amount_floor"]:
                out[i].append("amount")
    if settings["repeat_on"]:
        for i, before in enumerate(measured["repeat"]):
            if before is not None:
                out[i].append("repeat")
    if settings["hours_on"] and measured["has_time"]:
        for i, moment in enumerate(measured["moments"]):
            if is_closed(moment.hour, settings):
                out[i].append("hours")
    return dict(out)
