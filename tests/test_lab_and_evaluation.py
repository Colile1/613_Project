# Fraud Lab scenarios end to end, and the scorecard.

import pytest

from ui.etl import evaluation, lab, transform
from ui.server import api_lab

FORMS = {s["key"]: s["form"] for s in lab.SCENARIOS}


@pytest.mark.parametrize("key,caught,velocity,slow_velocity,high_amount", [
    ("normal", False, False, False, False), ("card_testing", True, True, True, False), ("big_spend", True, False, False, True), ("slow", True, False, True, False)])
def test_scenarios_have_the_outcome_the_page_promises(ctx, key, caught, velocity, slow_velocity, high_amount):
    r = api_lab.run_scenario(ctx, FORMS[key])
    assert (r["caught"], r["velocity"]["fired"], r["slow_velocity"]["fired"], r["high_amount"]["fired"]) == (caught, velocity, slow_velocity, high_amount)
    assert len(r["payments"]) == FORMS[key]["count"]


def test_card_testing_is_caught_at_the_sixth_payment(ctx):
    assert api_lab.run_scenario(ctx, FORMS["card_testing"])["caught_at"] == 6


def test_seven_payments_a_minute_apart_are_caught_and_six_are_not(ctx):
    seven = api_lab.run_scenario(ctx, FORMS["slow"])
    assert (seven["caught_at"], seven["velocity"]["seen"], seven["slow_velocity"]["seen"]) == (7, 5, 7)
    assert not api_lab.run_scenario(ctx, {**FORMS["slow"], "count": 6})["caught"]


def test_bad_data_is_dead_lettered(ctx):
    r = api_lab.run_scenario(ctx, FORMS["malformed"])
    assert r["dead_lettered"] == 1 and not r["caught"]
    assert r["payments"][0]["dead_letter"] == "missing merchant_category"


def test_lab_payments_keep_sequence_numbers_unbroken(ctx):
    api_lab.run_scenario(ctx, FORMS["card_testing"])
    assert [e["sequence_number"] for e in ctx.session.events] == list(range(1, len(ctx.session.events) + 1))


def test_background_traffic_never_uses_the_lab_card(event):
    cards = ["CARD-0001", "CARD-0002"]
    background = [event(card_id="CARD-0002"), event(card_id="CARD-0001"), event(card_id=None)]
    planned = {0: [event(card_id="CARD-0002")]}
    assert [e["card_id"] for e in lab.keep_card_free(background, planned, cards)] == ["CARD-0001", "CARD-0001", None]


def test_form_values_are_limited():
    form = lab.clean_form({"amount": 1e12, "count": 9999, "gap_s": -5, "category": "<script>", "broken": "card_id; DROP"})
    assert form == {"amount": 50000.0, "count": 12, "gap_s": 0, "category": "online", "broken": ""}


def test_full_session_reports_an_error(ctx):
    ctx.session.max_events = len(ctx.session.events) + 5
    assert "full" in api_lab.run_scenario(ctx, FORMS["normal"])["error"]


def test_lab_payments_do_not_change_the_scorecard_labels(ctx):
    api_lab.run_scenario(ctx, FORMS["card_testing"])
    events, result = ctx.session.result()
    assert not any(e.get("_lab") for e in evaluation.judged(events, result["watermark"]))


def test_scorecard_agrees_with_the_alerts_and_recall_falls_as_the_multiplier_rises(ctx):
    d = api_lab.evaluation_view(ctx, {})
    _, result = ctx.session.result()
    assert d["rules"][0]["alerts"] == len(result["collections"]["velocity"])
    assert d["rules"][1]["alerts"] == len(result["collections"]["slow_velocity"])
    assert d["rules"][2]["alerts"] == len(result["collections"]["high_amount"])
    recalls = [point["recall"] for point in d["curve"]]
    assert recalls == sorted(recalls, reverse=True)
    assert d["zar_caught"] <= d["zar_at_risk"]


def test_spike_without_history_counts_as_missed(event):
    events = transform.apply_time_policy([event(at=5, amount=9000.0, _fraud_injected=True)], transform.DEFAULT_POLICY)
    d = evaluation.evaluate(events, None, transform.DEFAULT_POLICY)
    assert (d["rules"][2]["caught"], d["rules"][2]["fraud"], d["without_baseline"]) == (0, 1, 1)


def test_scorecard_without_fraud_has_no_scores():
    d = evaluation.evaluate([], None, transform.DEFAULT_POLICY)
    assert [(r["recall"], r["precision"]) for r in d["rules"]] == [(None, None)] * 3


def test_slow_attack_is_scored_only_after_its_last_payment(event):
    def attack(payments_left):
        return transform.apply_time_policy([event(at=i * 60, _attack=9, _attack_kind="slow", _attack_left=6 - i + payments_left) for i in range(7)], transform.DEFAULT_POLICY)
    under_way, ended = (evaluation.evaluate(attack(left), None, transform.DEFAULT_POLICY) for left in (2, 0))
    assert under_way["attacks"] == {"fraud": 0, "caught": 0}
    assert ended["attacks"] == {"fraud": 1, "caught": 1}
    fast, slow, _ = ended["rules"]
    assert (fast["fraud"], slow["fraud"], slow["caught"], slow["false_alerts"]) == (0, 1, 1, 0)
