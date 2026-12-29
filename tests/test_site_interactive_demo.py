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


def test_mobile_menu_closes_when_tab_reaches_download(demo_browser):
    from playwright.sync_api import expect

    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({'width': 768, 'height': 900})
    try:
        page.goto(address + '?lang=en')
        toggle = page.locator('#navToggle')
        nav = page.locator('#nav')
        toggle.click()
        expect(toggle).to_have_attribute('aria-expanded', 'true')
        # The language buttons and toggle follow the links inside the header.
        for control in page.locator('#nav a, #top button').all():
            expect(control).to_be_focused()
            expect(nav).to_be_visible()
            page.keyboard.press('Tab')

        download = page.locator('.hero a[href="#install"]')
        expect(download).to_be_focused()
        expect(nav).to_be_hidden()
        expect(toggle).to_have_attribute('aria-expanded', 'false')
        assert download.evaluate("""link => {
            const {left, top, width, height} = link.getBoundingClientRect();
            return link.contains(document.elementFromPoint(left + width / 2, top + height / 2));
        }""")
    finally:
        page.close()


@pytest.mark.parametrize('width', [320, 768, 1440])
def test_install_links_and_expanded_sections_fit_in_every_language(demo_browser, width):
    from playwright.sync_api import expect

    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({'width': width, 'height': 900})
    try:
        page.goto(address)
        if width <= 768:
            page.locator('#navToggle').press('Enter')
            expect(page.locator('#nav a').first).to_be_focused()
            page.keyboard.press('Escape')
            expect(page.locator('#navToggle')).to_be_focused()
        for language in ('en', 'uk', 'ru'):
            page.locator(f'[data-lang="{language}"]').click()
            assert page.evaluate("""() => [...document.querySelectorAll('a[href^="#"]')]
                .every(link => document.getElementById(link.hash.slice(1)))""")
            for link in page.locator('a[href="#verifyDownload"]').all():
                link.press('Enter')
                expect(page.locator('#verifyDownload summary')).to_be_focused()
                expect(page.locator('#windowsChecksumCommand')).to_be_visible()
                page.keyboard.press('Space')
                expect(page.locator('#windowsChecksumCommand')).to_be_hidden()
            page.evaluate("document.querySelectorAll('details').forEach(node => node.open = true)")
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert page.evaluate("""() => [...document.querySelectorAll(
                '#install article, #install pre, #points, #questions, .fields-head'
            )].every(node => node.scrollWidth <= node.clientWidth + 1)""")
            deck, windows = page.locator('#install article').evaluate_all(
                'nodes => nodes.map(node => node.getBoundingClientRect().top)')
            assert (deck == windows) == (width >= 768)
    finally:
        page.close()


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
    from playwright.sync_api import expect

    context, address = demo_browser
    page = context.new_page()
    try:
        for width, height in [(1440, 900), (1280, 800), (390, 844), (800, 1280)]:
            page.set_viewport_size({'width': width, 'height': height})
            page.goto(address + f'?lang=en&game={game}&device={device}')
            page.locator('#expand').click()
            expect(page.locator('#big')).to_be_visible()
            expect(page.locator('#bigClose')).to_be_focused()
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
            expect(page.locator('#bigClose')).to_be_focused()
            page.keyboard.press('Escape')
            expect(page.locator('#big')).not_to_be_visible()
            # Native close dispatches the focus-restoring onclose handler as a task.
            expect(page.locator('#expand')).to_be_focused()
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
        page.locator('[data-device="pc"]').click()
        page.locator('[data-view="stock"]').click()
        page.evaluate("() => {Object.defineProperty(navigator,'clipboard',{value:{writeText:async () => {}},configurable:true});}")
        page.locator('#demoLink').click()
        assert page.evaluate('window.__videoLoads') == 0, 'URL and share controls must preserve the active video'
        page.locator('#pause').click()
        assert page.evaluate('window.__videoLoads') >= 1
    finally:
        page.close()


