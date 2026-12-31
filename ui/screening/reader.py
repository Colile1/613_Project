# reader.py : turns the text of a CSV file into columns and rows
# Works out the separator, skips the lines some banks put above the table, and
# copes with files that have no header.

import csv
import io
from collections import Counter

from ui.screening.values import parse_amount, parse_moment

SEPARATORS = ",;\t|"
LOOK_AT = 30


# Raised with a message the user can act on.
class FileProblem(ValueError):
    pass


# Pure function: [(line number, cells)] for one separator, blank lines left out.
def split(text, separator):
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=separator)
    try:
        return [(reader.line_num, [c.strip() for c in cells]) for cells in reader if any(c.strip() for c in cells)]
    except csv.Error as exc:
        raise FileProblem(f"Line {reader.line_num} could not be read ({exc}). Check it for a missing quote mark.") from exc


# Pure function: the most common number of cells per line.
def usual_width(rows):
    return Counter(len(cells) for _, cells in rows).most_common(1)[0][0] if rows else 0


# Pure function: the separator that gives the most columns, consistently.
def find_separator(text):
    head = "\n".join(text.splitlines()[:LOOK_AT])

    def quality(separator):
        try:
            rows = split(head, separator)
        except FileProblem:
            return 0, 0
        width = usual_width(rows)
        return (sum(len(cells) == width for _, cells in rows) if width > 1 else 0), width
    return max(SEPARATORS, key=quality)


# Pure function: True when a line holds data rather than column names.
def looks_like_data(cells):
    return any(parse_moment(c) or parse_amount(c) is not None for c in cells)


# Pure function: {"columns", "rows": [(line, cells)], "separator"} of a CSV text.
def read_table(text):
    if text.startswith("PK\x03\x04"):
        raise FileProblem("This is an Excel workbook. Open it in Excel, choose Save As, pick CSV, and load that file.")
    text = text.lstrip("\ufeff").replace("\x00", "")
    first, _, rest = text.partition("\n")
    named = first.strip().lower()
    if named.startswith("sep=") and len(named) == 5:
        separator, rows = named[-1], split(rest, named[-1])
        rows = [(line + 1, cells) for line, cells in rows]
    else:
        separator = find_separator(text)
        rows = split(text, separator)
    width = usual_width(rows)
    if width < 2:
        raise FileProblem("No table was found. The file needs at least a date column and an amount column, separated by commas, semicolons or tabs.")
    start = next(i for i, (_, cells) in enumerate(rows) if len(cells) == width)
    names = [f"Column {i + 1}" for i in range(width)] if looks_like_data(rows[start][1]) else \
        [name or f"Column {i + 1}" for i, name in enumerate(rows[start][1])]
    body = rows[start:] if looks_like_data(rows[start][1]) else rows[start + 1:]
    if not body:
        raise FileProblem("The file has column names but no payments under them.")
    return {"columns": names, "rows": [(line, (cells + [""] * width)[:width]) for line, cells in body], "separator": separator}
