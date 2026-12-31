# columns.py : guesses which column of a file holds what
# The guess fills in the form on the page; the user has the last word.

import re

from ui.screening.values import parse_amount, parse_clock, parse_moment, tidy

# field -> (label, required, names in order of preference)
FIELDS = {
    "when": ("Date (and time)", True, ["trans date trans time", "transaction date time", "datetime", "date time", "timestamp", "event time", "transaction time",
                                       "created at", "created", "transaction date", "payment date", "posting date", "date", "datum", "time"]),
    "clock": ("Time, if it is in its own column", False, ["time", "transaction time", "payment time", "tyd"]),
    "amount": ("Amount", True, ["amount", "amt", "transaction amount", "payment amount", "gross amount", "amount zar", "value", "total", "gross", "debit", "bedrag", "price"]),
    "card": ("Card or customer", False, ["card number", "card id", "card no", "cc num", "card", "masked pan", "pan", "card last 4", "last 4", "last4", "account number", "account", "customer id", "customer", "kaart"]),
    "merchant": ("Shop or description", False, ["merchant name", "merchant", "merchant id", "shop", "store", "description", "details", "narrative", "reference description", "payee"]),
    "category": ("Category", False, ["merchant category", "category", "mcc", "type", "transaction type"]),
    "reference": ("Payment reference", False, ["transaction id", "trans num", "transaction number", "payment id", "reference", "receipt number", "receipt", "order id", "id"]),
}


# Pure function: a column name in lower case words ("TransactionID" -> "transaction id").
def words(name):
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return re.sub(r"[^a-z0-9]+", " ", spaced.lower()).strip()


# Pure function: does this column's content fit the field?
def fits(field, cells):
    filled = [c for c in cells if c]
    checks = {"when": lambda c: parse_moment(c) or parse_moment(c, False), "amount": lambda c: parse_amount(c) is not None or parse_amount(c, ",") is not None,
              "clock": lambda c: parse_clock(tidy(c))}
    if field not in checks:
        return bool(filled)
    return bool(filled) and sum(1 for c in filled if checks[field](c)) >= len(filled) / 2


# Pure function: columns whose name matches a field, best first.
def named_like(names, columns):
    exact = [i for name in names for i, c in enumerate(columns) if c == name]
    partly = [i for name in names if len(name) > 2 for i, c in enumerate(columns) if f" {name} " in f" {c} "]
    return exact + partly


# Pure function: {field: column index or None} for a table.
def guess(table, look_at=50):
    names, sample = [words(c) for c in table["columns"]], [cells for _, cells in table["rows"][:look_at]]
    taken, found = set(), {}
    for field, (_, required, wanted) in FIELDS.items():
        options = named_like(wanted, names) + (list(range(len(names))) if required else [])
        found[field] = next((i for i in options if i not in taken and fits(field, [row[i] for row in sample])), None)
        taken.add(found[field])
    if found["clock"] is not None and any((parse_moment(row[found["when"]]) or (0, 0))[1] for row in sample if found["when"] is not None):
        found["clock"] = None      # the date column already holds the time
    return found
