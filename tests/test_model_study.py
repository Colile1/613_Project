# The logistic regression behind the rules-against-model comparison.

import pytest

from ui.etl import model_study as study


def row(x, kind=None, case=0, rules=False):
    return {"x": x, "kind": kind, "case": case, "rules": rules}


def test_solve_finds_the_solution_even_when_rows_must_be_swapped():
    assert study.solve([[0.0, 2.0], [4.0, 1.0]], [6.0, 11.0]) == pytest.approx([2.0, 3.0])


def test_model_learns_which_input_matters():
    rows = [row([n % 10, n % 3], "slow" if n % 10 > 6 else None) for n in range(300)]
    weights = study.fit(rows, 2)
    assert weights[1] > 0.5 > abs(weights[2])
    assert study.predict(weights, [9, 0]) > 0 > study.predict(weights, [2, 0])


def test_alert_threshold_allows_exactly_the_given_number_of_false_alerts():
    rows = [row([n]) for n in range(100)] + [row([500], "spike")]
    limit = study.alert_threshold([0.0, 1.0], rows, 5)
    assert study.score(rows, lambda r: study.predict([0.0, 1.0], r["x"]) > limit)["false"] == 5


def test_score_counts_cases_and_when_each_was_first_flagged():
    rows = [row([n], "slow", case="a") for n in range(1, 8)] + [row([1], "slow", case="b"), row([9], "spike", case="c"), row([0])]
    result = study.score(rows, lambda r: r["x"][0] > 5)
    assert (result["slow"], result["spike"], result["fast"]) == ((1, 2), (1, 1), (0, 0))
    assert (result["false"], result["normal"], result["median_at"]) == (0, 1, 6)


def test_study_judges_the_same_alerts_as_the_deployed_rules(ctx):
    ctx.session.advance(420)
    events, result = ctx.session.result()
    payments = study.evaluation.judged(events, None)
    rows = study.rows_of(payments)
    normal = study.normal_payments(payments)
    flagged = {d["id"].rsplit("_", 1)[1] for key in ("velocity", "slow_velocity") for d in result["collections"][key]}
    amounts = {d["transaction_id"] for d in result["collections"]["high_amount"]}
    settled = [e for e in payments if e["_ts"] <= result["watermark"] and not e.get("_attack") and (id(e) in normal or e["_fraud_injected"])]
    expected = {e["transaction_id"] for e in settled if str(e["sequence_number"]) in flagged or e["transaction_id"] in amounts}
    by_id = {r["case"]: r["rules"] for r in rows if r["kind"] in (None, "spike")}
    assert expected and expected == {e["transaction_id"] for e in settled if by_id[e["transaction_id"]]}
