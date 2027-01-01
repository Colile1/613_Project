# Saving every check as one text, and opening it on another device.

import json

import pytest

from tests.conftest import make_context
from ui.screening import work
from ui.screening.reader import FileProblem
from ui.server import api_checks, api_work


@pytest.fixture
def other(tmp_path):
    return make_context(tmp_path / "other.db", seconds=1)


def sample(ctx):
    return api_checks.import_sample(ctx, {})["id"]


def view(ctx, check):
    found = api_checks.open_check(ctx, {"id": check})
    return {k: found[k] for k in ("name", "created_at", "settings", "facts", "summary", "cases")}


def decide(ctx, check, at, verdict, note, when):
    key = api_checks.open_check(ctx, {"id": check})["cases"][at]["key"]
    api_checks.decide(ctx, {"id": check, "key": key, "verdict": verdict, "note": note})
    with ctx.db.tx() as c:
        c.execute("UPDATE check_verdicts SET decided_at = ? WHERE check_id = ? AND case_key = ?", (when, check, key))


def notes(ctx, check):
    return [c["note"] for c in api_checks.open_check(ctx, {"id": check})["cases"]][:3]


def test_another_device_shows_exactly_the_same(ctx, other):
    check = sample(ctx)
    decide(ctx, check, 0, "fraud", "called", "2027-01-01T10:00:00Z")
    api_checks.save_settings(ctx, {"id": check, "amount_limit": 9, "hours_on": True})
    saved = api_work.save(ctx, {})
    assert saved["checks"] == 1
    assert api_work.open_work(other, {"text": saved["text"]}) == {"ok": True, "added": 1, "updated": 0, "same": 0}
    assert view(other, 1) == view(ctx, check)
    assert json.loads(api_work.save(other, {})["text"]) == json.loads(saved["text"])
    assert api_work.open_work(other, {"text": saved["text"]}) == {"ok": True, "added": 0, "updated": 0, "same": 1}


def test_work_done_on_two_devices_is_joined_and_the_newest_wins(ctx, other):
    check = sample(ctx)
    api_work.open_work(other, {"text": api_work.save(ctx, {})["text"]})
    decide(ctx, check, 0, "ok", "old", "2027-01-01T10:00:00Z")
    decide(ctx, check, 1, "fraud", "only here", "2027-01-01T10:00:00Z")
    decide(other, 1, 0, "fraud", "new", "2027-01-02T10:00:00Z")
    decide(other, 1, 2, "ok", "only there", "2027-01-02T10:00:00Z")
    with ctx.db.tx() as c:
        c.execute("UPDATE checks SET settings = ?, settings_at = '2027-01-03T10:00:00Z'", (json.dumps({**api_checks.load(ctx, check)[0]["settings"], "repeat_on": False}),))
    here, there = api_work.save(ctx, {})["text"], api_work.save(other, {})["text"]
    assert api_work.open_work(ctx, {"text": there})["updated"] == 1
    assert api_work.open_work(other, {"text": here})["updated"] == 1
    assert view(ctx, check) == view(other, 1)
    assert api_checks.load(other, 1)[0]["settings"]["repeat_on"] is False
    with_all = {**api_checks.load(ctx, check)[0]["settings"], "repeat_on": True}
    api_checks.save_settings(ctx, {"id": check, **with_all})
    assert notes(ctx, check) == ["new", "only here", "only there"]


def test_nothing_to_save(ctx):
    assert "no checks" in api_work.save(ctx, {})["error"]




@pytest.mark.parametrize("change", [
    lambda c: c.pop("payments"), lambda c: c.update(payments=[]), lambda c: c["payments"][0].update(amount=float("nan")),
    lambda c: c["payments"][0].update(amount=-5), lambda c: c["payments"][0].update(at="soon"), lambda c: c["payments"][0].update(at="2026-01-01T10:00:00+02:00"),
    lambda c: c["payments"][1].update(line=c["payments"][0]["line"]), lambda c: c["payments"][0].update(line="1"), lambda c: c["payments"][0].update(card=None),
    lambda c: c["settings"].update(fast_limit=-1), lambda c: c["settings"].update(amount_limit=float("nan")), lambda c: c.update(created_at="<b>"),
    lambda c: c["verdicts"].append({"line": 99999, "case_key": 1, "verdict": "ok", "note": "", "decided_at": "2027-01-01T10:00:00Z"}),
    lambda c: c["verdicts"].append({"line": c["payments"][0]["line"], "case_key": 1, "verdict": "maybe", "note": "", "decided_at": "2027-01-01T10:00:00Z"}),
    lambda c: c["facts"].update(skipped=5)])
def test_a_wrong_file_changes_nothing(ctx, other, change):
    sample(ctx)
    found = json.loads(api_work.save(ctx, {})["text"])
    found["checks"].append(json.loads(json.dumps(found["checks"][0])))
    change(found["checks"][1])      # the first check is fine, and still must not be added
    assert "Nothing was changed" in api_work.open_work(other, {"text": json.dumps(found)})["error"]
    assert api_checks.list_checks(other, {})["checks"] == []


@pytest.mark.parametrize("text", [None, "", "[]", "5", "{}", "nonsense", '{"version":1}', '{"version":1,"checks":[5]}', "[" * 100000])
def test_text_that_is_not_saved_work(ctx, text):
    assert "Nothing was changed" in api_work.open_work(ctx, {"text": text})["error"]


def test_a_newer_file_says_so():
    with pytest.raises(FileProblem, match="newer version"):
        work.read('{"version": 2, "checks": []}')


def test_a_handmade_file_cannot_bring_in_a_card_number(ctx, other):
    sample(ctx)
    found = json.loads(api_work.save(ctx, {})["text"])
    found["checks"][0].update(name="4111 1111 1111 1111")
    found["checks"][0]["payments"][0].update(card="4111111111111111", reference="4111-1111-1111-1111", extra="x")
    api_work.open_work(other, {"text": json.dumps(found)})
    text = api_work.save(other, {})["text"]
    assert "4111111111111111" not in text and "4111 1111" not in text and "4111-1111" not in text and "extra" not in text


def test_checks_from_before_this_version_can_be_saved(ctx, other):
    check = sample(ctx)
    with ctx.db.tx() as c:
        c.execute("ALTER TABLE checks DROP COLUMN settings_at")
        c.execute("UPDATE checks SET settings = '{\"fast_limit\": 9}', facts = json_remove(facts, '$.in_utc', '$.cards_masked')")
    from ui.storage import checks
    checks.ensure_tables(ctx.db)
    assert api_work.open_work(other, {"text": api_work.save(ctx, {})["text"]})["added"] == 1
    assert view(other, 1)["settings"] == view(ctx, check)["settings"]
