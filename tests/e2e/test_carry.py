# A shop owner saves the work on one device and opens it on another, with a password.

from pathlib import Path

from playwright.sync_api import expect

from tests.e2e.steps import open_page, shot, visit

PASSWORD = "plum tiger canoe seven"


def save(page, first, again):
    page.get_by_label("Password", exact=True).fill(first)
    page.get_by_label("The same password again").fill(again)
    page.get_by_role("button", name="Save the file").click()


def choose(page, name, content):
    page.locator("#work-file").set_input_files({"name": name, "mimeType": "application/octet-stream", "buffer": content})


def unlock(page, password):
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Open the file").click()


def test_work_moves_to_another_device_with_a_password(browser, url):
    page = open_page(browser, url)
    visit(page, "checks")
    expect(page.get_by_role("button", name="Save my work")).to_be_disabled()
    page.context.set_offline(True)      # nothing below needs a server
    page.get_by_role("button", name="Try a sample shop").click()
    page.get_by_label("Note (optional)").fill("Called the customer")
    page.locator(".case-detail").get_by_role("button", name="Fraud", exact=True).click()
    expect(page.locator(".stat", has_text="Confirmed fraud").locator(".value")).to_have_text("1", timeout=20000)
    page.get_by_role("link", name="All checks").click()
    page.get_by_role("button", name="Save my work").click()
    save(page, "short", "short")
    expect(page.get_by_role("alert")).to_contain_text("at least 10 characters")
    save(page, PASSWORD, PASSWORD + "x")
    expect(page.get_by_role("alert")).to_contain_text("not the same")
    shot(page, "carry-save")
    with page.expect_download(timeout=60000) as download:
        save(page, PASSWORD, PASSWORD)
    content = Path(download.value.path()).read_bytes()
    assert download.value.suggested_filename.endswith(".locked")
    assert content.startswith(b"FPWORK01") and b"corner shop" not in content and b"Called" not in content
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert page.problems == []
    page.context.close()

    other = open_page(browser, url, width=390, height=844, has_touch=True)      # a second device: nothing is stored there
    visit(other, "checks")
    other.context.set_offline(True)
    choose(other, "holiday.jpg", b"not saved work" * 10)
    expect(other.locator(".snackbar")).to_contain_text("not a file made with")
    choose(other, "changed.locked", content[:-1] + bytes([content[-1] ^ 1]))
    unlock(other, PASSWORD)
    expect(other.get_by_role("alert")).to_contain_text("wrong, or the file is damaged", timeout=30000)
    other.get_by_role("button", name="Close").click()
    choose(other, "work.locked", content)
    unlock(other, "not the password")
    expect(other.get_by_role("alert")).to_contain_text("The password is wrong", timeout=30000)
    shot(other, "carry-open-phone")
    unlock(other, PASSWORD)
    expect(other.locator(".snackbar")).to_contain_text("1 check added", timeout=60000)
    other.get_by_role("link", name="Sample: corner shop").click()
    expect(other.locator(".stat", has_text="Confirmed fraud").locator(".value")).to_have_text("1", timeout=30000)
    other.get_by_role("button", name="Fraud (1)").click()
    expect(other.get_by_label("Note (optional)")).to_have_value("Called the customer")
    assert other.problems == []