@pytest.mark.parametrize('language', ['en', 'uk', 'ru'])
def test_plain_text_copy_preserves_commands_and_denial_fallback(demo_browser, language):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.goto(address + f'?lang={language}#install')
        page.clock.install()
        page.evaluate("""() => {
          window.__copies = [];
          Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {
            writeText: async value => { window.__copies.push(value); }
          }});
          document.querySelectorAll('.install-method').forEach(node => node.open = true);
        }""")
        button = page.locator('[data-copy-text="deckCommand"]')
        original = button.text_content()
        width = button.bounding_box()['width']
        button.click()
        assert page.evaluate('__copies.at(-1) === document.querySelector("#deckCommand").textContent')
        assert page.evaluate('__copies.at(-1).endsWith("--version " + RELEASE.version)')
        assert page.locator('#copyStatus').text_content() == page.evaluate('T("copy.done")')
        assert abs(button.bounding_box()['width'] - width) < 1
        page.clock.fast_forward(1300)
        button.click()
        page.clock.fast_forward(1000)
        assert button.text_content() == page.evaluate('T("copy.done")')
        assert page.evaluate('copyTimer !== null')
        page.clock.fast_forward(1100)
        assert button.text_content() == original and page.evaluate('copyTimer === null')
        for target in ('linuxCommand', 'linuxDryCommand', 'checksumCommand', 'windowsChecksumCommand'):
            page.locator(f'[data-copy-text="{target}"]').click()
            assert page.evaluate('id => __copies.at(-1) === document.getElementById(id).textContent', target)
        assert '\n' in page.evaluate('__copies.at(-1)')
        page.evaluate("() => { navigator.clipboard.writeText = async () => {throw new Error('denied')}; }")
        button.click()
        assert page.locator('#copyStatus').text_content() == page.evaluate('T("copy.fallback")')
        assert page.evaluate('getSelection().toString() === document.querySelector("#deckCommand").textContent')
        assert page.locator('#deckCommand').evaluate('node => node === document.activeElement')
        page.locator('#demoLink').click()
        assert page.locator('#copyFallback').is_visible()
        assert page.locator('#copyFallback').input_value() == page.url.split('#')[0] + '#demo'
        assert page.locator('#copyFallback').evaluate('node => node.selectionEnd === node.value.length && node.selectionStart === 0')
    finally:
        page.close()


@pytest.mark.parametrize('failure', ['disabled', 'aborted'])
def test_first_render_survives_missing_javascript(demo_browser, failure):
    context, address = demo_browser
    fallback = context.browser.new_context(java_script_enabled=failure != 'disabled')
    fallback.route('https://**/*', lambda route: route.fulfill(status=200, body=''))
    page = fallback.new_page()
    try:
        if failure == 'aborted':
            page.route('**/app.js', lambda route: route.abort())
        page.goto(address)
        assert page.locator('h1').text_content().strip()
        assert 'save' in page.locator('.hero .lead').text_content()
        for key in ('deck_zip', 'pc_zip'):
            link = page.locator(f'[data-release="{key}"]')
            assert link.text_content().strip() and '/releases/download/v0.3.0/' in link.get_attribute('href')
        assert page.locator('[data-doc="install-deck"]').get_attribute('href').endswith('/install-deck.md')
        assert page.locator('footer').text_content().strip()
        if failure == 'disabled':
            assert page.locator('noscript a[href="#install"]').is_visible()
            assert page.locator('noscript a[href$="supported-games.md"]').is_visible()
    finally:
        fallback.close()


@pytest.mark.parametrize('width', [320, 390, 768])
def test_no_javascript_mobile_install_is_clickable(demo_browser, width):
    context, address = demo_browser
    fallback = context.browser.new_context(java_script_enabled=False, reduced_motion='reduce', viewport={'width': width, 'height': 844})
    fallback.route('https://**/*', lambda route: route.fulfill(status=200, body=''))
    page = fallback.new_page()
    try:
        page.goto(address)
        assert page.locator('#catalogMore').is_hidden()
        assert page.locator('#desktop img').get_attribute('alt').strip()
        assert page.locator('#clipsPause').is_hidden()
        page.locator('noscript a[href="#install"]').click(timeout=5000)
        page.wait_for_url('**/#install')
        heading = page.locator('#install h2')
        heading.scroll_into_view_if_needed()
        bounds = heading.bounding_box()
        assert 0 <= bounds['y'] < 844
        # The header/nav must scroll away instead of covering the anchor target.
        assert page.locator('header').bounding_box()['y'] < 0
        page.locator('#nav a[href="#install"]').click(timeout=5000)
        assert page.url.endswith('#install')
    finally:
        fallback.close()


