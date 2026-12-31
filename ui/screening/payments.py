# payments.py : turns the rows of a file into payments the rules can check
# Every line ends up either as a payment or in `skipped` with a reason.

from ui.screening.columns import FIELDS
from ui.screening.masking import CardLabels, hide_numbers, is_shortened
from ui.screening.reader import FileProblem
from ui.screening.values import day_first, decimal_mark, either_order, has_zone, parse_amount, parse_moment, tidy

MAX_PAYMENTS = 50000
ONE_CARD = "All payments"
SHOWN_LINES = 5


# Pure function: a checked {field: column index} from the form.
def clean_mapping(mapping, width):
    chosen = {}
    for field, (label, required, _) in FIELDS.items():
        value = mapping.get(field)
        chosen[field] = int(value) if value not in (None, "") else None
        if chosen[field] is not None and not 0 <= chosen[field] < width:
            raise FileProblem(f"{label}: that column does not exist.")
        if required and chosen[field] is None:
            raise FileProblem(f"Choose the column for: {label}.")
    return chosen


# Pure function: how the file writes dates and amounts. `days_first` from the form wins over the guess.
def conventions(rows, columns, days_first=None):
    dates = [cells[columns["when"]] for _, cells in rows]
    found = day_first(dates)
    mark = decimal_mark(cells[columns["amount"]] for _, cells in rows)
    amounts = [parse_amount(cells[columns["amount"]], mark) for _, cells in rows]
    spent_is_negative = sum(1 for a in amounts if a and a < 0) > sum(1 for a in amounts if a and a > 0)
    return {"days_first": days_first if days_first is not None else found is not False,
            "date_order_unclear": found is None and either_order(dates),
            "in_utc": any(has_zone(tidy(d)) for d in dates[:200]), "decimal_mark": mark, "spent_is_negative": spent_is_negative}


# Pure function: (payment, None) or (None, the reason it was skipped) for one line.
def read_payment(line, cells, columns, rules, labels):
    def cell(field):
        return tidy(cells[columns[field]]) if columns[field] is not None else ""
    moment = parse_moment(cell("when") + (" " + cell("clock") if cell("clock") else ""), rules["days_first"])
    if moment is None:
        return None, "No readable date"
    if not cell("amount"):
        return None, "No amount on the line"
    amount = parse_amount(cell("amount"), rules["decimal_mark"])
    if amount is None:
        return None, "No readable amount"
    amount = -amount if rules["spent_is_negative"] else amount
    if amount < 0:
        return None, "Refund or money received"
    if columns["card"] is not None and not cell("card"):
        return None, "No card"
    if is_shortened(cell("card")):
        return None, "Card number shortened by a spreadsheet, which loses its last digits"
    return {"line": line, "at": moment[0].isoformat(), "has_time": moment[1], "amount": round(amount, 2) + 0.0,
            "card": labels.label(cell("card")) if columns["card"] is not None else ONE_CARD,
            "merchant": hide_numbers(cell("merchant"))[:80], "category": hide_numbers(cell("category"))[:60],
            "reference": hide_numbers(cell("reference"))[:60]}, None


# Pure function: every payment of a table in time order, what was skipped and how the file was read.
def read_payments(table, mapping, days_first=None, limit=MAX_PAYMENTS):
    columns = clean_mapping(mapping, len(table["columns"]))
    rules, labels = conventions(table["rows"], columns, days_first), CardLabels()
    payments, skipped, seen = [], {}, set()
    for line, cells in table["rows"]:
        payment, reason = read_payment(line, cells, columns, rules, labels)
        if payment and payment["reference"]:
            same = tuple(payment[k] for k in ("reference", "card", "at", "amount"))
            payment, reason = (None, "Exact copy of an earlier line") if same in seen else (payment, None)
            seen.add(same)
        if payment:
            payments.append(payment)
        else:
            entry = skipped.setdefault(reason, {"reason": reason, "count": 0, "lines": []})
            entry["count"] += 1
            entry["lines"] += [line] if len(entry["lines"]) < SHOWN_LINES else []
    if not payments:
        reasons = "; ".join(f"{s['reason'].lower()} ({s['count']})" for s in skipped.values())
        raise FileProblem(f"No payments could be read: {reasons}. Check that the right columns are chosen.")
    if limit and len(payments) > limit:
        raise FileProblem(f"The file has {len(payments):,} payments and the limit is {limit:,}. Split it by month and check each part.")
    # A file with dates only would put every payment at midnight and look like one long attack.
    with_time = sum(p.pop("has_time") for p in payments) * 2 > len(payments) and any(not p["at"].endswith("T00:00:00") for p in payments)
    payments.sort(key=lambda p: p["at"])
    return {"payments": payments, "skipped": sorted(skipped.values(), key=lambda s: -s["count"]), "has_time": with_time,
            "cards_masked": labels.masked, **rules}
