# conftest.py : shared fixtures - a seeded pipeline session in a temporary database

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.etl.session import PipelineSession  # noqa: E402
from ui.sqlwh.engine import SqlWarehouse  # noqa: E402
from ui.storage import checks, saved_queries, saved_views  # noqa: E402
from ui.storage.db import Database  # noqa: E402

START = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


# Opens a session on a database file with a fixed seed and start time.
def make_context(path, seed=7, seconds=180):
    db = Database(path)
    saved_queries.ensure_table(db)
    saved_views.ensure_table(db)
    checks.ensure_tables(db)
    session = PipelineSession(db)
    session.reset(seed)
    session.clock = START
    session.advance(seconds)
    return SimpleNamespace(db=db, session=session, prefs_rev=0, sql=SqlWarehouse(session, db))


@pytest.fixture
def ctx(tmp_path):
    context = make_context(tmp_path / "test.db")
    yield context
    context.db.close()


# Builds one valid event `at` seconds after START; keyword arguments replace fields.
@pytest.fixture
def event():
    counter = iter(range(1, 100000))

    def build(at=0.0, arrives=None, **fields):
        def stamp(seconds):
            return (START + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        n = next(counter)
        return {"transaction_id": f"{n:08d}-tx", "card_id": "CARD-0001", "merchant_id": "MERCH-001", "merchant_category": "grocery",
                "amount": 100.0, "currency": "ZAR", "event_time": stamp(at), "ingestion_time": stamp(at if arrives is None else arrives),
                "is_duplicate": False, "sequence_number": n, "_partition": 0, "_timing": "on_time", "_malformed": None,
                "_fraud_injected": False, **fields}
    return build
