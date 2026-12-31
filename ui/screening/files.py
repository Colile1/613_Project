# files.py : one table from the files a person picked together
# Several files are read as one, so last month can show what is usual this month.
# Each line keeps the number it has in its own file: with several files, line 14 of
# the second one is stored as 20000014 and shown as "file 2, line 14".

import base64
import binascii

from ui.screening.columns import words
from ui.screening.reader import FileProblem, read_table, shape
from ui.screening.workbook import read_workbook

FILE_STEP = 10_000_000
MAX_FILES = 24
MAX_CHARACTERS = 20_000_000


# Pure function: how to name a stored line to a person.
def place(line):
    file, own = divmod(line, FILE_STEP)
    return f"file {file}, line {own}" if file else f"line {own}"


# Pure function: a list of lines in words ("lines 4, 5" or "file 1, line 4; file 2, line 5").
def places(lines):
    if len(lines) > 1 and max(lines) < FILE_STEP:
        return "lines " + ", ".join(map(str, lines))
    return "; ".join(map(place, lines))


# Pure function: the table of one file: {"name", "text"} for CSV or {"name", "workbook": base64} for Excel.
def table_of(file):
    if not file.get("workbook"):
        return read_table(str(file.get("text", "")))
    try:
        sheet, rows = read_workbook(base64.b64decode(file["workbook"], validate=True))
    except binascii.Error as exc:
        raise FileProblem("The workbook did not arrive in one piece. Load it again.") from exc
    return {**shape(even_rows(rows)), "sheet": sheet}


# Pure function: workbook rows from the header down, all equally wide. A workbook leaves out empty cells at
# the end of a row, so the header is the first row that is filled about as well as a usual row.
def even_rows(rows):
    filled = [sum(1 for c in cells if c) for _, cells in rows]
    usual = max(2, sorted(filled)[len(filled) // 2])
    below = rows[next((i for i, n in enumerate(filled) if n >= usual), 0):]
    width = max(len(cells) for _, cells in below)
    return [(line, cells + [""] * (width - len(cells))) for line, cells in below]


# Pure function: one table from all files. They must have the same columns, in any order.
def read_files(files):
    if not files:
        raise FileProblem("Choose a file first.")
    if len(files) > MAX_FILES:
        raise FileProblem(f"Choose at most {MAX_FILES} files at a time.")
    if sum(len(str(f.get("text") or f.get("workbook") or "")) for f in files) > MAX_CHARACTERS:
        raise FileProblem("Together the files are larger than 20 MB. Split them by month and check each part.")
    tables = [table_of(f) for f in files]
    if len(tables) == 1:
        return tables[0]
    first, rows = [words(c) for c in tables[0]["columns"]], []
    for n, (file, table) in enumerate(zip(files, tables), start=1):
        names = [words(c) for c in table["columns"]]
        if sorted(names) != sorted(first):
            raise FileProblem(f"{file.get('name') or 'File ' + str(n)} has other columns than {files[0].get('name') or 'the first file'}. Check it on its own.")
        order = [names.index(c) for c in first] if len(set(first)) == len(first) else range(len(first))
        rows += [(n * FILE_STEP + line, [cells[i] for i in order]) for line, cells in table["rows"]]
    return {"columns": tables[0]["columns"], "rows": rows, "sheet": tables[0].get("sheet")}
