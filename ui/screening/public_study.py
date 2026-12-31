# public_study.py : scores the file rules on a public set of labelled card payments
# Reads the Sparkov test file (simulated by its authors, not by this project).
# The limits were chosen on the first part and are scored on the last part.
# Run:  python -m ui.screening.public_study path/to/fraudTest.csv
# Download: kaggle.com/datasets/kartik2112/fraud-detection (the data is not stored in this repository)

import sys
from pathlib import Path

from ui.screening import columns, payments, rules
from ui.screening.reader import read_table

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "decisions" / "file_rules_results.md"
PART_BYTES = 40_000_000
VERSIONS = [("8 times usual, largest 2% (used)", {}), ("5 times usual, any amount", {"amount_limit": 5.0, "amount_floor": 0.0}),
            ("8 times usual, any amount", {"amount_floor": 0.0}), ("5 times usual, largest 2%", {"amount_limit": 5.0})]


# Input wrapper: the first or the last part of the file as whole lines under the header.
def read_part(path, last=False):
    with open(path, "rb") as f:
        header = f.readline()
        if last:
            f.seek(max(len(header), Path(path).stat().st_size - PART_BYTES))
            f.readline()
        body = f.read(PART_BYTES)
    return (header + body[:body.rindex(b"\n") + 1]).decode("utf-8")


# Pure function: (payments, is each one fraud).
def labelled(text):
    table = read_table(text)
    label = table["columns"].index("is_fraud")
    fraud = {line for line, cells in table["rows"] if cells[label] == "1"}
    found = payments.read_payments(table, columns.guess(table), limit=None)["payments"]
    return found, [p["line"] in fraud for p in found]


# Pure function: caught and false alerts of one set of flagged payment indexes.
def score(rows, fraud, flagged):
    stolen = {rows[i]["card"] for i, bad in enumerate(fraud) if bad}
    right = [i for i in flagged if fraud[i]]
    return {"payments": len(right), "cards": len({rows[i]["card"] for i in right}), "of_cards": len(stolen),
            "false_rate": (len(flagged) - len(right)) / (len(fraud) - sum(fraud)), "precision": len(right) / max(1, len(flagged))}


# Pure function: one table row per version of the limits.
def study(rows, fraud):
    measured, start = rules.measure(rows), rules.starting_settings(rows)
    return [(name, score(rows, fraud, rules.flags(rows, measured, {**start, **change}))) for name, change in VERSIONS]


# Pure function: one part of the results as Markdown.
def section(title, rows, fraud):
    out = [f"## {title}", "", f"{len(rows):,} payments from {rows[0]['at'][:10]} to {rows[-1]['at'][:10]}, {sum(fraud)} of them fraud.", "",
           "| Limits | Stolen cards found | Fraud payments flagged | Honest payments flagged | Alerts that are fraud |", "|---|---|---|---|---|"]
    out += [f"| {name} | {s['cards']} of {s['of_cards']} | {s['payments']} of {sum(fraud)} | {s['false_rate']:.2%} | {s['precision']:.0%} |" for name, s in study(rows, fraud)]
    return "\n".join(out)


def main():
    parts = [("Part used to choose the limits", False), ("Part the limits had never seen", True)]
    body = "\n\n".join(section(title, *labelled(read_part(sys.argv[1], last))) for title, last in parts)
    RESULTS.write_text("# File rules on public data: results\n\nWritten by `python -m ui.screening.public_study`. All four rules are on in every row.\n\n" + body + "\n", encoding="utf-8")
    print(body)


if __name__ == "__main__":
    main()
