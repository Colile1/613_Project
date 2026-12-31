# engine.py : the control centre without a server
# worker.js calls boot() once, then handle() for every API request and tick()
# twice a second while the stream runs. Requests reach the same functions as in
# the local app, limited to the routes that only touch the visitor's own data.

import json
from types import SimpleNamespace

from ui.etl.session import PipelineSession
from ui.server.routes import SHARED_GET, SHARED_POST, GET_ROUTES, POST_ROUTES
from ui.sqlwh.engine import SqlWarehouse
from ui.storage import repositories as repo
from ui.storage import checks, saved_queries, saved_views
from ui.storage.db import Database

DEMO_SEED, DEMO_SECONDS = 614, 480      # first seed from 613 whose traffic holds both kinds of card testing
TICK_S = 0.5
ctx = None


class BrowserSession(PipelineSession):
    max_events = 20000      # WebAssembly is slower than desktop Python; this keeps pages responsive
    carry = 0.0

    # Marks the clock as running; the worker's timer does the work.
    def start(self, speed):
        self.speed = max(1, min(int(speed), 120))
        self.running, self.was_running, self.carry = True, False, 0.0
        self.save()

    # Marks the clock as stopped.
    def stop(self):
        self.running = False
        if hasattr(self, "session_id"):
            self.save()

    # Advances the clock by one timer tick; returns whether it is still running.
    def tick(self):
        if self.running:
            self.carry += self.speed * TICK_S
            whole = int(self.carry)
            self.carry -= whole
            if whole:
                self.advance(whole)
        return self.running


# Stands in for the process runner: nothing can be started from a web page.
class NoRunner:
    def is_running(self):
        return False


# Fills a brand-new database with a few minutes of traffic, so no page starts empty.
def seed_demo(session):
    session.rename_session(session.session_id, "Demo")
    session.reset(DEMO_SEED)
    session.advance(DEMO_SECONDS)


# Opens (or creates) the visitor's database and returns whether it was new.
def boot(path):
    global ctx
    db = Database(path, journal="MEMORY")
    saved_queries.ensure_table(db)
    saved_views.ensure_table(db)
    checks.ensure_tables(db)
    first_visit = not repo.list_sessions(db)
    session = BrowserSession(db)
    if first_visit:
        seed_demo(session)
    ctx = SimpleNamespace(db=db, session=session, runner=NoRunner(), prefs_rev=0, sql=SqlWarehouse(session, db))
    session.result()
    return first_visit


# Answers one API request: JSON text in, JSON text out.
def handle(method, path, payload):
    routes, every = (SHARED_GET, GET_ROUTES) if method == "GET" else (SHARED_POST, POST_ROUTES)
    if path not in routes:
        known = path in every
        return json.dumps({"error": "This works only in the downloaded app." if known else "not found"})
    try:
        return json.dumps(routes[path](ctx, json.loads(payload or "{}")), default=str)
    except Exception as exc:  # show the error in the page instead of stopping the engine
        return json.dumps({"error": "%s: %s" % (type(exc).__name__, exc)})


# Timer entry point for the worker.
def tick():
    return ctx.session.tick()
