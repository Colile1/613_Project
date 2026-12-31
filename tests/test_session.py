# Reproducible traffic and persistence.

from tests.conftest import make_context
from ui.etl.session import PipelineSession
from ui.etl.warehouse import run_pipeline
from ui.storage.db import Database

HIDDEN = {"_ts", "_offset", "_adjusted"}


def plain(events):
    return [{k: v for k, v in e.items() if k not in HIDDEN} for e in events]


def test_same_seed_gives_the_same_traffic(tmp_path):
    first, second = make_context(tmp_path / "a.db", seconds=60), make_context(tmp_path / "b.db", seconds=60)
    assert plain(first.session.events) == plain(second.session.events)
    first.db.close(), second.db.close()


def test_restarted_session_continues_exactly_where_it_stopped(tmp_path):
    whole, split = make_context(tmp_path / "a.db", seconds=90), make_context(tmp_path / "b.db", seconds=60)
    split.db.close()
    db = Database(tmp_path / "b.db")
    resumed = PipelineSession(db)
    resumed.advance(30)
    assert plain(resumed.events) == plain(whole.session.events)
    whole.db.close(), db.close()


def test_session_stops_at_its_event_limit(ctx):
    ctx.session.max_events = len(ctx.session.events)
    before = ctx.session.elapsed
    ctx.session.advance(10)
    assert ctx.session.elapsed == before


def test_every_event_is_a_payment_a_duplicate_or_dead_lettered(ctx):
    events, result = ctx.session.result()
    assert result["valid_count"] + result["duplicates_removed"] + len(result["collections"]["dead_letter"]) == len(events)
    assert result["duplicates_removed"] > 10

RESEND_CHANGES = {"ingestion_time", "is_duplicate", "sequence_number"}


def test_a_resent_event_is_identical_apart_from_its_arrival(ctx):
    first = {e["transaction_id"]: e for e in ctx.session.events if not e["is_duplicate"]}
    copies = [e for e in ctx.session.events if e["is_duplicate"]]
    assert len(copies) > 10
    for copy in copies:
        original = first[copy["transaction_id"]]
        assert {k for k in copy if copy[k] != original.get(k)} - {"_ts", "_offset", "_adjusted", "_burst", "_partition"} <= RESEND_CHANGES
        assert copy["ingestion_time"] > original["ingestion_time"]


def test_events_can_be_resent_after_the_pipeline_has_read_them(ctx):
    ctx.session.result()          # adds derived fields to the events a re-send copies from
    ctx.session.update("config", {"duplicate_prob": 0.2})
    ctx.session.advance(20)
    assert sum(e["is_duplicate"] for e in ctx.session.events[-150:]) > 5


def test_resending_every_payment_changes_no_window_spend_or_alert(ctx):
    ctx.session.update("config", {"attack_prob": 0.1})
    ctx.session.advance(90)
    policy, cards = ctx.session.policy, ctx.session.metadata
    originals = [e for e in ctx.session.events if not e["is_duplicate"]]
    twice = [copy for e in originals for copy in (dict(e), {**e, "is_duplicate": True})]
    once, doubled = (run_pipeline(events, policy, cards)["collections"] for events in (originals, twice))
    assert len(once["enriched"]) > 1000 and once["velocity"] and once["slow_velocity"] and once["high_amount"]
    for key in ("card_windows", "category_trends", "velocity", "slow_velocity", "high_amount", "enriched"):
        assert doubled[key] == once[key], key


def test_slow_attack_continues_after_a_restart(tmp_path):
    def slow_traffic(path, *parts):
        context = make_context(path, seconds=0)
        context.session.update("config", {"slow_attack_prob": 0.05})
        for seconds in parts:
            context.session.advance(seconds)
            context.db.close()
            context.db = Database(path)
            context.session = PipelineSession(context.db)
        events = plain(context.session.events)
        context.db.close()
        return events
    whole, split = slow_traffic(tmp_path / "a.db", 240), slow_traffic(tmp_path / "b.db", 100, 140)
    assert whole == split
    attacks = {}
    for ev in whole:
        if ev.get("_attack_kind") == "slow":
            attacks.setdefault(ev["_attack"], []).append(ev["_attack_left"])
    assert max(len(left) for left in attacks.values()) > 2
    assert all(left == list(range(left[0], left[0] - len(left), -1)) for left in attacks.values())
