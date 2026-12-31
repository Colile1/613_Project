# The two fraud rules (query steps 4 and 5) at their boundaries.

import pytest

from ui.etl import alerts, transform
from ui.etl.transform import DEFAULT_POLICY


def stamped(events):
    return transform.apply_time_policy(events, DEFAULT_POLICY)


def velocity(events, threshold=5):
    return alerts.velocity_alerts(alerts.by_card(stamped(events)), threshold, None)


def test_velocity_fires_on_the_sixth_payment_not_the_fifth(event):
    events = [event(at=i) for i in range(6)]
    assert velocity(events[:5]) == []
    assert [d["velocity_count"] for d in velocity(events)] == [6]


def test_payment_exactly_one_window_old_has_left_the_window(event):
    assert velocity([event(at=t) for t in (0, 1, 2, 3, 4, 300)]) == []
    assert len(velocity([event(at=t) for t in (0, 1, 2, 3, 4, 299.9)])) == 1


def test_velocity_counts_cards_separately(event):
    assert velocity([event(at=i, card_id=f"CARD-000{i % 2}") for i in range(10)]) == []


@pytest.mark.parametrize("amount,fires", [(300.0, False), (300.01, True)])
def test_amount_rule_compares_with_the_previous_minutes_of_the_category(event, amount, fires):
    history = [event(at=i, amount=100.0) for i in range(10)]
    docs = alerts.category_amount_alerts(stamped(history + [event(at=61, amount=amount)]), 3.0, None)
    assert bool(docs) is fires
    if fires:
        assert (docs[0]["rolling_avg"], docs[0]["baseline_count"]) == (100.0, 10)


def test_amount_rule_ignores_other_categories_and_has_no_baseline_at_the_start(event):
    assert alerts.category_amount_alerts(stamped([event(at=1, amount=100.0), event(at=2, amount=9000.0)]), 3.0, None) == []
    other = [event(at=1, amount=1.0, merchant_category="fuel"), event(at=61, amount=9000.0)]
    assert alerts.category_amount_alerts(stamped(other), 3.0, None) == []


def test_category_baseline_matches_the_deployed_rule(ctx):
    events, result = ctx.session.result()
    valid = [e for e in events if transform.is_valid(e)]
    by_id = {(e["transaction_id"], e["amount"]): e for e in valid}
    for doc in result["collections"]["high_amount"]:
        ev = by_id[(doc["transaction_id"], doc["amount"])]
        average, count = alerts.category_baseline(valid, ev["merchant_category"], ev["_ts"])
        assert (round(average, 2), count) == (doc["rolling_avg"], doc["baseline_count"])
