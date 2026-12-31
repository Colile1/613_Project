# The user journeys on the built site, in a real browser (see docs/user-journeys.md).
# Run:  python -m playwright install chromium
#       python -m pytest tests/e2e
# DEMO_URL tests a deployed site instead; BROWSER_CHANNEL=chrome uses the installed Chrome;
# SHOTS=folder saves screenshots.

import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PORT = 8690
PAGES = ["overview", "lab", "extract", "ingest", "transform", "transform/threshold", "warehouse", "warehouse/model", "query",
         "analytics/live", "analytics/fraud", "analytics/quality", "analytics/health", "analytics/card", "docs", "guide", "about"]
START_MS = 180000     # the first visit downloads about 6 MB


@pytest.fixture(scope="session")
def url():
    if os.environ.get("DEMO_URL"):
        yield os.environ["DEMO_URL"]
        return
    server = subprocess.Popen([sys.executable, "site/build.py", "--serve", "--port", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL)
    address = f"http://127.0.0.1:{PORT}/"
    for _ in range(60):
        try:
            urllib.request.urlopen(address, timeout=2)
            break
        except OSError:
            time.sleep(0.5)
    yield address
    server.terminate()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL"))
        yield b
        b.close()


# Each open tab holds a whole Python runtime, so tabs are closed as soon as their test ends.
@pytest.fixture(autouse=True)
def close_tabs(browser):
    yield
    for context in browser.contexts:
        context.close()


# A page that records everything that goes wrong on it.
def open_page(browser, url, width=1366, height=850, **options):
    context = browser.new_context(viewport={"width": width, "height": height}, **options)
    page = context.new_page()
    page.problems = []
    page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.goto(url, timeout=START_MS)
    page.wait_for_selector(".page-head", timeout=START_MS)
    return page


# Opens a page of the app and waits until that page, not the previous one, has rendered.
def visit(page, name):
    page.evaluate("name => { location.hash = '#/' + name; }", name)
    page.wait_for_function("name => { const m = document.querySelector('main'); return m.dataset.page === name && m.ariaBusy === 'false'; }", arg=name, timeout=60000)
    page.wait_for_timeout(500)      # charts draw on the next frame
    assert page.locator("main .page-head").is_visible(), name


def shot(page, name):
    if os.environ.get("SHOTS"):
        page.screenshot(path=str(Path(os.environ["SHOTS"]) / f"{name}.png"))


def run_attack(page, name):
    page.get_by_role("button", name=re.compile(name)).click()
    expect(page.locator(".rule")).to_have_count(3, timeout=40000)
    return page.locator(".callout").first.inner_text()


def test_visitor_tries_to_beat_the_rules_then_comes_back(browser, url):
    page = open_page(browser, url)
    assert "#/lab" in page.url
    assert "Caught at payment 6 of 10" in run_attack(page, "Test a stolen card")
    shot(page, "fraud-lab")
    events = page.locator("#sim-controls .chip").nth(1).inner_text()
    page.get_by_role("button", name=re.compile("Stay under the radar")).click()
    expect(page.locator(".callout").first).to_contain_text("Caught at payment 7 of 7", timeout=40000)
    page.get_by_label("Number of payments").fill("6")
    page.get_by_role("button", name="Send payments").click()
    expect(page.locator(".callout").first).to_contain_text("got past both velocity rules", timeout=40000)
    page.get_by_role("button", name="Play").click()
    expect(page.get_by_role("button", name="Pause")).to_be_visible(timeout=20000)
    page.get_by_role("button", name="Pause").click()
    page.wait_for_timeout(11000)     # the worker saves every 10 seconds
    page.reload()
    page.wait_for_selector(".page-head", timeout=START_MS)
    assert int(re.sub(r"\D", "", page.locator("#sim-controls .chip").nth(1).inner_text().split("events")[0])) \
        > int(re.sub(r"\D", "", events.split("events")[0]))
    assert page.problems == []


def test_every_page_opens_without_errors(browser, url):
    page = open_page(browser, url)
    for name in PAGES:
        visit(page, name)
        text = page.locator("main").inner_text()
        assert not re.search(r"\bundefined\b|\bNaN\b|\[object|works only in the downloaded app", text), f"{name}: {text[:300]}"
        shot(page, "page-" + name.replace("/", "-"))
        if name == "analytics/quality":
            assert "Slow card testing" in text and "none yet" not in text
    assert page.locator("#rail a").count() == 11      # Azure and Tools are local only
    assert page.problems == []


def test_visitor_queries_and_exports(browser, url):
    page = open_page(browser, url + "#/warehouse")
    with page.expect_download(timeout=30000) as download:
        page.get_by_role("button", name=re.compile(r"CSV \(all\)")).click()
    assert Path(download.value.path()).read_text(encoding="utf-8").startswith("id,card_id")
    assert page.problems == []


def test_phone_layout_has_no_sideways_scrolling(browser, url):
    page = open_page(browser, url, width=390, height=844, has_touch=True)
    page.add_style_tag(content="* { letter-spacing: .4px }")      # fonts are wider on some devices
    for name in PAGES:
        visit(page, name)
        shot(page, "phone-" + name.replace("/", "-"))
        extra = page.evaluate("() => { const m = document.querySelector('main'); return Math.max(m.scrollWidth - m.clientWidth, document.documentElement.scrollWidth - innerWidth); }")
        assert extra <= 1, f"{name} is {extra}px too wide"
