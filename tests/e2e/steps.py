# steps.py : what every journey does - open the site, go to a page, take a screenshot

import os
from pathlib import Path

START_MS = 180000     # the first visit downloads about 6 MB
PAGES = ["overview", "lab", "checks", "extract", "ingest", "transform", "transform/threshold", "warehouse", "warehouse/model", "query",
         "analytics/live", "analytics/fraud", "analytics/quality", "analytics/health", "analytics/card", "docs", "guide", "about"]
# An icon missing from the font shows as its name, which is wider than its box.
BROKEN_ICONS = "() => [...document.querySelectorAll('.icon')].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 2).map(e => e.textContent)"


# A page that records everything that goes wrong on it.
def open_page(browser, url, width=1366, height=850, **options):
    context = browser.new_context(viewport={"width": width, "height": height}, **options)
    page = context.new_page()
    page.problems = []
    page.on("console", lambda m: page.problems.append(f"{m.text} {m.location.get('url', '')}") if m.type == "error" else None)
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


# Switches the network off once the site's own copy is complete. Before that, the browser may still ask for the tab icon.
def go_offline(page):
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
    page.context.set_offline(True)


def shot(page, name):
    if os.environ.get("SHOTS"):
        page.screenshot(path=str(Path(os.environ["SHOTS"]) / f"{name}.png"))
