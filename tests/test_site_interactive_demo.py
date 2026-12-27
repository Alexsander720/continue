"""Browser regressions for the public demo, using only the local preview."""
import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def demo_browser():
    pw = pytest.importorskip("playwright.sync_api")
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(ROOT / "site"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True)
        context = browser.new_context(reduced_motion="reduce", has_touch=True)
        context.route("https://**/*", lambda route: route.fulfill(status=200, body=""))
        yield context, f"http://127.0.0.1:{server.server_port}/"
        context.close()
        browser.close()
    server.shutdown()
    server.server_close()


def test_mobile_header_language_url_and_catalog(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({"width": 390, "height": 844})
    for language in ("en", "ru", "uk"):
        page.goto(address + "?lang=en&device=pc&game=1091500&view=stock&keep=yes#demo")
        page.locator(f'[data-lang="{language}"]').click()
        assert page.evaluate("document.title === STR[lang]['page.title']")
        page.reload()
        assert page.evaluate("document.documentElement.lang") == language
        assert page.evaluate("new URL(location.href).searchParams.get('keep')") == "yes"
        assert page.evaluate("location.hash") == "#demo"
        assert page.evaluate("new URL(location.href).searchParams.get('device')") == "pc"
        page.locator("#search").fill("1091500")
        page.locator("#catalog button").click()
        assert page.evaluate("!screen.classList.contains('stock') && document.querySelector('#playLabel').textContent === T('card.continue')")
        page.locator("#expand").click()
        page.evaluate("document.querySelector('#bigName').textContent = 'A very long game title for the mobile navigation header'")
        for button in page.locator(".big-bar button").all():
            box = button.bounding_box()
            assert 0 <= box["x"] and box["x"] + box["width"] <= 390, box
            button.focus()
            assert button.evaluate("node => document.activeElement === node")
        page.locator("#bigClose").click()
        assert page.locator("#expand").evaluate("node => document.activeElement === node")
    page.close()


def test_spoiler_consent_guards_deep_links_and_media(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    for game in ("2322010", "532210"):
        page.goto(address + f"?lang=en&game={game}")
        assert page.locator("#spoilerCover").is_visible()
        assert page.locator("#title").text_content() == ""
        assert page.locator("#detail").text_content() == ""
        assert page.locator("#facts").text_content() == ""
        assert page.locator("#switches").text_content() == ""
        assert page.evaluate("getComputedStyle(document.querySelector('#background')).backgroundImage") == "none"
        assert page.locator("#background video[src]").count() == 0
        assert page.locator("#logo[src], #rail[src]").count() == 0
        page.locator("#spoilerReveal").click()
        assert page.locator("#title").text_content()
        assert page.locator("#spoilerCover").is_hidden()
        assert page.locator("#spoilerHide").evaluate("node => document.activeElement === node")
        page.locator("#spoilerHide").click()
        assert page.locator("#title").text_content() == ""
        assert page.locator("#background video[src]").count() == 0
        assert page.locator("#spoilerReveal").evaluate("node => document.activeElement === node")
    page.close()


def test_counter_disclosure_and_gamepad_reconnect(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    page.goto(address + "?lang=en&game=2322010")
    page.locator("#spoilerReveal").click()
    counter = page.locator('.gh-ic[role="button"]').first
    assert counter.get_attribute("aria-label")
    assert counter.get_attribute("title") is None
    counter.focus()
    assert counter.get_attribute("aria-expanded") == "true"
    assert counter.locator(".counter-tip").is_visible()
    assert counter.locator(".counter-tip").get_attribute("aria-hidden") == "true"
    page.keyboard.press("Escape")
    assert counter.get_attribute("aria-expanded") == "false"
    counter.dispatch_event("click")
    assert counter.get_attribute("aria-expanded") == "true"
    counter.evaluate("node => node.blur()")
    counter.tap()
    assert counter.get_attribute("aria-expanded") == "true"
    page.evaluate("""() => {
        window.__pad = null;
        Object.defineProperty(navigator,'getGamepads',{value:()=>[window.__pad], configurable:true});
        seen = true;
        window.__press = () => { window.__pad = {buttons: Array.from({length:16},(_,i)=>({pressed:i===15}))}; };
    }""")
    for _ in range(2):
        before = page.locator("#gameName").text_content()
        page.evaluate("__press(); dispatchEvent(new Event('gamepadconnected')); dispatchEvent(new Event('gamepadconnected'))")
        page.wait_for_function("before => document.querySelector('#gameName').textContent !== before", arg=before)
        after = page.locator("#gameName").text_content()
        page.wait_for_timeout(100)
        assert page.locator("#gameName").text_content() == after, "one held direction must produce only one step"
        page.evaluate("__pad = null")
        page.wait_for_function("gamepadFrame === null")
    page.close()
