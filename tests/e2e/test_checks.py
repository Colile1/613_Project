# Journey 4 in a real browser: a shop owner checks a file, decides, tunes the limits and makes a report.

import re
from pathlib import Path

from playwright.sync_api import expect

from tests.e2e.steps import START_MS, open_page, shot, visit

CARD = "4111111111111111"
ROWS = [f"{i % 28 + 1:02d}/11/2026 09:{i % 60:02d};{CARD if i % 3 else '5500005555555559'};R 1 {200 + i},50;Till {i}" for i in range(40)]
BANK_FILE = "My Shop export\n\nDate;Card number;Amount;Description\n" + "\n".join(ROWS) + "\n30/11/2026 20:00;" + CARD + ";R 98 000,00;Generator\nnot a date;x;5;y\n"


# The number on one of the four totals at the top of a check.
def total(page, label):
    return page.locator(".stat", has_text=label).locator(".value")


def test_sample_is_reviewed_tuned_and_reported_without_a_network(browser, url):
    page = open_page(browser, url)
    visit(page, "checks")
    page.context.set_offline(True)
    page.get_by_role("button", name="Try a sample shop").click()
    expect(page.locator(".case")).to_have_count(8, timeout=60000)
    expect(page.locator(".case-detail h3")).to_be_visible()
    shot(page, "checks-review")
    for i in range(8):
        text = page.locator(".case-detail").inner_text()
        fraud = "4 999" in text or "5 minutes" in text or "seconds earlier" in text or "9 payments in 10" in text
        if i == 0:
            page.get_by_label("Note (optional)").fill("Customer did not know this payment")
        page.locator(".case-detail").get_by_role("button", name="Fraud" if fraud else "False alarm", exact=True).click()
        expect(total(page, "Alerts to review")).to_have_text(str(7 - i), timeout=20000)
        expect(page.locator(".case.on")).to_have_count(0 if i == 7 else 1)
    expect(total(page, "Confirmed fraud")).to_have_text("4")
    page.get_by_role("tab", name="Limits").click()
    expect(page.locator(".callout", has_text="Raise")).to_be_visible(timeout=20000)
    shot(page, "checks-limits")
    page.get_by_role("button", name="Use this limit").click()
    expect(total(page, "False alarms")).not_to_have_text("4", timeout=20000)
    expect(total(page, "Confirmed fraud")).to_have_text("4")
    expect(total(page, "Alerts to review")).to_have_text("0")
    with page.expect_download(timeout=30000) as download:
        page.get_by_role("button", name="Report").click()
    report = Path(download.value.path()).read_text(encoding="utf-8")
    assert "4 alerts confirmed as fraud" in report and "Customer did not know this payment" in report and "<script" not in report
    assert download.value.suggested_filename == "sample-corner-shop-november-2026-report.html"
    assert page.problems == []


def test_own_bank_file_is_read_masked_and_kept(browser, url):
    page = open_page(browser, url)
    visit(page, "checks")
    page.locator("#check-file").set_input_files({"name": "till export.csv", "mimeType": "text/csv", "buffer": BANK_FILE.encode("cp1252")})
    expect(page.get_by_label("Amount", exact=True)).to_have_value("2", timeout=30000)
    assert CARD not in page.locator("main").inner_text()
    shot(page, "checks-columns")
    page.get_by_role("button", name="Check these payments").click()
    expect(page.locator(".case")).to_have_count(1, timeout=30000)
    main = page.locator("main").inner_text()
    assert "ends 1111" in main and CARD not in main and "No readable date: 1 line left out (45)" in main
    page.locator(".case-detail").get_by_role("button", name="Fraud", exact=True).click()
    expect(total(page, "Confirmed fraud")).to_have_text("1", timeout=20000)
    with page.expect_download(timeout=30000) as download:
        page.get_by_role("button", name=re.compile("CSV")).click()
    assert "98000.0,Generator" in Path(download.value.path()).read_text(encoding="utf-8")
    page.wait_for_timeout(11000)     # the worker saves every 10 seconds
    page.reload()
    page.wait_for_selector(".page-head", timeout=START_MS)
    expect(total(page, "Confirmed fraud")).to_have_text("1", timeout=30000)
    page.get_by_role("link", name="All checks").click()
    page.get_by_role("button", name="Delete till export").click()
    page.get_by_role("button", name="Delete", exact=True).last.click()
    expect(page.get_by_text("Your checks")).to_have_count(0, timeout=20000)
    assert page.problems == []


def test_a_file_that_cannot_be_used_says_why(browser, url):
    page = open_page(browser, url)
    visit(page, "checks")
    page.locator("#check-file").set_input_files({"name": "book.xlsx", "mimeType": "application/zip", "buffer": b"PK\x03\x04rest"})
    expect(page.locator(".callout.err")).to_contain_text("choose Save As, pick CSV", timeout=30000)
    expect(page.get_by_text("Choose a file")).to_be_visible()


def test_review_fits_a_phone(browser, url):
    page = open_page(browser, url, width=390, height=844, has_touch=True)
    visit(page, "checks")
    page.get_by_role("button", name="Try a sample shop").click()
    expect(page.locator(".case")).to_have_count(8, timeout=60000)
    for tab in ("Review", "Limits"):
        page.get_by_role("tab", name=tab).click()
        page.wait_for_timeout(1500)
        shot(page, "phone-checks-" + tab.lower())
        assert page.evaluate("() => { const m = document.querySelector('main'); return m.scrollWidth - m.clientWidth; }") <= 1, tab
