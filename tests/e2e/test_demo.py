# The user journeys on the built site, in a real browser (see docs/user-journeys.md).
# Run:  python -m playwright install chromium
#       python -m pytest tests/e2e
# DEMO_URL tests a deployed site instead; BROWSER_CHANNEL=chrome uses the installed Chrome;
# SHOTS=folder saves screenshots.

import re
from pathlib import Path

from playwright.sync_api import expect

from tests.e2e.steps import START_MS, open_page, shot, visit

PAGES = ["overview", "lab", "checks", "extract", "ingest", "transform", "transform/threshold", "warehouse", "warehouse/model", "query",
         "analytics/live", "analytics/fraud", "analytics/quality", "analytics/health", "analytics/card", "docs", "guide", "about"]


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
    assert page.locator("#rail a").count() == 12      # Azure and Tools are local only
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
