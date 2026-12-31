# Reproducible traffic and persistence.

from tests.conftest import make_context
from ui.etl.session import PipelineSession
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


def test_every_event_is_either_valid_or_dead_lettered(ctx):
    events, result = ctx.session.result()
    assert result["valid_count"] + len(result["collections"]["dead_letter"]) == len(events)
