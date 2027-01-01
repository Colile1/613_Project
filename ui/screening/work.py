# work.py : all checks as one text, to move them to another device
# The page locks the text with a password before it is saved (static/js/checks/vault.js).
# A file that is opened may have been made by anyone, so read() accepts only what this
# app could have written, and rebuilds every value instead of passing it on.

import json
import math
from datetime import datetime

from ui.screening.cases import VERDICTS
from ui.screening.masking import hide_numbers
from ui.screening.payments import MAX_PAYMENTS
from ui.screening.reader import FileProblem
from ui.screening.rules import clean_settings

VERSION, MAX_CHECKS = 1, 500
STAMP = "%Y-%m-%dT%H:%M:%SZ"
FACTS = ("has_time", "days_first", "date_order_unclear", "in_utc", "spent_is_negative")


# Pure function: the text for some checks.
def write(checks):
    return json.dumps({"version": VERSION, "checks": checks}, separators=(",", ":"))


# Pure function: the same moment, proven to be one.
def stamp(text):
    return datetime.strptime(text, STAMP).strftime(STAMP)


# Pure function: a whole number of at least 0.
def whole(value):
    if type(value) is not int or not 0 <= value < 1e12:
        raise ValueError("not a whole number")
    return value


# Pure function: text without a full card number, cut to a length.
def words(value, length):
    if not isinstance(value, str):
        raise ValueError("not text")
    return hide_numbers(value)[:length]


# Pure function: one payment, with its fields in the order payments.py writes them.
def payment(row):
    at, amount = datetime.fromisoformat(row["at"]), float(row["amount"])
    if at.tzinfo or not math.isfinite(amount) or amount < 0:
        raise ValueError("not a payment")
    return {"line": whole(row["line"]), "at": at.isoformat(), "amount": amount, "card": words(row["card"], 60),
            "merchant": words(row["merchant"], 80), "category": words(row["category"], 60), "reference": words(row["reference"], 60)}


# Pure function: how the original file was read. Older checks lack some of these.
def facts_of(found, count):
    skipped = [{"reason": words(s["reason"], 200), "count": whole(s["count"]), "lines": [whole(n) for n in s["lines"][:5]]} for s in found.get("skipped", [])[:20]]
    return {"skipped": skipped, "cards_masked": whole(found.get("cards_masked", 0)), "decimal_mark": words(found.get("decimal_mark", "."), 1),
            **{key: bool(found.get(key)) for key in FACTS}, "count": count}


# Pure function: one decision on one line.
def decision(row, lines):
    if row["line"] not in lines or row["verdict"] not in VERDICTS:
        raise ValueError("not a decision")
    return {"line": row["line"], "case_key": whole(row["case_key"]), "verdict": row["verdict"], "note": words(row["note"], 500), "decided_at": stamp(row["decided_at"])}


# Pure function: one check, rebuilt.
def check_of(found):
    payments = [payment(p) for p in found["payments"]]
    lines = {p["line"] for p in payments}
    if not 0 < len(payments) <= MAX_PAYMENTS or len(lines) != len(payments):
        raise ValueError("wrong number of payments")
    return {"name": words(found["name"], 120).strip() or "Untitled check", "created_at": stamp(found["created_at"]), "settings_at": stamp(found["settings_at"]),
            "settings": clean_settings(found["settings"]), "facts": facts_of(found["facts"], len(payments)),
            "payments": sorted(payments, key=lambda p: p["at"]), "verdicts": [decision(v, lines) for v in found["verdicts"]]}


# Pure function: the checks in a text, or a FileProblem. Nothing is returned when any part is wrong.
def read(text):
    try:
        found = json.loads(text)
        if whole(found["version"]) > VERSION:
            raise FileProblem("This file was made by a newer version of the app. Reload the page to get the newest version, then open the file again.")
        if len(found["checks"]) > MAX_CHECKS:
            raise FileProblem(f"The file holds more than {MAX_CHECKS} checks.")
        return [check_of(c) for c in found["checks"]]
    except FileProblem:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError) as exc:
        raise FileProblem("This file does not hold saved work, or it is damaged. Nothing was changed.") from exc
