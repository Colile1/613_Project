# The in-browser edition: what may be called, and what is published.

import importlib.util
import json
import re
import zipfile
from pathlib import Path

import pytest

from ui.browser import engine
from ui.server.routes import LOCAL_GET, LOCAL_POST

ROOT = Path(__file__).resolve().parents[1]


# Loads site/build.py by path ("site" is also a standard library module).
def load_builder():
    spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def call(method, path, payload=None):
    return json.loads(engine.handle(method, path, json.dumps(payload or {})))


@pytest.fixture
def browser(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "DEMO_SECONDS", 120)
    assert engine.boot(tmp_path / "store.db") is True
    yield tmp_path / "store.db"
    engine.ctx.db.close()


def test_first_visit_has_data_and_next_visit_keeps_it(browser):
    events = call("GET", "/api/status")["sim"]["events"]
    assert events > 500
    engine.ctx.db.close()
    assert engine.boot(browser) is False
    assert call("GET", "/api/status")["sim"]["events"] == events


def test_clock_runs_on_ticks_without_threads(browser):
    before = engine.ctx.session.elapsed
    assert engine.tick() is False and engine.ctx.session.elapsed == before
    call("POST", "/api/sim/start", {"speed": 10})
    assert engine.tick() is True and engine.ctx.session.elapsed == before + 5
    call("POST", "/api/sim/stop")
    assert engine.tick() is False


@pytest.mark.parametrize("method,path", [("GET", p) for p in LOCAL_GET] + [("POST", p) for p in LOCAL_POST])
def test_local_only_endpoints_are_refused(browser, method, path):
    assert call(method, path) == {"error": "This works only in the downloaded app."}


def test_errors_are_reported_not_raised(browser):
    assert "error" in call("POST", "/api/sessions/switch", {})
    assert call("GET", "/api/nothing") == {"error": "not found"}


def test_site_is_switched_to_the_browser_edition_and_holds_no_secrets(tmp_path):
    dist = load_builder().build(tmp_path / "dist", with_runtime=False)
    page = (dist / "index.html").read_text(encoding="utf-8")
    assert '<meta name="edition" content="browser">' in page and "Content-Security-Policy" in page
    names = zipfile.ZipFile(dist / "engine.zip").namelist()
    assert "ui/browser/engine.py" in names and "reference_data/card_metadata.json" in names
    published = names + [p.name for p in dist.rglob("*")]
    assert not [n for n in published if n.endswith((".env", ".db", ".db-wal"))]


def test_page_uses_relative_links_so_it_works_in_a_subfolder():
    page = (ROOT / "ui" / "static" / "index.html").read_text(encoding="utf-8")
    assert 'href="/' not in page and 'src="/' not in page


def test_site_asks_no_other_server_for_anything(tmp_path):
    dist = load_builder().build(tmp_path / "dist", with_runtime=False)
    loads = re.compile(r"""(?:src|href)=["']https?:|url\(["']?https?:|(?:import|fetch|Worker)\(["'`]https?:|@import""")
    for path in [*dist.rglob("*.js"), *dist.rglob("*.css"), dist / "index.html"]:
        found = [line for line in path.read_text(encoding="utf-8").splitlines() if loads.search(line) and "<a href" not in line]
        assert not found, f"{path.name}: {found[:1]}"


def test_service_worker_lists_every_file_and_changes_with_them(tmp_path):
    build = load_builder()
    dist = build.build(tmp_path / "dist", with_runtime=False)
    first = (dist / "sw.js").read_text(encoding="utf-8")
    listed = json.loads(re.search(r"const FILES = (\[.*?\]);", first)[1])
    assert {"./", "index.html", "engine.zip", "js/main.js", "fonts/icons.woff2", "manifest.webmanifest"} <= set(listed)
    assert all((dist / name).exists() for name in listed) and "__" not in re.sub(r'"[^"]*"', "", first)
    (dist / "js" / "main.js").write_text("changed", encoding="utf-8")
    build.write_service_worker(dist)
    assert re.search("VERSION = '(.*)'", first)[1] != re.search("VERSION = '(.*)'", (dist / "sw.js").read_text(encoding="utf-8"))[1]
    icons = json.loads((dist / "manifest.webmanifest").read_text(encoding="utf-8"))["icons"]
    assert all((dist / icon["src"]).exists() for icon in icons)


def test_every_icon_in_use_is_in_the_font():
    static = ROOT / "ui" / "static"
    listed = set((static / "fonts" / "icons.txt").read_text(encoding="utf-8").split())
    named = re.compile(r"""\bicon\('([a-z0-9_]+)'|\bicon: '([a-z0-9_]+)'|callout\('([a-z0-9_]+)'|class="icon">([a-z0-9_]+)<""")
    used = {name for path in [*static.rglob("*.js"), static / "index.html"] for groups in named.findall(path.read_text(encoding="utf-8")) for name in groups if name}
    assert len(used) > 60 and used <= listed, used - listed
