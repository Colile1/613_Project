# Every page is checked against WCAG 2.1 A and AA with axe-core, in light mode on a computer and dark mode on a phone.
# axe finds problems such as low contrast and missing labels. It cannot replace a person with a screen reader.

import importlib.util
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.e2e.steps import PAGES, open_page, visit

VERSION = "4.10.3"
ADDRESS = f"https://cdn.jsdelivr.net/npm/axe-core@{VERSION}/axe.min.js"
CHECKSUM = "880970c081707360e64f34cea25ff91892f5bc95675b0776925b9709dd8a68bb"
RUN = """() => axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'], resultTypes: ['violations'] })
  .then(r => r.violations.flatMap(v => v.nodes.map(n => `${v.id}: ${n.target.join(' ')} | ${(n.any[0] || n.all[0] || n.none[0])?.message}`)))"""


@pytest.fixture(scope="session")
def axe():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("site_runtime", root / "site" / "runtime.py")
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    target = runtime.CACHE.parent / f"axe-{VERSION}.min.js"
    return runtime.fetch(ADDRESS, target, CHECKSUM).read_text(encoding="utf-8")


@pytest.mark.parametrize("scheme, width", [("light", 1366), ("dark", 390)])
def test_no_page_has_a_known_accessibility_problem(browser, url, axe, scheme, width):
    page = open_page(browser, url, width=width, color_scheme=scheme, reduced_motion="reduce")
    page.evaluate(axe)
    problems = {}
    for name in PAGES:
        visit(page, name)
        problems[name] = page.evaluate(RUN)
    visit(page, "checks")
    page.get_by_role("button", name="Try a sample shop").click()
    expect(page.locator(".case")).to_have_count(8, timeout=60000)
    expect(page.locator(".case-detail h3")).to_be_visible()
    page.wait_for_timeout(500)      # as in visit(): sizes are measured on the next frame
    problems["an open check"] = page.evaluate(RUN)
    visit(page, "checks")
    page.get_by_role("button", name="Save my work").click()
    problems["the password dialog"] = page.evaluate(RUN)
    found = [f"{name} > {p}" for name, rows in problems.items() for p in rows]
    assert not found, f"{len(found)} problems\n" + "\n".join(found)


def test_rows_and_dialogs_work_with_the_keyboard(browser, url):
    page = open_page(browser, url + "#/warehouse")
    row = page.locator("tr.click").first
    row.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_focused()
    for _ in range(6):      # Tab must not reach the page behind the dialog
        page.keyboard.press("Tab")
        assert page.evaluate("() => document.activeElement === document.body || !!document.activeElement.closest('.dialog')")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(row).to_be_focused()
    page.locator("#rail a").first.click()
    expect(page.locator("main[data-page=overview]")).to_be_visible(timeout=30000)
    assert page.problems == []
