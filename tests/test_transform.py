# Event-time handling, dead-letter routing and windows (query steps 1-3).

from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import START
from ui.etl import timeutil, transform
from ui.etl.generator import iso
from ui.etl.transform import DEFAULT_POLICY


def test_late_event_is_moved_to_the_edge_of_the_tolerance(event):
    late = event(at=0, arrives=600)
    transform.apply_time_policy([late], DEFAULT_POLICY)
    assert late["_adjusted"] == "late_arrival"
    assert late["_ts"] == START + timedelta(seconds=600 - DEFAULT_POLICY["late_tolerance_s"])


def test_event_inside_the_out_of_order_tolerance_keeps_its_time(event):
    events = [event(at=100), event(at=80, arrives=100)]
    transform.apply_time_policy(events, DEFAULT_POLICY)
    assert events[1]["_adjusted"] is None
    assert events[1]["_ts"] == START + timedelta(seconds=80)


def test_event_beyond_the_out_of_order_tolerance_is_adjusted(event):
    events = [event(at=100), event(at=40, arrives=100)]
    transform.apply_time_policy(events, DEFAULT_POLICY)
    assert events[1]["_adjusted"] == "out_of_order"
    assert events[1]["_ts"] == START + timedelta(seconds=70)


@pytest.mark.parametrize("field,value,reason", [
    ("transaction_id", None, "missing transaction_id"), ("card_id", None, "missing card_id"),
    ("amount", -5.0, "non-positive amount"), ("amount", 0, "non-positive amount"), ("merchant_category", None, "missing merchant_category")])
def test_malformed_events_go_to_dead_letter(event, field, value, reason):
    events = transform.apply_time_policy([event(**{field: value})], DEFAULT_POLICY)
    assert [d["dead_letter_detail"] for d in transform.dead_letters(events)] == [reason]
    assert not transform.is_valid(events[0])


def resent(original, at, **fields):
    return {**original, "is_duplicate": True, "sequence_number": original["sequence_number"] + 1000,
            "ingestion_time": iso(START + timedelta(seconds=at)), **fields}


def test_resent_payment_is_counted_once(event):
    first = event(at=5)
    events = transform.apply_time_policy([first, event(at=6), resent(first, 9), resent(first, 12)], DEFAULT_POLICY)
    assert transform.payments(events) == events[:2]


def test_same_id_after_the_ten_minute_memory_is_kept(event):
    first = event(at=0)
    edge, after = event(at=600, transaction_id=first["transaction_id"]), event(at=1200.001, transaction_id=first["transaction_id"])
    events = transform.apply_time_policy([first, edge, after], DEFAULT_POLICY)
    assert transform.payments(events) == [first, after]


def test_malformed_events_are_not_payments(event):
    events = transform.apply_time_policy([event(at=1, card_id=None), event(at=2)], DEFAULT_POLICY)
    assert transform.payments(events) == events[1:]


def test_tumbling_window_counts_each_event_once_and_waits_for_the_watermark(event):
    events = transform.apply_time_policy([event(at=5, amount=10.0), event(at=59, amount=30.0), event(at=60, amount=50.0)], DEFAULT_POLICY)
    docs = transform.tumbling_per_card(events, START + timedelta(seconds=60))
    assert [(d["tx_count"], d["total_amount_zar"], d["avg_amount_zar"]) for d in docs] == [(2, 40.0, 20.0)]


def test_hopping_window_puts_each_event_in_five_windows(event):
    events = transform.apply_time_policy([event(at=5)], DEFAULT_POLICY)
    assert len(transform.hopping_per_category(events, START + timedelta(minutes=30))) == 5


def test_fast_date_reading_equals_the_strict_format():
    for text in ("2026-01-01T12:00:00.000Z", "2026-12-31T23:59:59.999Z", "2024-02-29T00:00:00.123456Z", "2026-01-01T12:00:00.5Z"):
        assert timeutil.parse_iso(text) == datetime.strptime(text, timeutil.STAMP).replace(tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        timeutil.parse_iso("yesterday")
