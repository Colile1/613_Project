# timeutil.py : time helpers shared by the ETL stages
# Pure functions only: parse, floor and format UTC timestamps.

from datetime import datetime, timezone, timedelta

STAMP = "%Y-%m-%dT%H:%M:%S.%fZ"


# Pure function: parses the simulator's ISO8601 "...Z" string to an aware datetime.
def parse_iso(text):
    try:
        return datetime.fromisoformat(text[:-1] + "+00:00")      # about ten times faster than strptime
    except ValueError:      # Python 3.10 reads only 3 or 6 decimals this way
        return datetime.strptime(text, STAMP).replace(tzinfo=timezone.utc)


# Pure function: formats a window boundary (whole seconds) as ISO8601.
def iso_s(dt):
    return dt.isoformat(timespec="seconds")[:19] + "Z"


# Pure function: floors a datetime to the start of its minute.
def floor_minute(dt):
    return dt.replace(second=0, microsecond=0)


# Pure function: floors a datetime to the start of its second.
def floor_second(dt):
    return dt.replace(microsecond=0)


# Pure function: seconds between two datetimes (b - a).
def seconds_between(a, b):
    return (b - a).total_seconds()


MINUTE = timedelta(minutes=1)
