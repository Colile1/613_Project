# conftest.py : the site under test and one browser, shared by the journeys

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PORT = 8690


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
        b = getattr(p, os.environ.get("BROWSER", "chromium")).launch(channel=os.environ.get("BROWSER_CHANNEL"))
        yield b
        b.close()


# Each open tab holds a whole Python runtime, so tabs are closed as soon as their test ends.
@pytest.fixture(autouse=True)
def close_tabs(browser):
    yield
    for context in browser.contexts:
        context.close()
