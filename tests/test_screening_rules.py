# The rules for a file of payments: same counts as the live engine, clear reasons, honest suggestions.

import json
from datetime import datetime, timedelta

import pytest

from ui.etl import alerts, transform
from ui.screening import cases, rules, sample, tuning
from ui.server import api_checks
from ui.storage import checks

START = datetime(2026, 1, 1, 12)


def pay(minute, amount=50.0, card="A", line=None, **more):
    at = START + timedelta(minutes=minute)
    return {"line": line or round(minute * 1000) + 100000, "at": at.isoformat(), "amount": amount, "card": card, "merchant": "", "category": "", "reference": "", **more}


def flagged(payments, **settings):
    return rules.flags(payments, rules.measure(payments), {**rules.DEFAULTS, **settings})


def test_velocity_counts_match_the_live_engine(ctx):
    ctx.session.update("config", {"attack_prob": 0.1, "slow_attack_prob": 0.05})
    ctx.session.advance(300)
    events, _ = ctx.session.result()
    valid = sorted(transform.payments(events), key=lambda e: e["_ts"])
    mine = [{"card": e["card_id"], "amount": e["amount"], "at": e["_ts"].isoformat(), "merchant": e["merchant_id"], "category": e["merchant_category"]} for e in valid]
    measured, groups = rules.measure(mine), alerts.by_card(valid)
    for rule, limit, window in (("fast", 5, rules.FAST_S), ("slow", 6, rules.SLOW_S)):
        live = sorted((d["card_id"], d["velocity_count"]) for d in alerts.velocity_alerts(groups, limit, None, window))
        assert live and sorted((p["card"], n) for p, n in zip(mine, measured[rule]) if n > limit) == live


def test_velocity_limit_and_window_edges():
    assert not flagged([pay(i / 10) for i in range(5)], repeat_on=False)
    assert list(flagged([pay(i / 10) for i in range(6)], repeat_on=False)) == [5]
    assert not flagged([pay(i) for i in range(6)], repeat_on=False, slow_on=False)      # the first is exactly 5 minutes old


def test_amount_must_be_unusual_for_the_card_and_for_the_category():
    coffee = [pay(i * 60, 30, card=f"C{i % 4}", category="coffee") for i in range(40)]
    tools = [pay(i * 60 + 5, 400, card=f"T{i}", category="tools") for i in range(40)]
    ordinary = sorted(coffee + tools, key=lambda p: p["at"])
    assert not flagged([*ordinary, pay(9000, 420, card="C1", category="tools")])         # normal for tools
    assert flagged([*ordinary, pay(9000, 420, card="C1", category="coffee")]) == {80: ["amount"]}
    assert not flagged([*ordinary, pay(9000, 420, card="C1", category="coffee")], amount_floor=500)
    assert rules.measure([pay(0), pay(1, 9000)])["amount"] == [None, None]              # too little history to judge


def test_same_payment_twice():
    assert flagged([pay(0, 312.4), pay(1, 312.4)]) == {1: ["repeat"]}
    assert not flagged([pay(0, 312.4), pay(11, 312.4)]) and not flagged([pay(0, 312.4), pay(1, 312.4, card="B")])
    assert not flagged([pay(0, 312.4, merchant="x"), pay(1, 312.4, merchant="y")])


def test_dates_without_times_switch_off_the_rules_that_need_them():
    payments = [pay(0, 50 + i) for i in range(30)] + [pay(1440, 50)]
    assert rules.flags(payments, rules.measure(payments, has_time=False), rules.DEFAULTS) == {}


def test_one_attack_is_one_case_with_its_numbers():
    payments = [pay(i / 10, 10 + i) for i in range(9)] + [pay(60, 10 + i / 100, line=i + 1) for i in range(6)]
    found = cases.build(payments, rules.measure(payments), rules.DEFAULTS, {})
    assert [c["flagged"] for c in found] == [4, 1]
    assert found[0]["reasons"][0]["text"] == "9 payments in 5 minutes. The limit is 5." and found[0]["amount"] == 15 + 16 + 17 + 18


def test_decisions_survive_other_limits(ctx):
    check = api_checks.import_sample(ctx, {})["id"]
    first = next(c for c in api_checks.open_check(ctx, {"id": check})["cases"] if "fast" in c["rules"])
    api_checks.decide(ctx, {"id": check, "key": first["key"], "verdict": "fraud", "note": "called the customer"})
    api_checks.save_settings(ctx, {"id": check, "fast_limit": 7})
    after = next(c for c in api_checks.open_check(ctx, {"id": check})["cases"] if set(c["lines"]) & set(first["lines"]))
    assert (after["verdict"], after["note"]) == ("fraud", "called the customer")
    api_checks.save_settings(ctx, {"id": check, "fast_limit": 3})      # flags payments nobody has looked at
    wider = next(c for c in api_checks.open_check(ctx, {"id": check})["cases"] if set(c["lines"]) & set(first["lines"]))
    assert wider["verdict"] is None and wider["note"] == "called the customer"


def test_sample_holds_every_kind_of_alert_and_no_card_number(ctx):
    check = api_checks.open_check(ctx, {"id": api_checks.import_sample(ctx, {})["id"]})
    assert {r for c in check["cases"] for r in c["rules"]} == set(rules.RULES) - {"hours"}      # off until the user sets opening hours
    assert 5 <= len(check["cases"]) <= 12 and check["facts"]["skipped"] == []
    stored = json.dumps(checks.load(ctx.db, check["id"]))
    assert not [row for row in sample.build().splitlines()[1:] if row.split(",")[2] in stored]
    for case in check["cases"]:
        around = api_checks.case_view(ctx, {"id": check["id"], "key": str(case["key"])})
        assert [r["line"] for r in around["rows"] if r["flagged"]] == case["lines"]


