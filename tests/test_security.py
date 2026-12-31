# The SQL guard, the local server's origin check and the file whitelist.

import http.client
import json
import threading

import pytest

from ui.integrations import project_files
from ui.server.http_handler import make_handler, static_path
from ui.server.http_server import LocalServer
from ui.server.origin import refusal

JSON = "application/json"


@pytest.mark.parametrize("sql", ["DROP TABLE events", "DELETE FROM events", "INSERT INTO events DEFAULT VALUES", "ATTACH DATABASE 'x.db' AS x",
                                 "PRAGMA journal_mode=DELETE", "SELECT 1; DROP TABLE events"])
def test_warehouse_refuses_anything_but_one_select(ctx, sql):
    assert "error" in ctx.sql.query(sql)
    assert ctx.sql.query("SELECT COUNT(*) FROM events")["rows"] == [[len(ctx.session.events)]]


def test_endless_query_is_stopped(ctx, monkeypatch):
    monkeypatch.setattr("ui.sqlwh.guard.TIME_LIMIT_S", 0.2)
    result = ctx.sql.query("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT COUNT(*) FROM n")
    assert "stopped" in result["error"]


@pytest.mark.parametrize("method,host,origin,kind,allowed", [
    ("GET", "127.0.0.1:8613", None, None, True), ("GET", "localhost:8613", None, None, True), ("GET", "[::1]:8613", None, None, True),
    ("POST", "127.0.0.1:8613", "http://127.0.0.1:8613", JSON, True),
    ("GET", "evil.example", None, None, False), ("GET", "127.0.0.1.evil.example:8613", None, None, False), ("GET", None, None, None, False),
    ("POST", "127.0.0.1:8613", "https://evil.example", JSON, False), ("POST", "127.0.0.1:8613", "http://127.0.0.1:9999", JSON, False),
    ("POST", "127.0.0.1:8613", "null", JSON, False), ("POST", "127.0.0.1:8613", None, "text/plain", False)])
def test_origin_check(method, host, origin, kind, allowed):
    assert (refusal(method, host, origin, kind) is None) is allowed


def test_running_server_blocks_cross_site_posts(ctx):
    server = LocalServer(("127.0.0.1", 0), make_handler(ctx))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        def send(headers):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            conn.request("POST", "/api/sim/advance", json.dumps({"seconds": 1}), headers)
            return conn.getresponse().status
        elapsed = ctx.session.elapsed
        assert send({"Content-Type": "text/plain", "Origin": "https://evil.example"}) == 403
        assert ctx.session.elapsed == elapsed
        assert send({"Content-Type": JSON}) == 200
        assert ctx.session.elapsed == elapsed + 1
    finally:
        server.shutdown()
        server.server_close()


def test_files_outside_the_static_folder_are_not_served():
    assert static_path("/index.html") is not None
    assert static_path("/../app.py") is None


def test_secrets_are_not_on_the_file_whitelist():
    assert not any(path.endswith(".env") or path.endswith(".db") for path, _, _ in project_files.FILES.values())
    assert project_files.get_file("../simulator/.env") is None
