# Reading other people's files: amounts, dates, columns and card numbers.

import json
from datetime import datetime

import pytest

from ui.screening.columns import guess
from ui.screening.masking import CardLabels, hide_numbers
from ui.screening.payments import read_payments
from ui.screening.reader import FileProblem, read_table
from ui.screening.values import day_first, decimal_mark, parse_amount, parse_moment

CARD = "4111 1111 1111 1111"


def load(text, days_first=None, **mapping):
    table = read_table(text)
    return read_payments(table, {**guess(table), **mapping}, days_first)


@pytest.mark.parametrize("text,mark,value", [
    ("1,234.56", ".", 1234.56), ("R 1 234,56", ",", 1234.56), ("1.234,56", ",", 1234.56), ("R12.50", ".", 12.5), ("ZAR 12", ".", 12),
    ("(45.00)", ".", -45), ("-45", ".", -45), ("R -45.10", ".", -45.1), ("45.00-", ".", -45), ("100.00 Cr", ".", -100), ("100.00 Dr", ".", 100),
    ("1\u00a0234,5", ",", 1234.5), ("1,00,000.00", ".", 100000), ("0", ".", 0), (".50", ".", 0.5), ("1'234.50", ".", 1234.5),
    ("12,50", ".", None), ("1.5", ",", None), ("", ".", None), ("abc", ".", None), ("1e5", ".", None), ("(45", ".", None), ("nan", ".", None), ("12:30", ".", None)])
def test_amounts(text, mark, value):
    assert parse_amount(text, mark) == value


def test_decimal_mark_is_decided_by_the_whole_column():
    assert decimal_mark(["1,234", "12,50"]) == ","
    assert decimal_mark(["1,234", "12.50"]) == "."
    assert decimal_mark(["1.234.567", "5"]) == ","
    assert decimal_mark(["1,234", "2,500"]) == "."


@pytest.mark.parametrize("text,expected", [
    ("2026-01-31 13:45:10", (2026, 1, 31, 13, 45, 10)), ("2026-01-31T13:45:10.123456Z", (2026, 1, 31, 13, 45, 10)), ("31/01/2026 13:45", (2026, 1, 31, 13, 45)),
    ("31-01-26 1:45 PM", (2026, 1, 31, 13, 45)), ("31 Jan 2026 12:05 am", (2026, 1, 31, 0, 5)), ("January 31, 2026", (2026, 1, 31)), ("20260131", (2026, 1, 31)),
    ("2026-01-31T13:45:10+02:00", (2026, 1, 31, 11, 45, 10)), ("1769867110", (2026, 1, 31, 13, 45, 10)), ("1769867110000", (2026, 1, 31, 13, 45, 10)),
    ("2026/01/31 13h45", (2026, 1, 31, 13, 45))])
def test_dates(text, expected):
    assert parse_moment(text)[0] == datetime(*expected)


@pytest.mark.parametrize("text", ["31/02/2026", "2026-13-01", "hello", "", "12", "2026-01-31 25:00", "31 Foo 2026", "2026-01-31 junk", "100.00", "123456"])
def test_impossible_dates_are_refused(text):
    assert parse_moment(text) is None


def test_date_order_comes_from_the_column_or_the_user():
    assert day_first(["01/02/2026", "25/02/2026"]) is True and day_first(["01/02/2026", "02/25/2026"]) is False and day_first(["01/02/2026"]) is None
    unclear = "date,amount\n03/04/2026 10:00,5\n04/05/2026 10:00,6\n"
    assert load(unclear)["date_order_unclear"] and load(unclear)["payments"][0]["at"].startswith("2026-04-03")
    assert load(unclear, days_first=False)["payments"][0]["at"].startswith("2026-03-04")
    assert not load("date,amount\n03/03/2026 10:00,5\n")["date_order_unclear"]


def test_bank_file_with_preamble_semicolons_and_negative_spending():
    result = load("Account statement\n\nDate;Description;Amount;Balance\n01/12/2026;Coffee;-45,50;100,00\n15/12/2026;Salary;20 000,00;20100,00\n31/12/2026;Fuel;-1 200,00;900,00\n")
    assert [(p["amount"], p["merchant"], p["line"]) for p in result["payments"]] == [(45.5, "Coffee", 4), (1200, "Fuel", 6)]
    assert result["skipped"] == [{"reason": "Refund or money received", "count": 1, "lines": [5]}]
    assert result["has_time"] is False and result["payments"][0]["card"] == "All payments"


def test_separate_time_column_and_file_without_header():
    assert load("Date,Time,Amount\n2026-01-01,13:05,10\n")["payments"][0]["at"] == "2026-01-01T13:05:00"
    result = load("2026-01-01 13:05,10.50,x\n2026-01-01 13:06,11.50,y\n")
    assert [p["amount"] for p in result["payments"]] == [10.5, 11.5]


def test_every_line_is_a_payment_or_skipped_with_a_reason():
    text = "id,card,time,amount\n1,A,2026-01-01 10:00,5\n1,A,2026-01-01 10:00,5\n2,,2026-01-01 10:00,5\n3,A,never,5\n4,A,2026-01-01 10:00,lots\n5,4.11111E+15,2026-01-01 10:00,5\n6,A,2026-01-01 10:00,-5\n"
    result = load(text)
    assert len(result["payments"]) == 1 and sum(s["count"] for s in result["skipped"]) == 6 and len(result["skipped"]) == 6


def test_full_card_numbers_never_leave_the_import():
    text = f"card number,time,amount,description,id\n{CARD},2026-01-01 10:00,5,paid with 5500-0055-5555-5559,4012888888881881\n4111111111111111,2026-01-01 11:00,5,x,b\n5555555555551111,2026-01-01 12:00,5,x,c\n"
    result = load(text)
    stored = json.dumps(result)
    for number in ("4111111111111111", CARD, "5500005555555559", "5500-0055-5555-5559", "4012888888881881", "5555555555551111"):
        assert number not in stored
    assert [p["card"] for p in result["payments"]] == ["Card 1 (ends 1111)", "Card 1 (ends 1111)", "Card 2 (ends 1111)"]


def test_ordinary_text_is_not_masked():
    assert hide_numbers("Order 1234567890123 at 10:00") == "Order 1234567890123 at 10:00"
    assert CardLabels().label("CARD-0042") == "CARD-0042" and CardLabels().label("**** 1234") == "**** 1234"


@pytest.mark.parametrize("text", ["", "just words\nand more", "date,amount\n", "PK\x03\x04junk", "date,amount\nx,y\nz,w"])
def test_unusable_files_say_what_to_do(text):
    with pytest.raises(FileProblem) as problem:
        load(text)
    assert len(str(problem.value)) > 30