def test_suggestion_numbers_equal_the_result_of_applying_it(ctx):
    check = api_checks.import_sample(ctx, {})["id"]
    for case in api_checks.open_check(ctx, {"id": check})["cases"]:
        planted = "fast" in case["rules"] or "repeat" in case["rules"] or case["amount"] > 4000 or case["flagged"] == 3
        api_checks.decide(ctx, {"id": check, "key": case["key"], "verdict": "fraud" if planted else "ok"})
    before = api_checks.tuning_view(ctx, {"id": check})
    best = before["suggestion"]
    assert before["now"] == {"fraud_caught": 4, "fraud_missed": 0, "false_alarms": 4, "false_removed": 0, "undecided": 0}
    assert best["fraud_missed"] == 0 and best["false_removed"] >= 1
    api_checks.save_settings(ctx, {"id": check, best["setting"]: best["value"]})
    now = api_checks.open_check(ctx, {"id": check})["summary"]
    assert (now["fraud"], now["ok"], now["open"]) == (best["fraud_caught"], best["false_alarms"], best["undecided"])


def test_no_suggestion_without_enough_decisions_or_when_it_would_lose_fraud():
    payments = [pay(i * 100 + j / 10, 10 + j, card=f"K{i}") for i in range(6) for j in range(7)]
    measured, settings = rules.measure(payments), {**rules.DEFAULTS, "slow_on": False}
    found = cases.build(payments, measured, settings, {})

    def verdicts(answers):
        return {line: {"verdict": a, "note": "", "case_key": c["key"]} for c, a in zip(found, answers) for line in c["lines"]}
    assert tuning.explore(payments, measured, settings, verdicts(["ok"] * 4))["suggestion"] is None
    assert tuning.explore(payments, measured, settings, verdicts(["ok"] * 6))["suggestion"]["value"] == 8
    assert tuning.explore(payments, measured, settings, verdicts(["ok"] * 5 + ["fraud"]))["suggestion"] is None


@pytest.mark.parametrize("change", [{"fast_limit": 0}, {"amount_limit": "x"}, {"amount_limit": float("nan")}, {"slow_limit": None}])
def test_bad_limits_change_nothing(ctx, change):
    check = api_checks.import_sample(ctx, {})["id"]
    before = api_checks.open_check(ctx, {"id": check})["settings"]
    assert "error" in api_checks.save_settings(ctx, {"id": check, **change})
    assert api_checks.open_check(ctx, {"id": check})["settings"] == before


def test_smallest_amount_worth_flagging_comes_from_the_file():
    assert rules.starting_settings([pay(i, float(i + 1)) for i in range(1000)])["amount_floor"] == 980
    assert rules.starting_settings([pay(0, 5.0)])["amount_floor"] == 5
    assert rules.starting_settings([pay(i, 1234567.0) for i in range(9)])["amount_floor"] == 1200000


def test_deleting_a_check_removes_its_payments_from_the_file(ctx):
    check = api_checks.import_file(ctx, {"name": "x", "files": [{"text": "date,amount,description\n2026-01-01 10:00,5,findme-zebra\n2026-01-01 11:00,6,y\n"}], "mapping": {"when": 0, "amount": 1, "merchant": 2}})["id"]
    assert api_checks.list_checks(ctx, {})["checks"][0]["payments"] == 2
    api_checks.delete(ctx, {"id": check})
    assert api_checks.list_checks(ctx, {})["checks"] == [] and "no longer exists" in api_checks.open_check(ctx, {"id": check})["error"]
    ctx.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert b"findme-zebra" not in ctx.db.path.read_bytes()


def test_report_and_csv_are_safe_and_complete(ctx):
    text = "date,amount,card,description\n" + "".join(f"2026-01-01 10:0{i}:00,{10 + i},4111111111111111,{d}\n" for i, d in enumerate(["=HYPERLINK(1)", "<script>x</script>", "a", "b", "c", "+d", "e", "@f"]))
    check = api_checks.import_file(ctx, {"name": "<b>Shop</b> & Co", "files": [{"text": text}], "mapping": {"when": 0, "amount": 1, "card": 2, "merchant": 3}})["id"]
    api_checks.save_settings(ctx, {"id": check, "slow_limit": 1, "fast_on": False})
    case = api_checks.open_check(ctx, {"id": check})["cases"][0]
    api_checks.decide(ctx, {"id": check, "key": case["key"], "verdict": "fraud", "note": "<i>sure</i>"})
    page, table = (api_checks.export(ctx, {"id": check, "format": f})["__file__"] for f in ("html", "csv"))
    assert page["name"] == "b-shop-b-co-report.html" and "<script" not in page["body"] and "<i>" not in page["body"] and "&lt;i&gt;sure" in page["body"]
    assert "1 alert confirmed as fraud" in page["body"] and "More than 1 payments" in page["body"] and "in 5 minutes" not in page["body"]
    assert "4111111111111111" not in page["body"] + table["body"]
    rows = table["body"].splitlines()
    assert len(rows) == 1 + case["flagged"] and "'+d" in table["body"] and "'@f" in table["body"] and rows[1].count("Fraud") == 1