def test_search_border_has_control_boundary_contrast(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.goto(address)
        colors = page.locator('#search').evaluate('''node => ({
            border: getComputedStyle(node).borderTopColor,
            fill: getComputedStyle(node).backgroundColor,
            page: getComputedStyle(document.body).backgroundColor
        })''')

        def luminance(color):
            channels = [float(value) / 255 for value in color.removeprefix('rgb(').removesuffix(')').split(',')]
            linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
            return sum(value * weight for value, weight in zip(linear, [0.2126, 0.7152, 0.0722]))

        border = luminance(colors['border'])
        for neighbor in ('fill', 'page'):
            other = luminance(colors[neighbor])
            assert (max(border, other) + 0.05) / (min(border, other) + 0.05) >= 3, colors
    finally:
        page.close()


@pytest.mark.parametrize('language', ['en', 'ru', 'uk'])
@pytest.mark.parametrize('motion', ['reduce', 'no-preference'])
def test_lower_clips_have_localized_pause_and_resume(demo_browser, language, motion):
    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({'width': 1280, 'height': 900})
    page.emulate_media(reduced_motion=motion)
    try:
        page.goto(address + f'?lang={language}&game=1091500')
        page.locator('#clipsPause').scroll_into_view_if_needed()
        button = page.locator('#clipsPause')
        if motion == 'reduce':
            assert button.get_attribute('aria-pressed') == 'true'
            assert page.locator('.clips video').evaluate_all('nodes => nodes.every(n => n.paused && n.currentTime === 0)')
            button.click()
        page.wait_for_function('[...document.querySelectorAll(".clips video")].every(n => !n.paused && n.currentTime > 0)')
        assert button.text_content() == page.evaluate('T("clips.pause")')
        button.click()
        assert button.get_attribute('aria-pressed') == 'true'
        assert button.text_content() == page.evaluate('T("clips.play")')
        page.wait_for_function('[...document.querySelectorAll(".clips video")].every(n => n.paused)')
        # An intersection change must preserve an explicit pause.
        page.locator('footer').scroll_into_view_if_needed()
        button.scroll_into_view_if_needed()
        assert page.locator('.clips video').evaluate_all('nodes => nodes.every(n => n.paused)')
        button.click()
        page.wait_for_function('[...document.querySelectorAll(".clips video")].every(n => !n.paused)')
        # Language changes keep the paused state and update the control text.
        button.click()
        page.locator('[data-lang="uk"]').click()
        assert button.get_attribute('aria-pressed') == 'true'
        assert button.text_content() == 'Відтворити записи гри'
    finally:
        page.close()


def assert_counter_geometry(page, game, expanded):
    # Allow ResizeObserver and the following layout frame to run before measuring.
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
    counters = page.locator('#facts .gh-ic[role="button"]').evaluate_all('''nodes => nodes.map(n => {
        const r = n.getBoundingClientRect();
        return {x:r.x, y:r.y, width:r.width, height:r.height};
    })''')
    assert counters
    # Inline screens can be swiped, but their own overflow:hidden still clips.
    bounds = [page.locator('#screen').bounding_box()]
    if expanded:
        bounds.append(page.locator('#screenWrap').bounding_box())
    for i, box in enumerate(counters):
        assert box['width'] >= 23.9 and box['height'] >= 23.9, (game, box)
        for bound in bounds:
            assert box['x'] >= bound['x'] - 0.1 and box['y'] >= bound['y'] - 0.1, (game, box, bound)
            assert box['x'] + box['width'] <= bound['x'] + bound['width'] + 0.1, (game, box, bound)
            assert box['y'] + box['height'] <= bound['y'] + bound['height'] + 0.1, (game, box, bound)
        for other in counters[i + 1:]:
            overlap_x = min(box['x'] + box['width'], other['x'] + other['width']) - max(box['x'], other['x'])
            overlap_y = min(box['y'] + box['height'], other['y'] + other['height']) - max(box['y'], other['y'])
            assert overlap_x < 0.1 or overlap_y < 0.1, (game, box, other)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')


@pytest.mark.parametrize('width', [320, 390, 768])
@pytest.mark.parametrize('device', ['deck', 'pc'])
@pytest.mark.parametrize('expanded', [False, True])
def test_mobile_counter_targets_survive_screen_scaling(demo_browser, width, device, expanded):
    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({'width': width, 'height': 900})
    try:
        for game in ('860510', '541570', '731490'):
            page.goto(address + f'?lang=en&game={game}&device={device}')
            page.locator('[data-level="all"]').click()
            if expanded:
                page.locator('#expand').click()
            page.wait_for_function('document.querySelector("#facts .gh-ic[role=button]") !== null')
            assert_counter_geometry(page, game, expanded)
            counter = page.locator('#facts .gh-ic[role="button"]').first
            counter.tap()
            assert counter.get_attribute('aria-expanded') == 'true'
            counter.tap()
            assert counter.get_attribute('aria-expanded') == 'false'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    finally:
        page.close()


@pytest.mark.parametrize('game', ['860510', '731490'])
def test_counter_geometry_survives_live_resize_and_device_switch(demo_browser, game):
    from playwright.sync_api import expect

    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({'width': 768, 'height': 900})
    try:
        page.goto(address + f'?lang=en&game={game}&device=pc')
        page.locator('[data-level="all"]').click()
        for device in ('deck', 'pc'):
            page.locator(f'[data-device="{device}"]').click()
            for expanded in (False, True):
                if expanded:
                    page.locator('#expand').click()
                # Resize existing counters; no showGame() or reload to mask stale fitting.
                for width in (390, 320, 768):
                    page.set_viewport_size({'width': width, 'height': 900})
                    assert_counter_geometry(page, game, expanded)
                if expanded:
                    page.locator('#bigClose').click()
                    expect(page.locator('#expand')).to_be_focused()
                    assert_counter_geometry(page, game, False)
    finally:
        page.close()


def test_demo_url_picker_reloads_and_never_shares_spoiler_consent(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.goto(address + '?lang=en&game=1091500&device=deck&keep=yes#demo')
        page.locator('#gamePicker').select_option('2124490')
        page.locator('[data-device="pc"]').click()
        page.locator('[data-view="stock"]').click()
        page.locator('[data-lang="uk"]').click()
        assert page.evaluate("Object.fromEntries(new URL(location.href).searchParams)") == {
            'lang': 'uk', 'game': '2124490', 'device': 'pc', 'keep': 'yes', 'view': 'stock'}
        assert page.evaluate('location.hash') == '#demo'
        page.reload()
        assert page.locator('#gamePicker').input_value() == '2124490'
        assert page.evaluate('big && screen.classList.contains("stock") && lang === "uk"')
        page.locator('#gamePicker').select_option('2322010')
        page.locator('[data-view="card"]').click()
        page.locator('#spoilerReveal').click()
        page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>{window.__link=value}},configurable:true})")
        page.locator('#demoLink').click()
        assert page.evaluate('__link === location.href')
        assert page.evaluate('[...new URL(__link).searchParams.keys()].sort()') == ['device', 'game', 'keep', 'lang']
        shared = page.evaluate('__link')
        page.goto('about:blank')
        page.goto(shared)
        assert page.locator('#spoilerCover').is_visible()
        assert page.locator('#facts').text_content() == ''
        page.goto(address + '?game=invalid&device=invalid&lang=invalid&view=invalid')
        assert page.evaluate('DEMO.includes(game) && LANGS.includes(lang) && !screen.classList.contains("stock")')
        assert page.evaluate('new URL(location.href).searchParams.get("device")') in ('deck', 'pc')
    finally:
        page.close()


