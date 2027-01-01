# The site on its own: no other server is asked for anything, and after one visit it opens without a network.

import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

import pytest
from playwright.sync_api import expect

from tests.e2e.steps import BROKEN_ICONS, START_MS, open_page, visit
from ui.server.http_server import LocalServer


def test_site_opens_and_works_without_a_network_after_one_visit(browser, url):
    asked = set()
    page = open_page(browser, url)
    page.context.on("request", lambda r: asked.add(urlparse(r.url).netloc) if r.url.startswith("http") else None)
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
    page.reload()
    page.wait_for_selector(".page-head", timeout=START_MS)
    assert asked == {urlparse(url).netloc}
    page.context.set_offline(True)
    page.reload()
    page.wait_for_selector(".page-head", timeout=START_MS)
    visit(page, "checks")
    page.get_by_role("button", name="Try a sample shop").click()
    expect(page.locator(".case")).to_have_count(8, timeout=60000)
    assert page.evaluate("() => document.fonts.check('24px \"Material Symbols Rounded\"')") and page.evaluate(BROKEN_ICONS) == []
    assert page.problems == []


class NextVersion(BaseHTTPRequestHandler):
    """Passes the site through. Once `released` is set, sw.js names another version, as after a deployment."""
    site, released = "", False

    def do_GET(self):
        try:
            with urllib.request.urlopen(self.site + self.path.lstrip("/"), timeout=60) as answer:
                body, kind = answer.read(), answer.headers.get("Content-Type", "")
        except urllib.error.HTTPError as err:
            return self.send_error(err.code)
        if self.path.startswith("/sw.js") and NextVersion.released:
            body = body.replace(b"const VERSION = '", b"const VERSION = 'next-")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def changing_site(url):
    NextVersion.site, NextVersion.released = url, False
    server = LocalServer(("127.0.0.1", 0), NextVersion)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


def test_a_new_version_waits_until_the_visitor_agrees(browser, changing_site):
    page = open_page(browser, changing_site)
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
    page.wait_for_timeout(1000)
    expect(page.locator(".snackbar.update")).to_have_count(0)
    NextVersion.released = True
    page.reload()
    bar = page.locator(".snackbar.update")
    expect(bar).to_be_visible(timeout=60000)
    assert page.evaluate("() => caches.keys().then(k => k.length)") == 2
    bar.get_by_role("button", name="Reload").click()
    page.wait_for_function("() => caches.keys().then(k => k.length === 1 && k[0].startsWith('next-'))", timeout=30000)
    page.wait_for_selector(".page-head", timeout=START_MS)
