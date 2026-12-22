import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from shop_page import ShopPage

URL = os.getenv("SHOP_URL") or (Path(__file__).parents[1] / "app" / "index.html").as_uri()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"))
        yield b
        b.close()


@pytest.fixture
def context(browser):
    """Новий контекст на кожен тест: порожнє сховище, тести не впливають один на одного."""
    c = browser.new_context(viewport={"width": 1366, "height": 860})
    yield c
    c.close()


@pytest.fixture
def shop(context):
    return ShopPage(context.new_page(), URL).open()


@pytest.fixture
def phone_shop(browser):
    c = browser.new_context(viewport={"width": 375, "height": 760}, is_mobile=True, has_touch=True)
    yield ShopPage(c.new_page(), URL).open()
    c.close()
