# values.py : reads amounts and dates written the way people and banks write them
# How a column is written (decimal comma or point, day or month first) is decided
# once from the whole column. A value that does not fit is refused, never guessed:
# a wrong guess would change the alerts without any error.

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

MONTHS = {name: i + 1 for i, name in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
AMOUNT = re.compile(r"^(?P<open>[-(]?)\s*(?P<unit>[^\d.,()\-+\s]{0,4})\s*(?P<sign>[-+]?)\s*(?P<number>\d[\d.,' ]*|[.,]\d+)\s*(?P<suffix>[^\d.,()\-+]{0,6})(?P<close>[-)]?)$")
CENTS = re.compile(r"^\d*$")
WHOLE = {mark: re.compile(rf"^(\d*|\d{{1,3}}(([{group}' ])\d{{2,3}})*[{group}' ]\d{{3}})$") for mark, group in ((".", ","), (",", "."))}
NOT_DIGITS = re.compile(r"\D")
YEAR_FIRST = re.compile(r"^(\d{4})([-/.]?)(\d{1,2})\2(\d{1,2})(?!\d)")
NUMBERS = re.compile(r"^(\d{1,2})([-/. ])(\d{1,2})\2(\d{4}|\d{2})(?!\d)")
DAY_MONTH = re.compile(r"^(\d{1,2})[-/ ]([A-Za-z]{3,9})\.?[-/ ,]+(\d{4}|\d{2})(?!\d)")
MONTH_DAY = re.compile(r"^([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})(?!\d)")
CLOCK = re.compile(r"^[T ,]*(\d{1,2})[:h](\d{2})(?::(\d{2})(?:[.,](\d+))?)?\s*([AaPp])?(?:\.?[Mm]\.?)?\s*(Z|UTC|GMT|SAST|[+-]\d{2}:?\d{2})?$")
ZONE = re.compile(r":\d{2}(?:[.,]\d+)?\s*(?:Z|UTC|GMT|[+-]\d{2}:?\d{2})$")
EPOCH = re.compile(r"^(\d{10}|\d{13})$")


# Pure function: plain text without odd spaces, minus signs or quotes.
def tidy(text):
    text = " ".join(str(text or "").split())      # split() also knows the no-break spaces banks use in amounts
    return text if text.isascii() else text.replace("\u2212", "-").replace("\u2019", "'")


# Pure function: which decimal mark one amount proves, or None when it proves nothing (1,234).
def proves_mark(number):
    dots, commas = number.count("."), number.count(",")
    if dots and commas:
        return max(".,", key=number.rfind)
    mark = "." if dots else "," if commas else None
    if mark is None:
        return None
    if dots + commas > 1:
        return "," if mark == "." else "."
    return None if re.match(r"^\d{1,3}[.,]\d{3}$", number.replace(" ", "").replace("'", "")) else mark


# Pure function: the decimal mark used by a column of amounts ("." when nothing proves it).
def decimal_mark(texts):
    found = [AMOUNT.match(tidy(t)) for t in texts]
    votes = Counter(proves_mark(m["number"].strip()) for m in found if m)
    return "," if votes[","] > votes["."] else "."


# Pure function: one amount as a number, or None. Brackets, a minus or "CR" make it negative.
def parse_amount(text, mark="."):
    m = AMOUNT.match(tidy(text))
    if not m or (m["open"] == "(") != (m["close"] == ")"):
        return None
    whole, _, cents = m["number"].strip().partition(mark)
    if not CENTS.match(cents) or not WHOLE[mark].match(whole):
        return None
    value = float(NOT_DIGITS.sub("", whole) + "." + (cents or "0"))
    negative = m["open"] or m["sign"] == "-" or m["close"] or m["suffix"].strip().lower() == "cr"
    return -value if negative else value


# Pure function: True when a column of dates is written day first, False for month first, None when both fit.
def day_first(texts):
    pairs = [(int(m[1]), int(m[3])) for m in (NUMBERS.match(tidy(t)) for t in texts) if m]
    day, month = sum(a > 12 for a, _ in pairs), sum(b > 12 for _, b in pairs)
    return None if day == month else day > month


# Pure function: True when some date reads differently day first and month first (03/04/2026).
def either_order(texts):
    return any(m and m[1] != m[3] for m in (NUMBERS.match(tidy(t)) for t in texts))


# Pure function: (year, month, day, the rest of the text) or None.
def split_date(text, days_first):
    if m := YEAR_FIRST.match(text):
        if not m[2] and len(m[3] + m[4]) != 4:
            return None
        parts = int(m[1]), int(m[3]), int(m[4])
    elif m := NUMBERS.match(text):
        a, b = int(m[1]), int(m[3])
        parts = (int(m[4]), b, a) if days_first else (int(m[4]), a, b)
    elif m := DAY_MONTH.match(text):
        parts = int(m[3]), MONTHS.get(m[2][:3].lower(), 0), int(m[1])
    elif m := MONTH_DAY.match(text):
        parts = int(m[3]), MONTHS.get(m[1][:3].lower(), 0), int(m[2])
    else:
        return None
    return (parts[0] + 2000 if parts[0] < 100 else parts[0], *parts[1:], text[m.end():])


# Pure function: True when a date text carries a time zone, so parse_moment turned it into UTC.
def has_zone(text):
    return bool(EPOCH.match(text) or ZONE.search(text))


# Pure function: (seconds since midnight, offset from UTC or None), or None when it is not a time.
def parse_clock(text):
    m = CLOCK.match(text)
    if not m:
        return None
    hour, minute, second = int(m[1]), int(m[2]), int(m[3] or 0)
    if m[5]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if m[5].lower() == "p" else 0)
    if hour > 23 or minute > 59 or second > 59:
        return None
    zone = m[6]
    offset = None if zone in (None, "SAST") else timedelta(0) if zone[0] not in "+-" else \
        (1 if zone[0] == "+" else -1) * timedelta(hours=int(zone[1:3]), minutes=int(zone[-2:]))
    return timedelta(hours=hour, minutes=minute, seconds=second), offset


# Pure function: (moment, whether a time of day was given) or None. A moment with an offset becomes UTC.
def parse_moment(text, days_first=True):
    text = tidy(text)
    if EPOCH.match(text):
        return datetime.fromtimestamp(int(text[:10]), timezone.utc).replace(tzinfo=None), True
    parts = split_date(text, days_first)
    if parts is None:
        return None
    clock = parse_clock(parts[3]) if parts[3].strip(" ,") else (timedelta(0), None)
    try:
        moment = datetime(*parts[:3])
        return (moment + clock[0] - (clock[1] or timedelta(0)), bool(parts[3].strip(" ,"))) if clock else None
    except (ValueError, OverflowError):
        return None
