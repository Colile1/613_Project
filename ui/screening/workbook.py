# workbook.py : reads the rows of an Excel workbook (.xlsx) with the standard library
# An .xlsx file is a zip of XML. Dates are stored as plain numbers and only the cell's
# number format says that they are dates, so the formats are read too.

import io
import re
import zipfile
from datetime import datetime, timedelta
from functools import lru_cache
from xml.etree import ElementTree

from ui.screening.reader import FileProblem

MAX_XML = 300_000_000      # unpacked size; a small zip can hold a huge file
DATE_FORMATS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}
OLD_EXCEL = b"\xd0\xcf\x11\xe0"
SAVE_AS = "Open it in Excel, choose Save As, pick Excel Workbook (.xlsx) or CSV, and load that file."


# Pure function: a tag or attribute without its namespace. A workbook has millions of tags but few different ones.
@lru_cache(maxsize=1024)
def bare(tag):
    return tag.rsplit("}", 1)[-1]


# Pure function: the bytes of one part of the workbook ("" when it is missing). Refuses entity tricks.
def part(archive, name):
    if name not in archive.namelist():
        return b""
    if archive.getinfo(name).file_size > MAX_XML:
        raise FileProblem("The workbook is too large. Save the sheet with the payments as CSV and load that file.")
    data = archive.read(name)
    if b"<!DOCTYPE" in data[:2000]:
        raise FileProblem("The workbook is not a normal Excel file. " + SAVE_AS)
    return data


# Pure function: every element with this tag, in order.
def elements(data, tag):
    return [e for e in ElementTree.fromstring(data).iter() if bare(e.tag) == tag] if data else []


# Pure function: the text inside an element; phonetic hints for Japanese names are left out.
def text_of(element):
    if len(element) == 1 and bare(element[0].tag) == "t":
        return element[0].text or ""
    hints = {t for ph in element.iter() if bare(ph.tag) == "rPh" for t in ph.iter()}
    return "".join(t.text or "" for t in element.iter() if bare(t.tag) == "t" and t not in hints)


# Pure function: for each cell style, whether it shows a date or a time.
def date_styles(data):
    if not data:
        return []
    custom = {int(e.get("numFmtId")): re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", e.get("formatCode", "")).lower() for e in elements(data, "numFmt")}
    cells = next((e for e in elements(data, "cellXfs")), [])
    ids = [int(x.get("numFmtId", 0)) for x in cells]
    return [i in DATE_FORMATS or bool(re.search(r"[ydhs]", custom.get(i, ""))) for i in ids]


# Pure function: a stored number as the text a CSV export would hold.
def number_text(text, is_date, start):
    try:
        value = float(text)
    except ValueError:
        return text
    if is_date and 0 <= value < 2958466:
        moment = start + timedelta(seconds=round(value * 86400))
        return moment.strftime("%H:%M:%S") if value < 1 else moment.isoformat(" ")
    if abs(value) >= 1e15:
        return f"{value:.5E}"      # Excel keeps 15 digits, so the end of this number is already lost
    return str(int(value)) if value.is_integer() else repr(round(value, 6))


# Pure function: "BC" -> 54 (column index), -1 when there are no letters.
@lru_cache(maxsize=1024)
def column_index(letters):
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter) - 64
    return index - 1


# Pure function: [(row number, cells)] of one sheet, empty rows left out.
def sheet_rows(data, strings, dates, start):
    rows, count = [], 0
    table = next(iter(elements(data, "sheetData")), ())
    for row in table:
        count = int(row.get("r", count + 1))
        cells = []
        for cell in row:
            at = column_index(cell.get("r", "").rstrip("0123456789"))
            at = at if at >= 0 else len(cells)
            if at > 500:
                break
            kind, style = cell.get("t", "n"), int(cell.get("s", 0))
            value = next((e.text or "" for e in cell if bare(e.tag) == "v"), "")
            if kind == "s":
                value = strings[int(value)] if value else ""
            elif kind == "inlineStr":
                value = text_of(cell)
            elif kind == "n" and value:
                value = number_text(value, style < len(dates) and dates[style], start)
            cells += [""] * (at + 1 - len(cells))
            cells[at] = value.strip()
        if any(cells):
            rows.append((count, cells))
    return rows


# Pure function: (sheet name, rows) of the sheet with the most rows.
def read_workbook(data):
    if data[:4] == OLD_EXCEL:
        raise FileProblem("This is an old Excel file (.xls) or one with a password. " + SAVE_AS)
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        book = part(archive, "xl/workbook.xml")
        links = {e.get("Id"): e.get("Target", "").lstrip("/") for e in elements(part(archive, "xl/_rels/workbook.xml.rels"), "Relationship")}
        strings = [text_of(e) for e in elements(part(archive, "xl/sharedStrings.xml"), "si")]
        dates = date_styles(part(archive, "xl/styles.xml"))
        start = datetime(1904, 1, 1) if any(e.get("date1904") in ("1", "true") for e in elements(book, "workbookPr")) else datetime(1899, 12, 30)
        sheets = []
        for sheet in elements(book, "sheet"):
            target = links.get(next((v for k, v in sheet.attrib.items() if bare(k) == "id"), None), "")
            path = target if target.startswith("xl/") else "xl/" + target
            sheets.append((sheet.get("name", ""), sheet_rows(part(archive, path), strings, dates, start)))
    except (zipfile.BadZipFile, ElementTree.ParseError, IndexError, KeyError, NotImplementedError, RuntimeError, ValueError) as exc:
        if isinstance(exc, FileProblem):
            raise
        raise FileProblem("The workbook could not be read. " + SAVE_AS) from exc
    if not any(rows for _, rows in sheets):
        raise FileProblem("The workbook has no sheet with rows. " + SAVE_AS)
    return max(sheets, key=lambda s: len(s[1]))