def test_catalog_filters_counts_expand_and_focus_handoff(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.goto(address + '?lang=en&view=stock')
        for selected in ('all', 'demo', 'video'):
            page.locator(f'[data-filter="{selected}"]').click()
            count = page.evaluate('value => CATALOG.filter(g => value === "all" || (value === "demo" ? DEMO.includes(g.id) : g.id in VIDEO)).length', selected)
            shown = page.locator('#catalog > li').count()
            assert page.locator('#catalogStatus').text_content() == f'{count} matching / {shown} shown'
            if count > shown:
                assert page.locator('#catalogMore').text_content() == f'Show {count - shown} more'
                page.locator('#catalogMore').click()
            assert page.locator('#catalog > li').count() == count
            assert page.locator('#catalogMore').is_hidden()
        page.locator('#search').fill('no matching title here')
        assert page.locator('#catalogStatus').text_content() == '0 matching / 0 shown'
        assert page.locator('#catalogMore').is_hidden()
        page.locator('#catalogClear').click()
        assert page.locator('#search').input_value() == ''
        assert page.locator('[data-filter="all"]').get_attribute('aria-pressed') == 'true'
        page.locator('#search').fill('2215430')
        page.locator('#catalog button').click()
        assert page.locator('#demoHeading').evaluate('node => node === document.activeElement')
        assert page.evaluate('game === "2215430" && !screen.classList.contains("stock") && location.hash === "#demo"')
        assert page.evaluate('new URL(location.href).searchParams.has("view")') is False
    finally:
        page.close()


@pytest.mark.parametrize('width', [320, 390, 820, 1280])
@pytest.mark.parametrize('language', ['en', 'uk', 'ru'])
def test_picker_badge_swipe_and_touch_geometry(demo_browser, width, language):
    context, address = demo_browser
    page = context.new_page()
    page.set_viewport_size({'width': width, 'height': 900})
    try:
        page.goto(address + f'?lang={language}#demo')
        assert page.locator('#gamePicker option').count() == page.evaluate('DEMO.length')
        for device in ('deck', 'pc'):
            page.locator(f'[data-device="{device}"]').click()
            for selected, kind in [('1091500', 'art'), ('2124490', 'trailer'), ('2322010', 'recording')]:
                page.locator('#gamePicker').select_option(selected)
                assert page.locator(f'.cover[data-game="{selected}"]').get_attribute('aria-pressed') == 'true'
                assert page.evaluate('document.querySelector("#currentGame").textContent === nameOf(game)')
                assert page.locator('#mediaBadge').text_content() == page.evaluate('kind => T("demo." + kind)', kind)
            page.wait_for_function('document.querySelector("#swipeHint").hidden === !(innerWidth <= 820 && wrap.scrollWidth > wrap.clientWidth + 1)')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'chrome must not overflow the viewport'
        for selector in ('#gamePicker', '#expand', '[data-device="deck"]'):
            bounds = page.locator(selector).bounding_box()
            assert bounds['x'] >= 0 and bounds['x'] + bounds['width'] <= width + 1
            if width <= 820:
                assert bounds['height'] >= 44
        # The special card heading keeps its established wording in RU/UK.
        assert page.locator('#kicker').text_content() == page.evaluate('T("card.kicker")')
        ids = page.locator('[id]').evaluate_all('nodes => nodes.map(node => node.id)')
        assert len(ids) == len(set(ids))
    finally:
        page.close()


def test_scoped_arrows_hidden_gamepad_and_lazy_video(demo_browser):
    context, address = demo_browser
    page = context.new_page()
    try:
        page.emulate_media(reduced_motion='no-preference')
        page.set_viewport_size({'width': 390, 'height': 300})
        page.goto(address + '?lang=en&game=2124490', wait_until='domcontentloaded')
        assert page.locator('#background video[src]').count() == 0, 'offscreen demo must not attach video sources'
        page.locator('#demoHeading').scroll_into_view_if_needed()
        page.wait_for_function('document.querySelector("#background video[src]") !== null')
        assert page.locator('#background video').first.get_attribute('preload') == 'metadata'
        page.locator('#gamePicker').focus()
        original = page.evaluate('game')
        # Dispatch avoids the native select changing value; app must leave this key alone.
        page.locator('#gamePicker').dispatch_event('keydown', {'key': 'ArrowRight'})
        assert page.evaluate('game') == original
        page.locator('h1').evaluate("node => {node.tabIndex=0;node.focus()}")
        page.keyboard.press('ArrowRight')
        assert page.evaluate('game') == original
        page.locator('#demoHeading').focus()
        page.keyboard.press('Shift+ArrowRight')
        assert page.evaluate('game') == original
        page.keyboard.press('ArrowRight')
        assert page.evaluate('game') != original
        page.evaluate("""() => {
          Object.defineProperty(navigator,'getGamepads',{value:()=>[{buttons:[]}],configurable:true});
          Object.defineProperty(document,'hidden',{value:true,configurable:true});
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        assert page.evaluate('gamepadFrame === null')
        page.evaluate("Object.defineProperty(document,'hidden',{value:false,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
        assert page.evaluate('gamepadFrame !== null')
    finally:
        page.close()
