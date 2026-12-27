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


@pytest.mark.parametrize('language', ['en', 'ru', 'uk'])
@pytest.mark.parametrize('device', ['deck', 'pc'])
def test_enlarged_demo_fits_viewport(demo_browser, language, device):
    context, address = demo_browser
    page = context.new_page()
    try:
        for width, height in [(1440, 900), (1280, 800), (390, 844)]:
            page.set_viewport_size({'width': width, 'height': height})
            page.goto(address + f'?lang={language}&game=2215430&device={device}')
            page.locator('#expand').click()
            for selector in ['#big', '#big .screen-wrap', '#bigClose', '.big-bar']:
                bounds = page.locator(selector).bounding_box()
                assert bounds is not None
                assert 0 <= bounds['y'] and bounds['y'] + bounds['height'] <= height, (device, language, width, selector, bounds)
                assert 0 <= bounds['x'] and bounds['x'] + bounds['width'] <= width, (device, language, width, selector, bounds)
            ratio = page.locator('#big .device').evaluate('n => n.clientWidth / n.clientHeight')
            assert abs(ratio - (854 / 534 if device == 'deck' else 16 / 9)) < 0.01
            page.locator('#bigClose').click()
    finally:
        page.close()


@pytest.mark.parametrize('game', ['2322010', '532210', '2215430'])
@pytest.mark.parametrize('device', ['deck', 'pc'])
def test_modal_traps_tab_and_returns_focus(demo_browser, game, device):
    context, address = demo_browser
    page = context.new_page()
    try:
        for width, height in [(1440, 900), (1280, 800), (390, 844), (800, 1280)]:
            page.set_viewport_size({'width': width, 'height': height})
            page.goto(address + f'?lang=en&game={game}&device={device}')
            page.locator('#expand').click()
            assert page.locator('#bigClose').evaluate('n => n === document.activeElement')
            # Include hidden and disabled controls: neither may become a wrap target.
            page.evaluate('''() => {
                const dialog = document.querySelector('#big');
                for (const attrs of [{hidden: ''}, {disabled: ''}, {style: 'visibility:hidden'}]) {
                    const button = document.createElement('button');
                    for (const [key, value] of Object.entries(attrs)) button.setAttribute(key, value);
                    button.dataset.tabTest = 'true';
                    dialog.prepend(button);
                }
            }''')
            controls = page.locator('#big').evaluate('''dialog => [...dialog.querySelectorAll(
                'button, a[href], input, select, textarea, [tabindex]')].filter(n =>
                n.tabIndex >= 0 && !n.matches(':disabled') && !n.closest('[inert]') &&
                n.getClientRects().length && getComputedStyle(n).visibility === 'visible')
                .map((n, index) => { n.dataset.tabOrder = String(index); return index; })''')
            assert controls
            # Full cycles in both directions catch BODY as an intermediate focus stop.
            for key in ('Tab', 'Shift+Tab'):
                for _ in range(len(controls) * 2 + 1):
                    page.keyboard.press(key)
                    assert page.locator('#big').evaluate('n => n.contains(document.activeElement)')
                    assert not page.evaluate('document.activeElement.hasAttribute("data-tab-test")')
            # Explicitly exercise first/last wrap, without relying on native dialog cycling.
            page.locator('#bigClose').focus()
            page.keyboard.press('Tab')
            assert page.evaluate('document.activeElement.dataset.tabOrder') == '0'
            page.keyboard.press('Shift+Tab')
            assert page.locator('#bigClose').evaluate('n => n === document.activeElement')
            page.keyboard.press('Escape')
            assert not page.locator('#big').evaluate('n => n.open')
            assert page.locator('#expand').evaluate('n => n === document.activeElement')
    finally:
        page.close()


@pytest.mark.parametrize('expanded', [False, True])
def test_counter_escape_dismisses_hover_before_dialog(demo_browser, expanded):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.goto(address + '?lang=en&game=2322010&device=deck')
        page.locator('#spoilerReveal').click()
        if expanded:
            page.locator('#expand').click()
            assert page.locator('#bigClose').evaluate('n => n === document.activeElement')
        counter = page.locator('#facts .gh-ic[role="button"]').first
        counter.hover()
        assert counter.locator('.counter-tip').is_visible()
        assert counter.get_attribute('aria-expanded') == 'true'
        # Hover disclosure must also consume Escape when a different control has focus.
        page.keyboard.press('Escape')
        assert counter.locator('.counter-tip').is_hidden()
        assert counter.get_attribute('aria-expanded') == 'false'
        assert page.locator('#big').evaluate('n => n.open') == expanded
        page.mouse.move(0, 0)
        counter.hover()
        counter.focus()
        page.evaluate("""() => {
            window.__escaped=0;
            window.__escapeFlags=[];
            document.addEventListener('keydown',e=>{
                if(e.key==='Escape')window.__escapeFlags.push({prevented:e.defaultPrevented,stopped:e.cancelBubble});
            },true);
            document.addEventListener('keydown',e=>{if(e.key==='Escape')window.__escaped++;});
        }""")
        page.keyboard.press('Escape')
        assert page.evaluate('__escaped') == 0, 'tooltip Escape must stop propagation'
        assert page.evaluate('__escapeFlags') == [{'prevented': True, 'stopped': True}]
        assert counter.get_attribute('aria-expanded') == 'false'
        assert counter.locator('.counter-tip').is_hidden(), 'hover must not override Escape dismissal'
        assert counter.evaluate("n => n.matches(':hover')")
        assert page.locator('#big').evaluate('n => n.open') == expanded
        # Explicit keyboard reopen while the pointer remains over the same counter.
        page.keyboard.press('Enter')
        assert counter.get_attribute('aria-expanded') == 'true'
        assert counter.locator('.counter-tip').is_visible()
        page.keyboard.press('Escape')
        # Leaving and re-entering restores hover disclosure, with matching ARIA state.
        page.mouse.move(0, 0)
        assert counter.get_attribute('aria-expanded') == 'false'
        counter.hover()
        assert counter.get_attribute('aria-expanded') == 'true'
        page.keyboard.press('Escape')
        page.keyboard.press('Escape')
        assert not page.locator('#big').evaluate('n => n.open')
        if expanded:
            assert page.locator('#expand').evaluate('n => n === document.activeElement')
    finally:
        page.close()


def test_same_game_level_and_language_changes_do_not_reload_video(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.emulate_media(reduced_motion='no-preference')
        page.goto(address + '?lang=en&game=2124490', wait_until='domcontentloaded')
        page.locator('#facts').wait_for()
        page.evaluate("""() => {
            window.__videoLoads = 0;
            const orig = HTMLMediaElement.prototype.load;
            HTMLMediaElement.prototype.load = function(...args) {
                window.__videoLoads++;
                return orig.apply(this, args);
            };
        }""")
        page.locator('[data-level="few"]').click()
        assert page.evaluate('window.__videoLoads') == 0
        page.locator('[data-lang="ru"]').click()
        assert page.evaluate('window.__videoLoads') == 0
        page.locator('#pause').click()
        assert page.evaluate('window.__videoLoads') >= 1
    finally:
        page.close()
