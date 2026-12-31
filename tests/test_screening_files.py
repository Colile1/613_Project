# Excel workbooks and several files in one check.

import base64
import io
import json
import zipfile

import pytest

from ui.screening import rules
from ui.screening.columns import guess
from ui.screening.files import FILE_STEP, place, places, read_files
from ui.screening.payments import read_payments
from ui.screening.reader import FileProblem
from ui.server import api_checks

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
STYLES = f'<styleSheet {NS}><numFmts><numFmt numFmtId="164" formatCode="dd\\/mm\\/yyyy\\ hh:mm"/><numFmt numFmtId="165" formatCode="&quot;days&quot; 0.00"/></numFmts>' \
         '<cellXfs><xf numFmtId="0"/><xf numFmtId="164"/><xf numFmtId="165"/><xf numFmtId="21"/></cellXfs></styleSheet>'


# A workbook built part by part. A cell is text, a number, or (number, style).
def workbook(rows, extra="", sheets=None, styles=STYLES):
    strings, xml = [], []

    def cell(r, c, value):
        ref = f'{chr(65 + c)}{r}'
        if value is None:
            return ""
        if isinstance(value, str):
            strings.append(value)
            return f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>'
        number, style = value if isinstance(value, tuple) else (value, 0)
        return f'<c r="{ref}" s="{style}"><v>{number}</v></c>'
    for sheet in sheets or [rows]:
        xml.append(f'<worksheet {NS}><sheetData>' + "".join(f'<row r="{r}">' + "".join(cell(r, c, v) for c, v in enumerate(row)) + '</row>' for r, row in enumerate(sheet, 1) if row) + '</sheetData></worksheet>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", f'{extra}<workbook {NS}><sheets>' + "".join(f'<sheet name="S{i}" sheetId="{i}" r:id="rId{i}"/>' for i in range(1, len(xml) + 1)) + '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships>' + "".join(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(xml) + 1)) + '</Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst {NS}>' + "".join(f'<si><t>{s}</t></si>' for s in strings) + '</sst>')
        z.writestr("xl/styles.xml", styles)
        for i, sheet in enumerate(xml, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet)
    return {"name": "book.xlsx", "workbook": base64.b64encode(out.getvalue()).decode()}


def load(*files):
    table = read_files(list(files))
    return read_payments(table, guess(table))


HEAD = ["Date", "Card", "Amount", "Shop"]


def test_workbook_gives_the_same_payments_as_the_csv():
    book = workbook([["Export for November"], ["Account", 123], None, HEAD, [(46327.5625, 1), "A", 1234.5, "Till"], [(46327.75, 1), "B", 80, None]])
    csv = {"text": "Date,Card,Amount,Shop\n2026-11-01 13:30:00,A,1234.5,Till\n2026-11-01 18:00:00,B,80,\n"}
    strip = [[{k: v for k, v in p.items() if k != "line"} for p in load(f)["payments"]] for f in (book, csv)]
    assert strip[0] == strip[1] and [p["line"] for p in load(book)["payments"]] == [5, 6]


def test_workbook_time_column_and_a_format_that_only_looks_like_a_date():
    result = load(workbook([["Date", "Time", "Amount"], ["2026-11-01", (0.5, 3), (12.5, 2)], ["2026-11-01", (0.75, 3), (13.5, 2)]]))
    assert [(p["at"], p["amount"]) for p in result["payments"]] == [("2026-11-01T12:00:00", 12.5), ("2026-11-01T18:00:00", 13.5)]


def test_card_number_damaged_by_excel_is_refused():
    result = load(workbook([HEAD, [(46327.5, 1), 4111111111111110, 5, "x"], [(46327.6, 1), "4111111111111111", 5, "x"]]))
    assert [p["card"] for p in result["payments"]] == ["Card 1 (ends 1111)"]
    assert "shortened by a spreadsheet" in result["skipped"][0]["reason"]


def test_the_fullest_sheet_is_used():
    assert read_files([workbook(None, sheets=[[["Notes", "x"]], [HEAD, [(46327.5, 1), "A", 5, "x"], [(46327.6, 1), "A", 6, "x"]]])])["sheet"] == "S2"


@pytest.mark.parametrize("data", [b"PK\x03\x04broken", b"\xd0\xcf\x11\xe0old", b"", b"PK\x05\x06" + b"\0" * 18])
def test_broken_workbooks_say_what_to_do(data):
    with pytest.raises(FileProblem):
        read_files([{"name": "x.xlsx", "workbook": base64.b64encode(data).decode()}])


def test_workbook_with_entities_is_refused():
    with pytest.raises(FileProblem):
        read_files([workbook([HEAD, HEAD], extra='<!DOCTYPE x [<!ENTITY a "aaaa">]>')])


def test_several_files_keep_their_own_line_numbers_and_one_label_per_card():
    a = {"name": "oct.csv", "text": "date,card,amount,id\n2026-10-01 10:00,4111111111111111,5,1\n2026-10-02 10:00,4111111111111111,6,2\n"}
    b = {"name": "nov.csv", "text": "card,date,amount,id\n4111111111111111,2026-10-02 10:00,6,2\n4111111111111111,2026-11-02 10:00,7,3\n,2026-11-03 10:00,7,4\n"}
    result = load(a, b)
    assert [(p["amount"], place(p["line"])) for p in result["payments"]] == [(5, "file 1, line 2"), (6, "file 1, line 3"), (7, "file 2, line 3")]
    assert {p["card"] for p in result["payments"]} == {"Card 1 (ends 1111)"}
    assert {s["reason"]: places(s["lines"]) for s in result["skipped"]} == {"Exact copy of an earlier line": "file 2, line 2", "No card": "file 2, line 4"}
    assert places([4, 5]) == "lines 4, 5" and places([4]) == "line 4" and place(2 * FILE_STEP + 14) == "file 2, line 14"


def test_files_with_other_columns_are_refused_by_name(ctx):
    files = [{"name": "a.csv", "text": "date,amount\n2026-01-01,5\n2026-01-02,5\n"}, {"name": "b.csv", "text": "date,total\n2026-01-01,5\n2026-01-02,5\n"}]
    assert api_checks.preview(ctx, {"files": files})["error"] == "b.csv has other columns than a.csv. Check it on its own."
    assert "Choose a file" in api_checks.preview(ctx, {})["error"]


def test_statement_with_debit_and_credit_columns():
    result = load({"text": "Date,Description,Debit,Credit\n2026-11-01,Fuel,500.00,\n2026-11-02,Salary,,9000.00\n2026-11-03,Food,80.00,\n"})
    assert [p["amount"] for p in result["payments"]] == [500, 80] and result["skipped"][0]["reason"] == "No amount on the line"


def test_opening_hours(ctx):
    settings = {**rules.DEFAULTS, "open_from": 7, "open_to": 20}
    assert [h for h in range(24) if rules.is_closed(h, settings)] == [0, 1, 2, 3, 4, 5, 6, 20, 21, 22, 23]
    assert [h for h in range(24) if rules.is_closed(h, {**settings, "open_from": 18, "open_to": 2})] == list(range(2, 18))
    text = "date,amount\n2026-01-01 02:14,5\n2026-01-01 12:00,6\n2026-01-01 13:00,7\n"
    check = api_checks.import_file(ctx, {"name": "x", "files": [{"text": text}], "mapping": {"when": 0, "amount": 1}})["id"]
    assert api_checks.open_check(ctx, {"id": check})["cases"] == []
    api_checks.save_settings(ctx, {"id": check, "hours_on": True})
    found = api_checks.open_check(ctx, {"id": check})["cases"]
    assert [c["reasons"][0]["text"] for c in found] == ["Paid at 02:14. Opening hours are set to 07:00 to 20:00."]
    assert "outside 07:00 to 20:00" in api_checks.export(ctx, {"id": check})["__file__"]["body"]


def test_time_zones_are_reported_as_utc():
    assert load({"text": "date,amount\n2026-01-01T10:00:00+02:00,5\n2026-01-01T11:00:00+02:00,5\n"})["in_utc"] is True
    assert load({"text": "date,amount\n2026-01-01 10:00,5\n2026-01-01 11:00,5\n"})["in_utc"] is False


def test_settings_saved_before_a_rule_existed_still_open(ctx):
    check = api_checks.import_sample(ctx, {})["id"]
    with ctx.db.tx() as c:
        c.execute("UPDATE checks SET settings = ?", (json.dumps({"fast_on": True, "fast_limit": 9}),))
    assert api_checks.open_check(ctx, {"id": check})["settings"]["hours_on"] is False
