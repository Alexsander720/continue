"""Offline desktop adapter contract; never connects to the host Steam/CDP port."""
from __future__ import annotations

import base64
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_pc_bundle_playwright_e2e import _load_gamehub, _mini_react_harness_js

ROOT = Path(__file__).resolve().parents[2]
CARD = {
    "appid": 2124490, "standalone": True, "progress_state": "ready",
    "block": {"title": "SOUTH VALE", "sub": "Wood Side Apartments"},
    "facts": [{"id": "health", "icon": "heart", "label": "Health", "value": "100%"},
              {"id": "items", "icon": "book", "label": "Items", "value": "3 / 10"}],
    "universal": {"achievements_total": 43, "achievements_unlocked": 1},
    "media": {"rec": "media/fixture.webm", "wall": "media/fixture.png",
              "video_windows": {"media/fixture.webm": {"start": 2, "seconds": 5}}},
    "bg_mode": "gameplay", "display": {},
}
SETTINGS = {"desktop_page": True, "desktop_video": True, "standalone": True,
            "preset": "balanced", "live_bg": "always"}
# What the player can turn on in "Banner settings" stays on the page hidden, so tests count only what is in sight.
SHOWN_FACTS = ".continue-desktop-fact:not([data-cb-hidden])"


def bundle():
    mod = _load_gamehub()
    cfg = SimpleNamespace(app=ROOT, plugin=ROOT / "plugin", media_url="http://127.0.0.1:18799/")
    source, version = mod.build_bundle(cfg)
    # Count actual adapter renders without adding a production debug API.
    source = source.replace('  function render() {', '  function render() { window.__desktopRenders=(window.__desktopRenders||0)+1;')
    instrumentation = """
window.__dt = {publish: publishPcSettings, text: t, i18n: I18N, call,
  listeners: () => [settingsListeners.size, languageListeners.size, sourceListeners.size],
  language(code) { LANGUAGE=code; languageListeners.forEach(f=>f(code)); },
  settings(desktop) { window.__PW_MOUNT__('bp', PcSettings, {initialSection:'backgrounds',desktop}); },
  curtainRefresh() { __stopLaunchCurtain.refresh(); },
  cardSettings() { window.__PW_MOUNT__('bp', PcSettings, {initialSection:'card',page:2124490}); },
  source() { sourceListeners.forEach(f=>f(2124490)); },
  bp() { window.__PW_MOUNT__('bp', PcPage, {appid:2124490}); },
  bpMenu() { DFL.ModalRoot = p => h('div', {id:'bpMenu'}, p.children);
    window.__PW_MOUNT__('bp', () => h(React.Fragment, null, h(PcPage, {appid:2124490}), h(BpFieldDialog, {appid:2124490}))); }};
"""
    return source.rsplit("})();", 1)[0] + instrumentation + "})();", version


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def shots(tmp_path):
    destination=Path(os.environ.get('CONTINUE_DESKTOP_SHOTS') or tmp_path / 'shots')
    destination.mkdir(parents=True,exist_ok=True)
    return destination


def mount(browser, card=None, settings=None, desktop=True, gamepad=False, power=None, real_media=None, route=None, picture=None,
          installed=True):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(2500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # No browser request can reach Steam, a live local service, or the internet.
    def respond(route):
        if real_media and route.request.url.endswith('.webm'):
            route.fulfill(status=200, content_type='video/webm', body=real_media,
                          headers={'Access-Control-Allow-Origin':'*'})
        elif '_save.' in route.request.url:
            route.fulfill(status=200 if picture else 404, content_type='image/jpeg', body=picture or b'',
                          headers={'Access-Control-Allow-Origin':'*'})
        else:
            route.fulfill(status=200, content_type="text/html", body="<html></html>")
    page.route("**/*", respond)
    page.goto("https://fixture.invalid/library/app/2124490")
    page.set_content((ROOT / "tests/pc/desktop_page_fixture.html").read_text(encoding="utf-8"))
    page.evaluate(_mini_react_harness_js())
    page.evaluate((ROOT / "tests/pc/desktop_page_fixture.cjs").read_text(encoding="utf-8"),
                  {"card": CARD if card is None else card, "settings": settings or SETTINGS,
                   "desktop": desktop, "gamepad": gamepad, "power": power or {"ac": True}, "realMedia": bool(real_media), "route": route,
                   "installed": installed})
    page.locator('body').wait_for()  # Install Playwright's own global listeners before resource-counting probes.
    source, _ = bundle()
    page.add_script_tag(content=source)
    page.wait_for_function("window.__dt && window.__ghPC")
    page.evaluate("() => window.__dt.language('en')")
    page._desktop_errors = errors
    return page


def hero(page):
    page.wait_for_selector(".continue-desktop-overlay")
    return page.locator(".continue-desktop-overlay")


def test_desktop_page_hero_facts_and_playbar(browser, shots):
    page = mount(browser)
    assert "SOUTH VALE" in hero(page).inner_text()
    assert "WHERE YOU LEFT OFF" in hero(page).inner_text().upper()
    assert page.locator(SHOWN_FACTS).count() == 2  # Steam's own count stays in its play bar
    assert page.locator("#play-label").inner_text() == "Continue"
    stat = lambda key: page.locator(f"#stats [data-desktop-stat='{key}']")
    assert stat("story").locator(".continue-desktop-stat-lbl").text_content() == "Story"
    assert stat("story").locator(".continue-desktop-stat-val").text_content() == "~16 h"
    assert stat("complete").locator(".continue-desktop-stat-lbl").text_content() == "Completionist"
    assert stat("complete").locator(".continue-desktop-stat-val").text_content() == "~32 h"
    assert stat("disk").locator(".continue-desktop-stat-val").text_content() == "E: · 31.7 GB"
    assert "Story + extras" in stat("story").get_attribute("title")
    # owner-prototype stack: logo -> where you left off -> facts, native logo hidden, accent from palette
    assert hero(page).evaluate("n => [...n.children].map(c => c.className)") == [
        "continue-desktop-logo-text", "continue-desktop-where", "continue-desktop-rail"]
    assert page.locator(".continue-desktop-rail > .continue-desktop-facts").count() == 1
    assert page.locator("#hero").evaluate("n => n.classList.contains('continue-desktop-own-logo')")
    assert page.locator(".continue-desktop-palette").text_content().startswith(".continue-desktop-hero")
    page.locator("#play").click()
    assert page.evaluate("window.__played") == 1
    page.screenshot(path=str(shots / "desktop_sh2_like.png"))
    assert page._desktop_errors == []
    page.close()


@pytest.mark.parametrize('supported', [True, False], ids=['resume', 'universal'])
def test_desktop_page_latest_achievement_left_to_steam(browser, supported, shots):
    """BP shows achievements on the card, after what the save says. On the desktop page Steam's play bar and achievements
    block already show both, so the card keeps the count only when it has nothing of its own (owner prototype);
    beside a reader's facts the player can switch it on."""
    achievement = 'Fixture latest milestone'
    card = {**CARD, 'universal': {**CARD['universal'], 'last_achievement_name': achievement}, 'media': {}}
    if not supported:
        card = {**card, 'block': None, 'facts': []}
    bp = mount(browser, card, {**SETTINGS, 'live_bg': 'off'}, desktop=False, gamepad=True)
    try:
        label = bp.evaluate("window.__dt.text('last_achievement')")
        bp.evaluate('window.__dt.bp()')
        bp.wait_for_selector('.gh-root[data-progress-state="ready"]', state='attached')
        assert bp.locator('.gh-factbar .gh-fact').evaluate_all("""(nodes, label) =>
            nodes.filter(n=>n.querySelector('.gh-fl')?.textContent===label).map(n=>n.querySelector('.gh-fv')?.textContent)""", label) == [achievement]
        labels = bp.locator('.gh-factbar .gh-fl').all_text_contents()
        own = [f['label'] for f in card['facts']]
        assert labels[:len(own)] == own and 'Achievements' in labels[len(own):]
    finally:
        bp.close()
    page = mount(browser, card, {**SETTINGS, 'live_bg': 'off'})
    try:
        page.wait_for_function('window.__cardReplies > 0')
        hero(page)
        assert achievement not in hero(page).inner_text()
        shown = page.locator(SHOWN_FACTS)
        assert any('Achievements' in text for text in shown.all_text_contents()) is not supported
        if supported:
            page.locator('.continue-banner-tools>button').click()
            page.locator('input[data-field="show.achievements"]').check()
            assert 'Achievements' in shown.last.text_content()
            page.locator('.continue-banner-foot>button').first.click()   # Reset puts the default back
            assert not any('Achievements' in text for text in shown.all_text_contents())
            page.keyboard.press('Escape')
        assert page.locator('#play-label').text_content() == ('Continue' if supported else 'Play')
        if supported:
            assert page.locator('.continue-desktop-title').text_content() == card['block']['title']
            page.screenshot(path=str(shots/'desktop_latest_supported.png'))
        assert page._desktop_errors == []
    finally:
        page.close()


@pytest.mark.parametrize("state", ["no_save", "save_not_found"])
def test_desktop_page_empty_state_no_resume(browser, state, shots):
    page = mount(browser, {"progress_state": state, "facts": [], "media": {}, "block": None})
    assert "save" in hero(page).inner_text().lower()
    assert page.locator("#play-label").inner_text() == "Play"
    assert page.locator(".continue-desktop-title").count() == 0
    page.screenshot(path=str(shots / ("desktop_" + state + ".png")))
    page.close()


@pytest.mark.parametrize("state", ["no_save", "save_not_found", "reader_error"])
def test_desktop_page_asks_for_a_save_only_when_the_game_is_installed(browser, state):
    """"Open the game and save once" is no help for a game that is not on this PC: Steam's own page stays."""
    card = {"progress_state": state, "facts": [], "media": {}, "block": None}
    page = mount(browser, card, installed=False)
    try:
        page.wait_for_function("window.__cardReplies > 0")
        page.wait_for_timeout(150)
        # Only the background video may still be added; Steam's logo, sizes and texts are left alone.
        assert page.locator(".continue-desktop-empty,.continue-desktop-logo,.continue-desktop-hero").count() == 0
        assert not page.locator(".continue-desktop-overlay").is_visible()
        assert page.locator("#play-label").inner_text() == "Play"
        page.evaluate("""() => {
            window.__fixture.installed = true;   // the download has finished
            document.querySelector('#hero').append(document.createElement('i'));
        }""")
        page.wait_for_selector(".continue-desktop-empty")
        assert page._desktop_errors == []
    finally:
        page.close()


def test_desktop_page_keeps_the_save_of_a_removed_game(browser):
    page = mount(browser, installed=False)
    try:
        assert hero(page).locator(".continue-desktop-title").text_content() == CARD["block"]["title"]
    finally:
        page.close()


@pytest.mark.parametrize("card", [{"progress_state": "unsupported"}, {**CARD, "sfw_hidden": True},
                                    {**CARD, "adult_game": True}])
def test_desktop_page_native_for_unsupported_or_sfw(browser, card):
    page = mount(browser, card, {**SETTINGS, "sfw_mode": True})
    page.wait_for_timeout(150)
    assert page.locator(".continue-desktop-overlay").count() == 0
    assert page.locator("#play-label").inner_text() == "Play"
    page.close()


def test_desktop_page_display_settings_and_dispose(browser):
    page = mount(browser, {**CARD, "display": {"achievements": False, "description": False}})
    hero(page)
    assert page.locator(".continue-desktop-fact").count() == 2
    page.evaluate("() => window.__dt.publish({...window.__fixture.settings,desktop_page:false})")
    assert page.locator("[class*='continue-desktop']").count() == 0
    assert page.locator("#play-label").inner_text() == "Play"
    assert page.locator("#hero").get_attribute("style") is None
    page.evaluate("() => window.__dt.publish(window.__fixture.settings)")
    hero(page)
    source, _ = bundle()
    page.add_script_tag(content=source)
    hero(page)
    assert page.locator(".continue-desktop-overlay").count() == 1
    page.evaluate("window.__continueDesktopPage.dispose()")
    assert page.locator("[class*='continue-desktop']").count() == 0
    page.evaluate("document.body.append(document.createElement('p'))")
    page.wait_for_timeout(150)
    assert page.locator(".continue-desktop-overlay").count() == 0
    assert page._desktop_errors == []
    page.close()


@pytest.mark.parametrize("desktop,gamepad", [(False, True), (True, True), (False, False)])
def test_desktop_page_only_explicit_desktop(browser, desktop, gamepad):
    page = mount(browser, desktop=desktop, gamepad=gamepad)
    page.wait_for_timeout(150)
    assert page.locator(".continue-desktop-overlay").count() == 0
    page.close()


def test_big_picture_gets_nothing_of_the_ordinary_window(browser):
    page = mount(browser, desktop=False, gamepad=True)
    page.evaluate("window.__dt.bp()")
    page.wait_for_selector(".gh-title")
    page.wait_for_timeout(150)
    html = page.evaluate("""() => {
        const copy = document.documentElement.cloneNode(true);
        copy.querySelectorAll('script').forEach(node => node.remove());
        return copy.outerHTML;
    }""")
    assert "gh-factbar" in html
    assert re.findall(r"continue-(?:desktop|banner)[\w-]*|data-cb-[\w-]*|data-desktop-[\w-]*", html) == []
    assert page._desktop_errors == []
    page.close()


@pytest.mark.parametrize("setting", [{"live_bg": "off"}, {"preset": "light"}, {"desktop_video": False}])
def test_desktop_page_video_disabled_still(browser, setting):
    page = mount(browser, settings={**SETTINGS, **setting})
    hero(page)
    assert page.locator(".continue-desktop-video").count() == 0
    page.close()


def test_desktop_page_video_lifecycle_and_navigation(browser):
    page = mount(browser)
    hero(page)
    page.wait_for_selector(".continue-desktop-video", state="attached")
    assert page.locator("video").evaluate("v=>v.muted && v.loop && v.crossOrigin==='anonymous'")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    assert page.locator("video").evaluate("v=>v.paused")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_function("window.__plays > 0")
    page.evaluate("() => { window.__hidden=true; document.dispatchEvent(new Event('visibilitychange')); }")
    assert page.locator("video").evaluate("v=>v.paused")
    page.evaluate("() => { window.__hidden=false; document.dispatchEvent(new Event('visibilitychange')); window.__intersection(false); }")
    assert page.locator("video").evaluate("v=>v.paused")
    page.evaluate("window.__intersection(true)")
    page.wait_for_function("!document.querySelector('video').paused")
    assert page.locator("video").evaluate("v=>v.currentTime") == 2
    assert page.evaluate("() => { window.__oldVideo=document.querySelector('video'); window.__fixture.card.appid=999; window.__navigate('/library/app/999'); return !document.querySelector('.continue-desktop-overlay'); }")
    assert page.evaluate("window.__oldVideo.getAttribute('src')") is None
    page.wait_for_function("document.querySelector('.continue-desktop-title')?.textContent==='NEW GAME'")
    page.evaluate("window.__navigate('/library/home')")
    assert page.locator(".continue-desktop-overlay").count() == 0
    page.close()


def test_desktop_page_all_seven_languages(browser):
    page = mount(browser)
    hero(page)
    for language in ["en", "ru", "uk", "de", "es", "pt-br", "zh-cn"]:
        values = page.evaluate("code => {window.__dt.language(code); return window.__dt.i18n[code];}", language)
        for key in ["desktop_page", "desktop_page_desc", "desktop_video", "desktop_video_desc", "desktop_story", "desktop_extra", "desktop_complete", "desktop_disk", "desktop_hours",
                    "desktop_facts_previous", "desktop_facts_next"]:
            assert values.get(key), (language, key)
    page.close()


def test_desktop_page_bundle_hash_and_package(monkeypatch):
    source, version = bundle()
    assert "continue-desktop-overlay" in source
    assert '"desktop_page.js"' in (ROOT / 'tools/build_pc_zip.py').read_text(encoding='utf-8')
    original=Path.read_text
    def changed(path,*args,**kwargs):
        value=original(path,*args,**kwargs)
        return value+'\n// synthetic hash change\n' if path == ROOT/'pc/desktop_page.js' else value
    monkeypatch.setattr(Path,'read_text',changed)
    assert bundle()[1] != version


def test_desktop_page_persisted_boolean_settings(tmp_path, monkeypatch):
    mod = _load_gamehub()
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'RELEASE.json').write_text('{"channel":"public","version":"0.2.0"}', encoding='utf-8')
    cfg = mod.Config(app, root=tmp_path / "data", steam=tmp_path / "steam")
    cfg.plugin = ROOT / 'plugin'
    from ddsaves import _common
    monkeypatch.setattr(_common, 'steam_libraries', lambda: [])
    cfg.root.mkdir(parents=True)
    (cfg.root/'settings.json').write_text('{"trophy_toast_enabled":false,"trophy_sound_enabled":false}', encoding='utf-8', newline='\n')
    backend = mod.Backend(cfg)
    try:
        assert backend.plugin._trophy_watcher is None
        for key in ["desktop_page", "desktop_video"]:
            assert backend.call("get_settings", [])[key] is True
            assert backend.call("set_setting", [key, False])[key] is False
            assert backend.call("get_settings", [])[key] is False
            assert backend.call("set_setting", [key, "false"])[key] is False
    finally:
        backend.close()


def test_desktop_page_identical_poll_preserves_video(browser):
    page = mount(browser)
    hero(page)
    page.wait_for_selector('.continue-desktop-stats')
    page.evaluate("() => {window.__beforeVideo=document.querySelector('video'); const now=Date.now; Date.now=()=>now()+16000;}")
    page.wait_for_timeout(1000)
    assert page.evaluate("window.__beforeVideo===document.querySelector('video')")
    page.close()


def test_desktop_page_native_stats_rerender_preserves_video(browser):
    page = mount(browser)
    hero(page)
    page.wait_for_selector('.continue-desktop-stats')
    page.evaluate("() => {window.__beforeVideo=document.querySelector('video'); document.querySelector('#stats').replaceChildren(document.createTextNode('Native rerender'));}")
    page.wait_for_selector('.continue-desktop-stats')
    assert page.evaluate("window.__beforeVideo===document.querySelector('video')")
    page.close()


def test_desktop_page_structured_facts_trophies_condition(browser):
    structured = {**CARD, 'facts': [
        {'groups': [{'label':'Inventory', 'people':[{'name':'Key', 'value':'2', 'icon':'book'}]}]},
        {'label':'Survivors', 'value':'1 / 2', 'people':[{'name':'Alice','alive':True},{'name':'Bob','alive':False}]},
    ], 'trophies_summary': {'total':10,'unlocked':3}, 'sh2_dossier': {'health':75}}
    page = mount(browser, structured)
    text = hero(page).inner_text()
    for value in ['Inventory','Key','2','Alice','Bob','Trophies','3 / 10','75%']:
        assert value.lower() in text.lower()
    page.close()


def test_desktop_page_battery_uses_still_and_video_setting_live(browser):
    page = mount(browser, power={'ac':False})
    hero(page)
    assert page.locator('video').count() == 0
    page.close()
    page = mount(browser)
    hero(page)
    page.wait_for_selector('video')
    page.evaluate("window.__dt.publish({...window.__fixture.settings,desktop_video:false})")
    hero(page)
    assert page.locator('video').count() == 0
    assert 'SOUTH VALE' in hero(page).inner_text()
    page.close()


def test_desktop_page_restores_only_owned_state(browser):
    page = mount(browser)
    hero(page)
    page.evaluate("document.querySelector('#hero').style.backgroundColor='rgb(10, 20, 30)'")
    page.evaluate("window.__dt.publish({...window.__fixture.settings,desktop_page:false})")
    assert page.locator('#hero').evaluate("n=>n.style.backgroundColor") == 'rgb(10, 20, 30)'
    assert page.locator('#play-label').inner_text() == 'Play'
    page.close()


def test_desktop_page_pending_sfw_safe_metadata_recovers(browser):
    page = mount(browser, {**CARD,'sfw_hidden':True,'sfw_pending':True}, {**SETTINGS,'sfw_mode':True})
    page.wait_for_timeout(100)
    assert page.locator('.continue-desktop-overlay').count() == 0
    page.evaluate("card => {window.__fixture.resolvedCard=card;window.__fixture.about={is_adult:false};window.__dt.source();}", CARD)
    assert 'SOUTH VALE' in hero(page).inner_text()
    page.evaluate("window.__dt.publish({...window.__fixture.settings,sfw_hidden_appids:[2124490]})")
    assert page.locator('.continue-desktop-overlay').count() == 0
    page.close()


def synthetic_webm(browser):
    generator = browser.new_page()
    encoded = generator.evaluate("""async () => {
      const canvas=document.createElement('canvas');canvas.width=160;canvas.height=90;
      const ctx=canvas.getContext('2d'),stream=canvas.captureStream(15),parts=[];
      const recorder=new MediaRecorder(stream,{mimeType:'video/webm;codecs=vp8'});
      const done=new Promise(resolve=>recorder.onstop=resolve);
      recorder.ondataavailable=e=>parts.push(e.data);recorder.start();
      const timer=setInterval(()=>{
        ctx.fillStyle='#314b60';ctx.fillRect(0,0,160,90);
        ctx.fillStyle='#95cc88';ctx.fillRect(10,12,30,35);
      },40);
      await new Promise(resolve=>setTimeout(resolve,400));recorder.stop();await done;
      clearInterval(timer);stream.getTracks().forEach(track=>track.stop());
      return await new Promise(resolve=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.readAsDataURL(new Blob(parts,{type:'video/webm'}));});
    }""")
    generator.close()
    return base64.b64decode(encoded)


def test_desktop_page_real_video_decode_and_pause(browser):
    card = {**CARD, 'media': {'rec':'media/fixture.webm'}}
    page = mount(browser, card, real_media=synthetic_webm(browser))
    hero(page)
    page.wait_for_function("document.querySelector('video')?.readyState>=2 && !document.querySelector('video').paused")
    assert page.locator('video').evaluate("v=>v.videoWidth===160 && v.muted && v.volume===0 && v.classList.contains('is-playing')")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    assert page.locator('video').evaluate('v=>v.paused')
    page.evaluate("window.__navigate('/library/home')")
    assert page.locator('video').count() == 0
    assert page._desktop_errors == []
    page.close()


def test_desktop_page_missing_anchor_is_quiet_and_recovers(browser):
    page = mount(browser)
    hero(page)
    messages=[]
    page.on('console',lambda m: messages.append(m.text))
    page.evaluate("() => {window.__savedHero=document.querySelector('#hero');window.__savedHero.remove();}")
    page.wait_for_timeout(200)
    assert page.locator('.continue-desktop-overlay').count() == 0
    page.evaluate("document.querySelector('main').prepend(window.__savedHero)")
    hero(page)
    assert sum('anchors-unavailable' in message for message in messages) <= 1
    assert page._desktop_errors == []
    page.close()


def test_desktop_page_locale_and_native_button_state(browser):
    page = mount(browser)
    hero(page)
    page.wait_for_selector('.continue-desktop-stats')
    page.evaluate("() => {window.__fixture.hltb={main:16.5,complete:32.5};window.__dt.language('de');}")
    page.wait_for_function("document.querySelector('.continue-desktop-stats')?.textContent.includes('16,5')")
    page.evaluate("document.querySelector('#play-label').textContent='Stop'")
    page.wait_for_timeout(100)
    assert page.locator('#play-label').inner_text() == 'Stop'
    page.evaluate("window.__dt.publish({...window.__fixture.settings,desktop_page:false})")
    assert page.locator('#play-label').inner_text() == 'Stop'
    page.close()


def test_desktop_page_selection_fallback_and_native_achievements(browser):
    page = mount(browser, {**CARD, 'facts': []}, route='/library')
    hero(page)
    show = "got => {window.appDetailsStore.GetAchievements=()=>({nTotal:43,nAchieved:got});document.body.append(document.createElement('i'));}"
    page.evaluate(show, 5)
    page.wait_for_function("document.querySelector('.continue-desktop-facts')?.textContent.includes('5 / 43')")
    page.evaluate(show, 0)
    page.wait_for_function("!document.querySelector('.continue-desktop-facts')?.textContent.includes('43')")
    page.close()


def test_desktop_page_trims_transparent_logo_margins(browser):
    page = mount(browser)
    hero(page)
    page.evaluate("""() => {
      const canvas=document.createElement('canvas');canvas.width=400;canvas.height=200;
      const ctx=canvas.getContext('2d');ctx.fillStyle='#f0f0f0';ctx.fillRect(50,80,300,40);
      const image=new Image();image.src=canvas.toDataURL();image.id='native-logo';
      image.dataset.appid=__fixture.card.appid;
      document.querySelector('#logo').replaceChildren(image);
      window.__dt.settings();
    }""")
    page.wait_for_selector('.continue-desktop-logo[data-trimmed="1"]')
    box = page.locator('.continue-desktop-logo').bounding_box()
    assert 'inset(' in page.locator('.continue-desktop-logo').evaluate("n => n.style.objectViewBox")
    assert box['width'] / box['height'] > 5, box
    assert page._desktop_errors == []
    page.close()


def test_desktop_page_dark_native_logo_and_settings_ui(browser):
    page = mount(browser)
    hero(page)
    page.evaluate("""() => {
      const canvas=document.createElement('canvas');canvas.width=100;canvas.height=30;
      const ctx=canvas.getContext('2d');ctx.fillStyle='#111';ctx.fillRect(0,0,100,30);
      const image=new Image();image.src=canvas.toDataURL();image.id='native-logo';
      image.dataset.appid=__fixture.card.appid;
      document.querySelector('#logo').replaceChildren(image);
      window.__dt.settings();
    }""")
    page.wait_for_selector('.continue-desktop-logo.is-dark-invert')
    assert page.locator('#hero').evaluate("n => n.classList.contains('continue-desktop-own-logo')")
    page.wait_for_function("document.querySelector('#bp').textContent.includes('Desktop Steam game page')")
    assert 'Desktop banner video' in page.locator('#bp').inner_text()
    page.evaluate("window.__dt.publish({...window.__fixture.settings,desktop_page:false})")
    assert page.locator('#native-logo').get_attribute('class') in (None, '')
    assert page.locator('.continue-desktop-logo').count() == 0
    assert page.locator('#hero').get_attribute('class') == 'fixture_TopCapsule'
    assert page._desktop_errors == []
    page.close()


def hold_cards(page):
    page.evaluate("""() => {
      const bridge=window.__ghBridge, reply=window.__ghPC.reply.bind(window.__ghPC);
      window.__held=[];
      window.__ghBridge=raw=>{const rpc=JSON.parse(raw);
        if(rpc.method==='get_card') window.__held.push(rpc); else bridge(raw);};
      window.__answer=(index,title)=>{const rpc=window.__held[index];
        reply(rpc.id,true,{...window.__fixture.card,appid:rpc.args[0],block:{title},
          hltb:{main:rpc.args[0],complete:rpc.args[0]+1},
          media:{rec:`media/${title}.webm`}},rpc.generation);};
    }""")


@pytest.mark.parametrize('return_to_a', [False, True], ids=['late-A', 'ABA'])
def test_harden_navigation_out_of_order(browser, return_to_a):
    page = mount(browser)
    hero(page)
    hold_cards(page)
    page.evaluate("window.__navigate('/library/app/111')")
    page.wait_for_function('window.__held.length===1')
    page.evaluate("window.__navigate('/library/app/222')")
    page.wait_for_function('window.__held.length===2')
    assert page.locator('.continue-desktop-overlay, video, .continue-desktop-palette, .continue-desktop-stats').count() == 0
    if return_to_a:
        page.evaluate("window.__navigate('/library/app/111')")
        page.wait_for_function('window.__held.length===3')
        page.evaluate("window.__answer(2,'LATEST')")
    else:
        page.evaluate("window.__answer(1,'LATEST')")
    page.wait_for_function("document.querySelector('.continue-desktop-title')?.textContent==='LATEST'")
    page.wait_for_selector('video')
    snapshot = page.evaluate("""() => [document.querySelector('.continue-desktop-overlay').outerHTML,
      document.querySelector('video').src,document.querySelector('.continue-desktop-palette').textContent,
      document.querySelector('.continue-desktop-stats').textContent]""")
    page.evaluate("window.__answer(0,'STALE'); if(window.__held.length===3)window.__answer(1,'STALE-B')")
    page.wait_for_timeout(80)
    assert page.evaluate("""() => [document.querySelector('.continue-desktop-overlay').outerHTML,
      document.querySelector('video').src,document.querySelector('.continue-desktop-palette').textContent,
      document.querySelector('.continue-desktop-stats').textContent]""") == snapshot
    assert page._desktop_errors == []
    page.close()


def test_harden_reinject_playing_and_double_dispose(browser):
    page = mount(browser)
    page.wait_for_function("document.querySelector('video') && !document.querySelector('video').paused")
    listeners = page.evaluate('window.__dt.listeners()')
    observers = page.evaluate('[window.__activeMO.size,window.__activeIO.size,window.__routeListeners.size]')
    page.evaluate("window.__oldVideo=document.querySelector('video'); window.__oldDispose=window.__continueDesktopPage.dispose")
    source, _ = bundle()
    page.add_script_tag(content=source)
    hero(page)
    page.wait_for_selector('video')
    assert page.evaluate("window.__oldVideo.paused && !window.__oldVideo.hasAttribute('src') && !window.__oldVideo.isConnected")
    assert page.evaluate('window.__dt.listeners()') == listeners
    assert page.evaluate('[window.__activeMO.size,window.__activeIO.size,window.__routeListeners.size]') == observers
    for selector in ['.continue-desktop-overlay', '.continue-desktop-style', '.continue-desktop-palette', '.continue-desktop-shade', 'video']:
        assert page.locator(selector).count() == 1
    page.evaluate('window.__oldDispose(); window.__oldDispose(); window.__continueDesktopPage.dispose(); window.__continueDesktopPage.dispose()')
    count = page.evaluate('window.__desktopRenders')
    page.evaluate("document.body.classList.toggle('native'); window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(100)
    assert page.evaluate('window.__desktopRenders') == count
    assert page.locator("[class*='continue-desktop']").count() == 0
    assert page._desktop_errors == []
    page.close()


def test_harden_mutation_storm_bounded(browser):
    page = mount(browser)
    hero(page)
    result = page.evaluate("""async () => {
      const before=window.__desktopRenders, start=performance.now(); let mutations=0;
      const timer=setInterval(()=>{for(let i=0;i<20;i++){
        document.querySelector('article').classList.toggle('storm'); mutations++;}},4);
      await new Promise(resolve=>setTimeout(resolve,500)); clearInterval(timer);
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return {renders:window.__desktopRenders-before,mutations,ms:performance.now()-start};
    }""")
    print('mutation storm:', result)
    assert result['mutations'] >= 500
    assert result['renders'] <= 65  # one per display frame plus interval tick, not per mutation
    assert page.locator('.continue-desktop-overlay').count() == 1
    page.close()


@pytest.mark.parametrize('shape', ['no-cors', 'cors-dark', 'square', 'tall', 'broken', 'custom', 'huge'])
def test_harden_logo_inputs(browser, shape):
    page = mount(browser)
    hero(page)
    width, height = {'square':(100,100),'tall':(100,180),'huge':(8192,2048)}.get(shape,(300,80))
    encoded = page.evaluate("""([w,h]) => {const c=document.createElement('canvas');c.width=w;c.height=h;
      c.getContext('2d').fillRect(0,0,w,h); return c.toDataURL().split(',')[1];}""", [width,height])
    url = 'https://art.invalid/custom-logo.png'
    page.route(url, lambda route: route.fulfill(status=404 if shape=='broken' else 200,
        content_type='image/png', body=b'broken image' if shape=='broken' else base64.b64decode(encoded),
        headers={'Access-Control-Allow-Origin':'*' if shape=='cors-dark' else 'https://unrelated.invalid'}))
    page.evaluate("""url => {const img=new Image(); img.dataset.appid=__fixture.card.appid;
                  img.src=url; document.querySelector('#logo').replaceChildren(img);}""",
                  url if shape in ('no-cors','cors-dark','broken') else 'data:image/png;base64,'+encoded)
    if shape in ('square','tall','broken'):
        page.wait_for_selector('.continue-desktop-logo-text')
        page.wait_for_function("!document.querySelector('.continue-desktop-logo')")
    else:
        page.wait_for_function("document.querySelector('.continue-desktop-logo')?.naturalWidth>0")
        assert page.locator('.continue-desktop-logo').is_visible()
        box=page.locator('.continue-desktop-logo').bounding_box()
        assert box['width'] <= 441 and box['height'] <= 103
        if shape=='custom':
            assert page.locator('.continue-desktop-logo').get_attribute('src') == 'data:image/png;base64,'+encoded
        if shape=='cors-dark':
            page.wait_for_selector('.continue-desktop-logo.is-dark-invert')
        if shape=='no-cors':
            assert page.locator('.continue-desktop-logo').evaluate("""img => {
              const c=document.createElement('canvas');c.width=1;c.height=1;const ctx=c.getContext('2d');
              ctx.drawImage(img,0,0,1,1);try{ctx.getImageData(0,0,1,1);return false;}catch(e){return e.name==='SecurityError';}
            }""")
    assert page._desktop_errors == []
    page.close()


def test_harden_runtime_settings_resume_and_edge_cards(browser):
    page = mount(browser, {**CARD,'facts':[],'universal':{},'hltb':{}})
    hero(page)
    assert page.locator('#play-label').inner_text() == 'Continue'
    assert page.locator('.continue-desktop-fact').count() == 0
    assert page.locator('[data-desktop-stat="story"]').count() == 0
    for settings in [{'desktop_video':False}, {'live_bg':'off'}, {'preset':'light'}]:
        page.evaluate('s=>window.__dt.publish({...window.__fixture.settings,...s})', settings)
        hero(page)
        assert page.locator('video').count() == 0
    page.evaluate("window.__dt.language('de')")
    page.wait_for_function("document.querySelector('#play-label').textContent==='Fortsetzen'")
    page.evaluate("""() => {window.__fixture.card={...window.__fixture.card,block:null,facts:[{label:'Item',value:'1'}]};
      window.installFolderStore.AllInstallFolders=[];
      window.__fixture.card.appid=2147483649; window.__navigate('/library/app/2147483649');}""")
    hero(page)
    assert page.locator('.continue-desktop-overlay').get_attribute('data-appid') == '2147483649'
    assert page.locator('#play-label').inner_text() == 'Play'
    assert page.locator('[data-desktop-stat="disk"]').count() == 0
    page.evaluate("window.__dt.publish({...window.__fixture.settings,sfw_mode:true,sfw_hidden_appids:[2147483649]})")
    assert page.locator('.continue-desktop-overlay').count() == 0
    page.evaluate("window.__dt.publish({...window.__fixture.settings,desktop_page:false})")
    assert page.locator("[class*='continue-desktop']").count() == 0
    assert page._desktop_errors == []
    page.close()


def test_harden_palette_tracks_native_hero_replacement(browser):
    page=mount(browser)
    hero(page)
    page.wait_for_function("document.querySelector('video') && !document.querySelector('video').paused")
    page.evaluate("window.__paletteVideo=document.querySelector('video')")
    def set_art(color):
        page.evaluate("""async color => {const c=document.createElement('canvas');c.width=120;c.height=40;
          const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,120,40);
          const img=new Image();img.src=c.toDataURL();await img.decode();
          document.querySelector('.fixture_HeaderBackgroundImage').replaceChildren(img);}""", color)
    initial=page.locator('.continue-desktop-palette').text_content()
    set_art('#cc2222')
    page.wait_for_function('old=>document.querySelector(".continue-desktop-palette").textContent!==old', arg=initial)
    red=page.locator('.continue-desktop-palette').text_content()
    set_art('#22cc44')
    page.wait_for_function('old=>document.querySelector(".continue-desktop-palette").textContent!==old', arg=red)
    assert page.evaluate("window.__paletteVideo===document.querySelector('video') && !window.__paletteVideo.paused")
    assert page._desktop_errors==[]
    page.close()


def test_harden_runtime_video_reenable_and_same_route_resume(browser):
    page=mount(browser)
    hero(page)
    for setting in [{'desktop_video':False},{'live_bg':'off'},{'preset':'light'}]:
        page.evaluate('s=>window.__dt.publish({...window.__fixture.settings,...s})',setting)
        hero(page)
        assert page.locator('video').count()==0
        page.evaluate('window.__dt.publish(window.__fixture.settings)')
        page.wait_for_function("document.querySelector('video') && !document.querySelector('video').paused")
        assert page.locator(SHOWN_FACTS).count()==2
    page.evaluate("window.__fixture.card={...window.__fixture.card,block:null};window.__dt.source()")
    hero(page)
    assert page.locator('#play-label').inner_text()=='Play'
    page.evaluate("window.__fixture.card.block={title:'RESUME AGAIN'};window.__dt.source()")
    page.wait_for_function("document.querySelector('.continue-desktop-title')?.textContent==='RESUME AGAIN'")
    assert page.locator('#play-label').inner_text()=='Continue'
    page.evaluate('window.__dt.publish({...window.__fixture.settings,desktop_page:false})')
    assert page.locator("[class*='continue-desktop']").count()==0
    assert page.locator('#hero').get_attribute('class')=='fixture_TopCapsule'
    assert page.locator('#play-label').inner_text()=='Play'
    page.close()


def test_harden_window_closing_mutations_are_quiet(browser):
    # Switching to Big Picture closes the desktop window: its document still mutates while BrowserWindow is gone.
    page = mount(browser)
    hero(page)
    page.evaluate("""async () => {
      const win = window.SteamUIStore.WindowStore.SteamUIWindows[0];
      win.BrowserWindow = undefined;
      for (let i = 0; i < 5; i++) document.querySelector('article').classList.toggle('closing');
      await new Promise(resolve => setTimeout(resolve, 50));
      win.BrowserWindow = window;
      document.querySelector('article').classList.toggle('closing');
      await new Promise(resolve => setTimeout(resolve, 900));
    }""")
    assert page._desktop_errors == []
    assert page.locator('.continue-desktop-overlay').count() == 1
    page.close()


def test_reader_achievement_count_does_not_repeat_steam(browser):
    # Sally Face reports its own save-based achievement count: Steam's page has one already, a copy without Steam's has none.
    facts = [{'id': 'episode', 'icon': 'flag', 'label': 'Episode', 'value': '5'},
             {'id': 'achievements', 'icon': 'trophy', 'label': 'Achievements', 'value': '27 / 35'}]
    for universal, expected in ((CARD['universal'], 0), ({}, 1)):
        page = mount(browser, {**CARD, 'universal': universal, 'facts': facts})
        labels = hero(page).locator(SHOWN_FACTS).all_inner_texts()
        assert sum('achievements' in text.lower() for text in labels) == expected
        assert 'episode' in labels[0].lower()
        page.close()


def test_found_and_missing_things_need_no_numbers(browser):
    gems = [{"key": "gem_blue", "name": "Blue Gem", "value": "", "done": 1, "total": 1, "icon": "gem"},
            {"key": "gem_red", "name": "Red Gem", "value": "", "done": 0, "total": 1, "icon": "gem"}]
    counts = [{"key": "gems", "name": "Gems", "value": "42/42", "done": 42, "total": 42, "icon": "gem"},
              {"key": "relics", "name": "Relics", "value": "3/27", "done": 3, "total": 27, "icon": "gem"}]
    card = {**CARD, "media": {}, "facts": [{"id": "colored", "groups": [{"kind": "fav", "label": "Colored Gems", "people": gems}]},
                                           {"id": "collected", "groups": [{"kind": "fav", "label": "Found", "people": counts}]}]}
    page = mount(browser, card)
    page.wait_for_selector(".continue-desktop-ic")
    assert page.locator(".continue-desktop-ic").evaluate_all(
        "all => all.map(e => ['is-zero', 'is-full'].filter(c => e.classList.contains(c)).join())") == ["", "is-zero", "is-full", ""]
    page.close()
    bp = mount(browser, card, desktop=False, gamepad=True)
    bp.evaluate("window.__dt.bp()")
    bp.wait_for_selector(".gh-ic")
    assert bp.locator(".gh-ic").evaluate_all("all => all.map(e => [e.className, e.title])") == [
        ["gh-ic", "Blue Gem 1/1"], ["gh-ic gh-ic-zero", "Red Gem 0/1"], ["gh-ic gh-ic-full", "Gems 42/42"], ["gh-ic", "Relics 3/27"]]
    bp.close()


def test_achievements_of_the_chapter_are_pictures_of_steam(browser):
    """An unlocked one is bright, a locked one grey with a lock, and the name of a hidden locked one stays hidden."""
    people = [{"key": key, "ach_key": key, "name": "", "icon": None} for key in ("DONE", "OPEN", "SECRET", "GONE")]
    card = {**CARD, "media": {}, "facts": [{"id": "left", "groups": [{"kind": "ach", "label": "Left in the episode", "people": people}]}]}
    rows = [{"strID": key, "strName": name, "strImage": f"https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/2124490/{key}_save.png",
             "bAchieved": done, "bHidden": hidden} for key, name, done, hidden in
            (("DONE", "First steps", True, True), ("OPEN", "Collector", False, False), ("SECRET", "The end of the story", False, True))]
    answer = "rows => { window.SteamClient.Apps = {GetMyAchievementsForApp: async () => ({result: 1, data: {rgAchievements: rows}})}; }"

    page = mount(browser, card, picture=PICTURE)
    page.evaluate(answer, rows)
    page.wait_for_selector(".continue-desktop-ic.is-achievement img", timeout=9000)
    cells = page.locator(".continue-desktop-ic.is-achievement")
    assert cells.evaluate_all("all => all.map(e => [!!e.querySelector('img'), e.classList.contains('is-locked')])")[:3] == [
        [True, False], [True, True], [True, True]]
    said = cells.evaluate_all("all => all.map(e => (e.getAttribute('aria-label') || '') + (e.title || '') + e.textContent)")
    assert "First steps" in said[0] and "Collector" in said[1] and "story" not in "".join(said)
    page.close()

    bp = mount(browser, card, desktop=False, gamepad=True, picture=PICTURE)
    bp.evaluate(answer, rows)
    bp.evaluate("window.__dt.bp()")
    bp.wait_for_selector(".gh-ic img", timeout=9000)
    look = bp.locator(".gh-ic").evaluate_all("""all => all.map(e => [e.className, e.title, e.querySelector('img')?.className ?? null,
        getComputedStyle(e, '::after').content !== 'none'])""")
    assert look == [["gh-ic gh-ic-got", "First steps", "", False], ["gh-ic", "Collector", "gh-ic-steam-gray", True],
                    ["gh-ic", "", "gh-ic-steam-gray", True], ["gh-ic", "", None, True]]
    bp.close()


def test_a_finished_counter_stands_out_on_both_pages(browser):
    facts = [{'id': 'totems', 'icon': 'flag', 'label': 'Totems', 'value': '29 / 36'},
             {'id': 'butterflies', 'icon': 'leaf', 'label': 'Butterfly effects', 'value': '22 / 22', 'full': True}]
    card = {**CARD, 'facts': facts, 'media': {}}
    page = mount(browser, card)
    values = hero(page).locator('.continue-desktop-fact-value')
    colours = values.evaluate_all("nodes => nodes.slice(0,2).map(n => getComputedStyle(n).color)")
    assert colours[0] == 'rgb(255, 255, 255)' and colours[1] != colours[0]
    page.close()
    bp = mount(browser, card, desktop=False, gamepad=True)
    bp.evaluate('window.__dt.bp()')
    bp.wait_for_selector('.gh-factbar .gh-fv')
    assert bp.locator('.gh-factbar .gh-fv.gh-full').all_text_contents() == ['22 / 22']
    bp.close()


def test_desktop_page_idle_window_stops_card_polling(browser):
    page = mount(browser)
    hero(page)
    page.wait_for_function("window.__cardReplies >= 1")
    page.evaluate("() => { window.__shift=0; const now=Date.now.bind(Date); Date.now=()=>now()+window.__shift; }")
    # Minimized: 20 s of fixture time and several ticks, no card request and no render pass.
    page.evaluate("() => { window.__hidden=true; document.dispatchEvent(new Event('visibilitychange')); window.__shift+=20000; window.__before=[window.__cardReplies, window.__desktopRenders]; }")
    page.wait_for_timeout(1800)
    assert page.evaluate("[window.__cardReplies, window.__desktopRenders]") == page.evaluate("window.__before")
    # Back on screen: the stale card is fetched again.
    page.evaluate("() => { window.__hidden=false; document.dispatchEvent(new Event('visibilitychange')); }")
    page.wait_for_function("window.__cardReplies > window.__before[0]")
    # A game runs and Steam is in the background: same quiet behaviour; focus brings polling back.
    page.evaluate("() => { window.SteamUIStore.MainRunningApp={appid:1}; window.dispatchEvent(new Event('blur')); window.__shift+=20000; window.__before=[window.__cardReplies, window.__desktopRenders]; }")
    page.wait_for_timeout(1800)
    assert page.evaluate("[window.__cardReplies, window.__desktopRenders]") == page.evaluate("window.__before")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_function("window.__cardReplies > window.__before[0]")
    assert page._desktop_errors == []
    page.close()


def test_desktop_page_sh2_condition_follows_facts_toggle(browser):
    card = {**CARD, 'facts': [], 'sh2_dossier': {'health': 42}, 'display': {'facts': False}}
    page = mount(browser, card)
    text = hero(page).inner_text().lower()
    assert '42%' not in text
    page.close()


def test_desktop_facts_fit_narrow_hero_and_reset(browser):
    # A late logo load or an extra fact row used to push the logo over the top.
    card = {**CARD, "block": {"title": "Long district and location " * 4,
                              "sub": "Current mission " * 12, "detail": "Additional details " * 15},
            "facts": [{"icon": "book", "label": f"Collection {i}", "value": f"{i} / 12"}
                      for i in range(8)]}
    page = mount(browser, card)
    page.set_viewport_size({"width": 832, "height": 800})
    overlay = hero(page)
    assert overlay.bounding_box()["y"] >= page.locator("#hero").bounding_box()["y"]
    rail = page.locator(".continue-desktop-facts")
    assert rail.bounding_box()["height"] < 65
    next_btn = page.locator(".continue-desktop-next")
    prev_btn = page.locator(".continue-desktop-prev")
    next_btn.wait_for(state="visible")
    assert next_btn.get_attribute("aria-label")
    assert prev_btn.is_disabled()
    next_btn.click()
    page.wait_for_function("document.querySelector('.continue-desktop-facts').scrollLeft > 0")
    page.wait_for_timeout(450)  # let smooth scrolling settle before reversing direction
    prev_btn.click()
    page.wait_for_function("document.querySelector('.continue-desktop-prev').disabled")
    rail.focus()
    page.keyboard.press("End")
    page.wait_for_function("""() => {
      const next = document.querySelector('.continue-desktop-next');
      const s = document.querySelector('.continue-desktop-facts');
      const last = [...s.children].filter(n => !n.hasAttribute('data-cb-hidden')).at(-1)?.getBoundingClientRect();
      return Boolean(next?.disabled && last && last.width > 0 && last.right <= s.getBoundingClientRect().right + 1);
    }""")
    page.keyboard.press("Home")
    page.wait_for_function("document.querySelector('.continue-desktop-prev').disabled")
    assert page.evaluate("window.__played") == 0
    page.set_viewport_size({"width": 3000, "height": 1000})
    next_btn.wait_for(state="hidden")
    assert rail.evaluate("s => s.scrollLeft === 0 && s.scrollWidth <= s.clientWidth + 1")
    assert page.locator(SHOWN_FACTS).count() == 8
    page.evaluate("window.__continueDesktopPage.dispose()")
    assert page.locator(".continue-desktop-rail").count() == 0
    assert not page._desktop_errors
    page.close()


def test_desktop_facts_groups_and_long_values(browser):
    group = {"groups": [{"label": "Inventory", "people": [
        {"name": "Item " + str(i), "value": "10/15", "icon": "book"} for i in range(12)]}]}
    page = mount(browser, {**CARD, "facts": [group, {"label": "Objective", "value": "Quest" * 100}]})
    page.set_viewport_size({"width": 900, "height": 750})
    hero(page)
    rail = page.locator(".continue-desktop-facts")
    assert rail.bounding_box()["height"] < 65
    assert page.locator(".continue-desktop-ic").count() == 12
    assert page.locator(SHOWN_FACTS).last.get_attribute("title").endswith("Quest" * 100)
    rail.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_function("document.querySelector('.continue-desktop-facts').scrollLeft > 0")
    page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
    page.wait_for_function("document.querySelector('.continue-desktop-overlay')?.dataset.appid === '999'")
    assert rail.evaluate("s=>s.scrollLeft") == 0
    assert not page._desktop_errors
    page.close()


def test_desktop_no_manual_note_or_empty_overlay(browser):
    page = mount(browser, {**CARD, "note": "Old private note"})
    assert "Old private note" not in hero(page).inner_text()
    assert not page.locator(".continue-desktop-next").is_visible()
    page.close()
    page = mount(browser, {**CARD, "block": {}, "progress_state": "unsupported",
                           "universal": {}, "facts": [], "note": "Old private note"})
    page.wait_for_function("window.__cardReplies > 0")
    page.wait_for_timeout(100)
    assert page.locator(".continue-desktop-overlay").count() == 0
    assert page.locator("#play-label").inner_text() == "Play"
    page.close()


def test_desktop_group_icon_labels_on_focus_and_load_failure(browser):
    members = [{"name": "Odin's Ravens", "value": "35/48", "icon": "img:icons/raven.png"},
               {"name": "Hel Tears", "value": "4/6", "icon": "img:icons/missing.png"}]
    card = {**CARD, 'facts': [{'groups': [{'label': 'Favors', 'people': members}]},
                              {'label': 'Silver', 'value': '12', 'icon': 'img:icons/missing.png'}]}
    page = mount(browser, card)
    page.route("**/icons/raven.png", lambda r: r.fulfill(
        content_type="image/png", headers={"Access-Control-Allow-Origin": "*"},
        body=(ROOT / "plugin/assets/game_icons/2322010/odin-raven.png").read_bytes()))
    # Force a new view after the local fixture route is registered.
    page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
    page.wait_for_function("document.querySelector('.continue-desktop-overlay')?.dataset.appid === '999'")
    counters = page.locator(".continue-desktop-ic")
    page.wait_for_function("document.querySelector('.continue-desktop-ic img')?.naturalWidth > 0")
    assert counters.first.inner_text() == "35/48"
    assert counters.last.inner_text() == "Hel Tears 4/6"
    assert page.locator(".continue-desktop-fact-img").count() == 0
    assert page.locator(SHOWN_FACTS + " .continue-desktop-fact-label").last.text_content() == "Silver"
    tip = page.locator(".continue-desktop-hint")
    counters.first.hover()
    assert tip.inner_text() == "Odin's Ravens · 35/48"
    page.mouse.move(0, 0)
    assert not tip.is_visible()
    counters.first.focus()
    assert tip.is_visible()
    page.keyboard.press("Escape")
    assert not tip.is_visible()
    assert page.evaluate("window.__played") == 0
    assert not page._desktop_errors
    page.close()


# Two lines the card shows at once and two that a reader calls extra.
FIELDS = {**CARD, "facts": CARD["facts"] + [
    {"id": "night", "icon": "clock", "label": "Hours at the campfire", "value": "47 h", "extra": True},
    {"id": "favors", "groups": [{"label": "Favors", "people": [{"name": "Ravens", "value": "7"}]}], "extra": True}]}
MENU_ROWS = """() => [...document.querySelectorAll('.continue-banner-tools label')].map(n =>
    [n.firstChild.textContent, n.querySelector('input,select')]).map(([text, field]) => [text, field.type === 'checkbox' ? field.checked : field.value])"""


def test_desktop_banner_menu_switches_the_fields_of_the_save(browser):
    page = mount(browser, FIELDS)
    overlay, menu = hero(page), page.locator(".continue-banner-tools")
    page.wait_for_function("document.querySelector('video') && !document.querySelector('video').paused")
    page.evaluate("() => { window.__film = document.querySelector('video'); window.__where = document.querySelector('.continue-desktop-where'); }")
    field = lambda name: menu.locator(f'[data-field="{name}"]')
    shown = lambda *ids: page.wait_for_function("""ids => {
        const on = window.__layout, facts = [...document.querySelectorAll('.continue-desktop-fact:not([data-cb-hidden]) .continue-desktop-fact-label')];
        return JSON.stringify(facts.map(n => n.textContent)) === JSON.stringify(ids); }""", arg=list(ids))
    shown("Health", "Items")
    toggle = menu.locator(":scope > button")
    toggle.click()
    rows = page.evaluate(MENU_ROWS)
    assert rows[rows.index(["How much to show", "main"]):] == [["How much to show", "main"], ["Health: 100%", True], ["Items: 3 / 10", True],
                                                              ["Hours at the campfire: 47 h", False], ["Favors", False]]
    # What is off is one press away, and the menu stays where it was.
    field("fact.night").check()
    shown("Health", "Items", "Hours at the campfire")
    assert menu.locator(":scope > div").is_visible() and field("fact.night").evaluate("n => n === document.activeElement")
    field("fact.health").uncheck()
    shown("Items", "Hours at the campfire")
    assert page.evaluate("[__layout.hidden_facts, __layout.shown_facts]") == [["health"], ["night"]], "the settings show the same choice"
    field("details").select_option("all")
    shown("Health", "Items", "Hours at the campfire", "Favors")
    assert page.evaluate("document.querySelector('video') === __film && !__film.paused && document.querySelector('.continue-desktop-where') === __where"), \
        "the film and the text do not start again"
    # With everything off the banner keeps its menu, and quick presses do not lose each other.
    for name in ("fact.health", "fact.items", "fact.night", "fact.favors"):
        field(name).uncheck()
    shown()
    menu.locator('[data-field="reset-fields"]').click()
    shown("Health", "Items")
    page.evaluate("window.__failLayout = true")
    field("fact.items").click()
    menu.get_by_role("alert").wait_for()
    assert field("fact.items").is_checked() and page.locator(SHOWN_FACTS).count() == 2
    field("live").uncheck()
    assert not page.locator("video").count()
    page.keyboard.press("Escape")
    assert toggle.evaluate("e => document.activeElement === e")
    page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
    page.wait_for_selector('.continue-desktop-overlay[data-appid="999"]')
    assert not menu.locator(":scope > div").is_visible()
    assert not page._desktop_errors
    page.close()


def test_banner_menu_stays_when_a_save_has_no_place_and_every_field_is_off(browser):
    page = mount(browser, {**FIELDS, "block": None, "media": {}, "universal": {}}, {**SETTINGS, "live_bg": "off"})
    hero(page)
    page.locator(".continue-banner-tools > button").click()
    for name in ("health", "items"):
        page.locator(f'[data-field="fact.{name}"]').uncheck()
    page.wait_for_function("!document.querySelector('.continue-desktop-fact')")
    page.locator('[data-field="fact.items"]').check()
    page.wait_for_selector(".continue-desktop-fact")
    assert not page._desktop_errors
    page.close()


@pytest.mark.parametrize('language,names', [
    ('en', ['Where you left off', 'Chapter or quest', 'Objective']),
    ('ru', ['Где вы остановились', 'Глава или задание', 'Цель']),
])
def test_both_quick_menus_offer_the_same_lines(browser, language, names):
    """The second line is a chapter, a quest or a district, and only the third one is the objective."""
    card = {**FIELDS, 'media': {}, 'block': {'kicker': 'Where', 'title': 'Alfheim', 'sub': 'After Ragnarok', 'detail': 'Return to Sindri'}}
    facts = [['Health: 100%', True], ['Items: 3 / 10', True], ['Hours at the campfire: 47 h', False], ['Favors', False]]
    page = mount(browser, card)
    page.evaluate('code => window.__dt.language(code)', language)
    hero(page)
    page.locator('.continue-banner-tools>button').click()
    rows = page.evaluate(MENU_ROWS)
    start = rows.index([names[0], True])
    assert rows[start:start + 3] == [[name, True] for name in names] and rows[-5][1] == 'main' and rows[-4:] == facts
    assert not page._desktop_errors
    page.close()

    bp = mount(browser, card, {**SETTINGS, 'live_bg': 'off'}, desktop=False, gamepad=True)
    bp.evaluate('code => window.__dt.language(code)', language)
    bp.evaluate('window.__dt.bp()')
    values = bp.locator('.gh-factbar [data-fact] .gh-fv')
    values.nth(1).wait_for()
    assert values.all_text_contents() == ['100%', '3 / 10']
    bp.evaluate('window.__dt.bpMenu()')
    menu = bp.locator('#bpMenu')
    menu.locator('.cb-details [role=radio]').first.wait_for()
    listed = lambda: bp.evaluate("""() => [...document.querySelectorAll('#bpMenu .cb-list [role=checkbox]')].map(n =>
        [n.firstChild.textContent, n.getAttribute('aria-checked') === 'true'])""")
    chosen = lambda: menu.locator('.cb-details [aria-checked=true]').all_text_contents()
    assert listed()[:7] == facts + [[name, True] for name in names]
    assert menu.locator('.cb-details [role=radio]').evaluate_all("n => n.map(x => x.getAttribute('aria-checked') === 'true')") == [False, True, False]
    menu.get_by_text('Hours at the campfire: 47 h').click()
    bp.wait_for_function("document.querySelectorAll('.gh-factbar [data-fact]').length === 3")
    assert '47 h' in values.all_text_contents() and [facts[2][0], True] in listed()
    menu.locator('.cb-details [role=radio]').nth(2).click()
    bp.wait_for_function("document.querySelectorAll('.gh-factbar [data-fact]').length === 4")
    assert [on for _, on in listed()[:4]] == [True] * 4 and len(chosen()) == 1
    # View reset and saved-field reset affect separate preference layers.
    menu.locator('[data-field="part.1"]').click()
    bp.wait_for_function("!document.querySelector('.gh-title')")
    menu.locator('[data-field="reset-view"]').click()
    bp.wait_for_function("document.querySelector('.gh-title') && document.querySelectorAll('.gh-factbar [data-fact]').length === 4")
    menu.locator('[data-field="reset-fields"]').click()
    bp.wait_for_function("document.querySelectorAll('.gh-factbar [data-fact]').length === 2")
    assert bp.evaluate('window.__layout.details') is None and not bp._desktop_errors
    bp.close()


@pytest.mark.parametrize("other_bp", [False, True])
def test_banner_menu_opens_all_settings_in_the_ordinary_window(browser, other_bp):
    page = mount(browser)
    hero(page)
    if other_bp:
        page.evaluate("""() => {
            window.SteamUIStore.WindowStore.GamepadUIMainWindowInstance = {
                BrowserWindow: {document: {hidden: true}}, m_ModalManager: {id: 'other-bp'}, IsGamepadUIWindow: () => true
            };
            window.SteamUIStore.GetFocusedWindowInstance = () => window.SteamUIStore.WindowStore.SteamUIWindows[0];
        }""")
    page.evaluate("""() => {
        DFL.ModalRoot = p => SP_REACT.createElement('div', {className:'DialogContent'}, p.children);
        DFL.showModalRaw = (node, ...rest) => { window.__modal = {node, rest}; window.__PW_MOUNT__('bp', node.type, node.props); };
    }""")
    page.locator(".continue-banner-tools > button").click()
    page.get_by_text("All settings", exact=True).click()
    assert not page.locator(".continue-banner-tools > div").is_visible()
    # Inside the window it was opened from, for the game on screen: no Big Picture dialog manager involved.
    assert page.evaluate("() => [__modal.rest.length, __modal.rest[0] === window, __modal.node.props.page]") == [1, True, 2124490]
    nav, content = page.locator(".cps-nav .cps-btn"), page.locator(".cps-content")
    assert nav.all_inner_texts() == ["Start here", "Library", "Game card", "Backgrounds", "Connections"]
    assert page.evaluate('__modal.node.props.initialSection') == 'card'
    content.locator('[data-card-status]').wait_for()
    nav.filter(has_text="Backgrounds").focus()
    page.keyboard.press("Enter")   # the ordinary window has no gamepad navigation to press "OK" for the player
    content.get_by_text("Tidy game page").wait_for()
    shown = content.inner_text()
    assert "To bring it back, open Continue? in the main menu of Big Picture." in shown
    assert "Live background on Home" not in shown and "Smooth start of a game" in shown
    nav.filter(has_text="Library").click()
    content.get_by_text("No card or video in adult games").wait_for()
    assert "library tabs" not in content.inner_text() and "Treat this game as adult" in content.inner_text()
    assert not page._desktop_errors
    page.close()


@pytest.mark.parametrize('state,installed,expected', [
    ('ready', True, 'ready'), ('no_save', True, 'play'), ('no_save', False, 'no_save'),
    ('reader_error', True, 'reader_error'), ('unsupported', True, 'unsupported'),
    ('hidden', True, 'hidden'), ('sfw_hidden', True, 'sfw'), ('sfw_pending', True, 'sfw'),
    ('unavailable', True, 'unavailable'), ('settings_unavailable', True, 'unavailable'),
])
def test_per_game_settings_explains_card_without_sfw_leaks(browser, state, installed, expected):
    card = {**FIELDS, 'progress_state': 'ready' if state in ['hidden', 'sfw_hidden', 'sfw_pending'] else state}
    if state == 'hidden':
        card['display'] = {'story': False, 'facts': False}
    if state.startswith('sfw_'):
        card = {**card, state: True, 'block': {'title': 'PRIVATE PLACE', 'sub': 'PRIVATE QUEST'},
                'facts': [{'id': 'private', 'label': 'PRIVATE FACT', 'value': 'PRIVATE FILE'}],
                'media': {'wall': 'PRIVATE ART'}, 'note': 'PRIVATE NOTE'}
    page = mount(browser, card, installed=installed)
    if state == 'sfw_pending':
        page.evaluate("""() => {const old=window.__ghBridge;window.__ghBridge=raw=>{
          const r=JSON.parse(raw);if(r.method==='get_card_layout')window.__ghPC.reply(r.id,false,'layout offline',r.generation);else old(raw);
        };}""")
    if state in ['unavailable', 'settings_unavailable']:
        page.evaluate("""method => {
          const old=window.__ghBridge;window.__ghBridge=raw=>{
            const r=JSON.parse(raw);if(r.method===method)window.__ghPC.reply(r.id,false,'offline',r.generation);else old(raw);
          };window.__restoreBridge=()=>{window.__ghBridge=old;};
        }""", 'get_settings' if state == 'settings_unavailable' else 'get_card')
    page.evaluate('window.__dt.cardSettings()')
    status = page.locator(f'.cps-content [data-card-status="{expected}"]')
    status.wait_for()
    assert status.get_attribute('role') == 'status'
    if expected == 'sfw':
        assert 'PRIVATE' not in page.locator('.cps-content').inner_text()
        assert page.locator('.cps-content img,.cps-content video').count() == 0
        assert status.get_by_role('button').count() == 0
    if expected in ['no_save', 'unsupported']:
        assert 'Play and save once' not in status.inner_text()
    if expected == 'play':
        assert 'Play and save once' in status.inner_text()
    if expected in ['reader_error', 'unavailable']:
        if state in ['unavailable', 'settings_unavailable']:
            page.evaluate('window.__restoreBridge()')
        page.evaluate('window.__fixture.card.progress_state="ready"')
        status.get_by_text('Retry / Refresh', exact=True).click()
        page.locator('.cps-content [data-card-status="ready"]').wait_for()
    if expected == 'hidden':
        status.get_by_text('Show field controls', exact=True).click()
        assert page.evaluate('!!document.activeElement.closest("[data-card-fields]")')
    assert not page._desktop_errors
    page.close()


def test_banner_groups_focus_reset_scope_pending_and_outside_click(browser):
    media = {**FIELDS['media'], 'scene_packs': [{'name': 'Fixture scene', 'scenes': [
        {'name': 'Day', 'mode': 'scene:fixture:day', 'files': {'tv': 'fixture-scene.webm'}}]}]}
    page = mount(browser, {**FIELDS, 'media': media})
    menu = page.locator('.continue-banner-tools')
    page.wait_for_function('document.querySelector("video") && !document.querySelector("video").paused')
    page.evaluate('window.__film=document.querySelector("video")')
    opener = menu.locator(':scope > button')
    opener.click()
    assert menu.get_by_text('Appearance — this view', exact=True).is_visible()
    assert menu.get_by_text('Save fields — this game', exact=True).is_visible()
    assert page.evaluate('document.activeElement.dataset.field') == 'scene'
    assert menu.get_by_text('Changing this preset resets custom per-field toggles.', exact=True).is_visible()
    page.locator('[data-field="fact.health"]').uncheck()
    page.wait_for_function('__layout.hidden_facts.includes("health")')
    page.locator('[data-field="reset-view"]').click()
    assert page.evaluate('__layout.hidden_facts') == ['health'], 'view reset must preserve saved-field choices'
    # Hold a real bridge write and verify the inline feedback does not restart the video.
    page.evaluate("""() => {const old=window.__ghBridge;window.__ghBridge=raw=>{
      const r=JSON.parse(raw);if(r.method==='set_card_layout')window.__finishFields=()=>{window.__ghBridge=old;old(raw);};else old(raw);
    };}""")
    preset = menu.locator('[data-field="details"]')
    preset.focus()
    preset.select_option('all')
    menu.get_by_text('Saving…', exact=True).wait_for()
    page.evaluate('window.__finishFields()')
    page.wait_for_function('__layout.details==="all" && document.activeElement.dataset.field==="details"')
    assert page.evaluate('__layout.hidden_facts.length===0 && __layout.shown_facts.length===0')
    assert page.evaluate('document.querySelector("video")===__film && !__film.paused')
    # Scene choice gets its own stable ID and survives the source-triggered refresh.
    scene = menu.locator('[data-field="scene"]')
    scene.focus()
    page.evaluate('window.__oldScene=document.activeElement;window.__fixture.card.block.sub="New fixture chapter";window.__dt.source()')
    page.wait_for_function('document.activeElement.dataset.field==="scene" && document.activeElement!==window.__oldScene')
    page.keyboard.press('Escape')
    assert opener.evaluate('n=>n===document.activeElement')
    opener.click()
    page.locator('#play').click()
    assert page.evaluate('document.activeElement.id') == 'play', 'outside close must leave Steam focus alone'
    assert not menu.locator(':scope > div').is_visible()
    assert not page._desktop_errors
    page.close()


def test_big_picture_settings_keep_every_section(browser):
    page = mount(browser, desktop=False, gamepad=True)
    page.evaluate("window.__dt.settings()")
    assert page.locator(".cps-nav .cps-btn").all_inner_texts() == [
        "Start here", "Library", "Game card", "Backgrounds", "Music", "Appearance", "Connections"]
    shown = page.locator(".cps-content").inner_text()
    assert "Smooth start of a game" in shown and "To bring it back" not in shown
    page.close()


@pytest.mark.parametrize('language,toggle,test', [
    ('en', 'Smooth start of a game', 'Test transition'),
    ('ru', 'Плавный переход в игру', 'Проверить переход'),
    ('uk', 'Плавний перехід у гру', 'Перевірити перехід'),
    ('de', 'Sanfter Übergang ins Spiel', 'Übergang testen'),
    ('es', 'Paso suave al juego', 'Probar transición'),
    ('pt-br', 'Passagem suave para o jogo', 'Testar transição'),
    ('zh-cn', '平滑进入游戏', '测试过渡效果'),
])
def test_desktop_curtain_settings_seven_languages_fit(browser, language, toggle, test):
    page = mount(browser, settings={**SETTINGS, 'launch_curtain': True})
    page.evaluate('code=>window.__dt.language(code)', language)
    page.evaluate('window.__dt.settings(true)')
    content = page.locator('.cps-content')
    label = content.locator('.cps-label').filter(has_text=re.compile('^' + re.escape(toggle)))
    label.wait_for()
    assert label.evaluate('n=>n.firstChild.textContent') == toggle
    button = content.get_by_role('button', name=test, exact=True)
    assert button.count() == 1
    for width in [853, 1280, 1920]:
        page.set_viewport_size({'width':width, 'height':900})
        assert content.evaluate('n=>n.scrollWidth<=n.clientWidth')
        assert button.evaluate('n=>n.scrollWidth<=n.clientWidth')
    assert not page._desktop_errors
    page.close()


def test_desktop_curtain_native_input_lifetime_art_preview_sfw_and_unload(browser):
    import struct
    page = mount(browser, settings={**SETTINGS, 'launch_curtain': True})
    hero(page)
    page.evaluate("""() => {
      window.__curtainRequests=[];window.__dismissals=[];window.__curtainRPC=[];window.__unregistered=0;
      window.fetch=(url,args)=>{(url.endsWith('/dismiss')?__dismissals:__curtainRequests).push(JSON.parse(args.body));return Promise.resolve({ok:true,json:async()=>({ok:true})});};
      const bridge=window.__ghBridge;
      window.__ghBridge=raw=>{const r=JSON.parse(raw);if(r.method!=='test_launch_curtain')return bridge(raw);
        window.__curtainRPC.push(r.args);window.__ghPC.reply(r.id,true,{ok:true},r.generation);};
      window.SteamClient.GameSessions={RegisterForAppLifetimeNotifications:fn=>{
        window.__lifetime=fn;return {unregister:()=>window.__unregistered++};}};
      window.__dt.curtainRefresh();
      window.__now=10000;Date.now=()=>window.__now;
      Object.defineProperties(screen,{width:{value:1920},height:{value:1080}});
      Object.defineProperties(window,{screenX:{value:-1920},screenY:{value:0},outerWidth:{value:1920},outerHeight:{value:1080}});
      const image=(w,h,color)=>{const c=document.createElement('canvas');c.width=w;c.height=h;
        const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,w,h);
        const img=new Image();img.dataset.appid='2124490';img.src=c.toDataURL();return img;};
      document.querySelector('.fixture_HeaderBackgroundImage').append(image(1280,720,'#2666cc'));
      document.querySelector('#logo').replaceChildren(image(300,100,'#fff'));
    }""")
    page.wait_for_function("document.querySelector('.continue-desktop-logo')?.naturalWidth > 0")
    page.emulate_media(reduced_motion='reduce')
    page.locator('#play').click()
    assert page.evaluate('__curtainRequests.length') == 1
    first = page.evaluate('__curtainRequests[0]')
    assert first['appid'] == 2124490 and first['title'] == 'Fixture game'
    assert first['monitor_rect'] == {'x':-1920,'y':0,'w':1920,'h':1080}
    assert first['fade_s'] == .2
    bmp = base64.b64decode(first['bmp_b64'])
    assert bmp[:2] == b'BM' and struct.unpack_from('<ii',bmp,18) == (1280,720)
    assert len(bmp) == 54+1280*720*3
    pixel = 54+((719-450)*1280+640)*3  # centered above the save subtitle
    assert bmp[pixel:pixel+3] == b'\xff\xff\xff', 'the visible logo is composed over the hero'
    assert bmp[54:57] != b'\0\0\0', 'real background pixels, not a dark title frame'
    page.evaluate('__lifetime({bRunning:true,unAppID:2124490})')
    assert page.evaluate('__curtainRequests.length') == 1
    for key in ['Enter','Space']:
        page.evaluate('__now+=3500')
        page.locator('#play').focus()
        page.keyboard.press(key)
    assert page.evaluate('__curtainRequests.length') == 3
    page.evaluate('__now+=3500;__lifetime({bRunning:true,unAppID:2124490})')
    assert page.evaluate('__curtainRequests.length') == 4
    page.evaluate('window.__dt.settings(true)')
    page.get_by_role('button',name='Test transition',exact=True).click()
    page.wait_for_function('__curtainRequests.length===5')
    preview = page.evaluate('__curtainRequests[4]')
    assert page.evaluate('__curtainRequests[3].order < __dismissals[0].order && __dismissals[0].order < __curtainRequests[4].order')
    assert preview['title'] == 'Fixture game' and preview['bmp_b64'] == first['bmp_b64']
    assert preview['preview_only'] is True and preview['monitor_rect'] == first['monitor_rect']
    assert page.evaluate('__curtainRPC.length') == 0, 'large frames must bypass the 64 KB RPC bridge'
    page.evaluate("""async () => {
      await window.__dt.publish({...__fixture.settings,sfw_mode:true,sfw_hidden_appids:[2124490]});
      HTMLCanvasElement.prototype.getContext=()=>{throw Error('SFW capture attempted');};
      __now+=3500;document.querySelector('#play').click();__lifetime({bRunning:true,unAppID:2124490});
    }""")
    assert page.evaluate('__curtainRequests.length') == 5
    assert page.evaluate('__dismissals.length === 2 && __dismissals[1].order > __curtainRequests[4].order')
    page.get_by_role('button',name='Test transition',exact=True).click()
    page.wait_for_function('__curtainRPC.length===1')
    hidden = page.evaluate('__curtainRPC[0]')
    assert hidden[0] == 'Continue?' and hidden[1]['bmp_b64'] is None and hidden[1]['appid'] is None
    page.evaluate("window.__PW_UNMOUNT__();window.__ghPC.unload()")
    assert page.evaluate('__unregistered') == 1
    page.evaluate('__now+=3500;document.querySelector("#play").click();__lifetime({bRunning:true,unAppID:2124490})')
    assert page.evaluate('__curtainRequests.length') == 5
    assert not page._desktop_errors
    page.close()


def _curtain_capture_recorder(page):
    """Origin-clean synthetic Steam art; every URL stays inside the offline fixture."""
    png = page.evaluate("""() => {
      const cv=document.createElement('canvas');cv.width=1280;cv.height=720;
      const ctx=cv.getContext('2d');ctx.fillStyle='#2666cc';ctx.fillRect(0,0,1280,720);
      return cv.toDataURL().split(',')[1];
    }""")
    page.route('https://steamloopback.host/assets/**', lambda route: route.fulfill(
        status=200, content_type='image/png', body=base64.b64decode(png),
        headers={'Access-Control-Allow-Origin': '*'}))
    page.evaluate("""() => {
      window.__curtainRequests=[];window.__captureSources=[];window.__capturing=false;
      window.fetch=(url,args)=>{if(!url.endsWith('/dismiss'))window.__curtainRequests.push(JSON.parse(args.body));
        return Promise.resolve({ok:true,json:async()=>({ok:true})});};
      const draw=CanvasRenderingContext2D.prototype.drawImage;
      const read=CanvasRenderingContext2D.prototype.getImageData;
      const tainted=new WeakSet();
      CanvasRenderingContext2D.prototype.drawImage=function(src,...args) {
        if(window.__capturing && ['IMG','VIDEO'].includes(src.tagName))
          window.__captureSources.push({tag:src.tagName,id:src.id,url:src.currentSrc||src.src});
        if(src.tagName==='VIDEO') {
          // The fixture fakes media readiness. Draw known pixels while exercising
          // the production canvas/export path, including post-draw CORS failure.
          draw.call(this,document.querySelector('#capture-hero'),...args);
          if(window.__taintVideo)tainted.add(this.canvas);
          return;
        }
        return draw.call(this,src,...args);
      };
      CanvasRenderingContext2D.prototype.getImageData=function(...args) {
        if(tainted.has(this.canvas))throw new DOMException('Tainted video','SecurityError');
        return read.apply(this,args);
      };
    }""")


def _click_curtain_preview(page):
    page.get_by_role('button', name='Test transition', exact=True).evaluate("""button => {
      window.__captureSources=[];window.__capturing=true;
      try {button.click();} finally {window.__capturing=false;}
    }""")


def test_desktop_curtain_never_captures_stale_sfw_art_after_navigation(browser):
    page = mount(browser, card={**CARD, 'media': {}}, route='/library/app/999',
                 settings={**SETTINGS, 'launch_curtain': True, 'sfw_mode': True,
                           'sfw_hidden_appids': [999], 'live_bg': 'off'})
    try:
        _curtain_capture_recorder(page)
        page.evaluate("""() => {
          const hero=new Image();hero.id='capture-hero';hero.crossOrigin='anonymous';
          hero.src='https://steamloopback.host/assets/999/library_hero.jpg';
          document.querySelector('.fixture_HeaderBackgroundImage').append(hero);
          const logo=new Image();logo.src='https://steamloopback.host/assets/999/logo.png';
          document.querySelector('#logo').replaceChildren(logo);
        }""")
        page.wait_for_function("document.querySelector('#capture-hero').naturalWidth>0 && document.querySelector('#logo img').naturalWidth>0")
        assert page.locator('.continue-desktop-overlay, video.continue-desktop-video').count() == 0
        page.evaluate("window.__navigate('/library/app/2124490')")
        hero(page)
        assert page.locator('.continue-desktop-logo').count() == 0, 'stale hidden logo must not be cloned'
        page.evaluate('window.__dt.settings(true)')
        _click_curtain_preview(page)
        page.wait_for_function('__curtainRequests.length===1')
        assert page.evaluate('__curtainRequests[0].appid') == 2124490
        assert page.evaluate('__curtainRequests[0].bmp_b64') is None
        assert page.evaluate('__captureSources') == [], 'hidden 999 art must never be drawn under 2124490'
        # Once Steam supplies current hero art it is safe, but the old logo is still rejected.
        page.evaluate("document.querySelector('#capture-hero').src='https://steamloopback.host/assets/2124490/library_hero.jpg'")
        page.wait_for_function("document.querySelector('#capture-hero').currentSrc.includes('/assets/2124490/') && document.querySelector('#capture-hero').complete")
        _click_curtain_preview(page)
        page.wait_for_function('__curtainRequests.length===2')
        assert page.evaluate('!!__curtainRequests[1].bmp_b64')
        sources = page.evaluate('__captureSources')
        assert sources and all('/assets/2124490/' in src['url'] for src in sources)
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.mark.parametrize('tainted', [False, True], ids=['live-frame-first', 'tainted-video-still-fallback'])
def test_desktop_curtain_captures_owned_live_video_before_still(browser, tainted):
    page = mount(browser, settings={**SETTINGS, 'launch_curtain': True})
    try:
        hero(page)
        _curtain_capture_recorder(page)
        page.evaluate("""tainted => {
          window.__taintVideo=tainted;
          const still=new Image();still.id='capture-hero';still.crossOrigin='anonymous';
          still.src='https://steamloopback.host/assets/2124490/library_hero.jpg';
          document.querySelector('.fixture_HeaderBackgroundImage').append(still);
          const video=document.querySelector('video.continue-desktop-video');
          // This fixture serves HTML for media URLs. Override its decode error too.
          Object.defineProperties(video,{readyState:{value:4},error:{value:null},
                                         videoWidth:{value:1280},videoHeight:{value:720}});
        }""", tainted)
        page.wait_for_function("document.querySelector('#capture-hero').naturalWidth>0")
        context = page.evaluate("""() => {
          const c=window.__continueDesktopPage.launchContext();
          return {appid:c.appid,owner:c.video?.dataset.appid,live:c.video===document.querySelector('video.continue-desktop-video')};
        }""")
        assert context == {'appid': 2124490, 'owner': '2124490', 'live': True}
        page.evaluate('window.__dt.settings(true)')
        _click_curtain_preview(page)
        page.wait_for_function('__curtainRequests.length===1')
        request = page.evaluate('__curtainRequests[0]')
        assert request['appid'] == 2124490 and request['preview_only'] is True
        assert request['clean_scene'] is (not tainted)
        assert base64.b64decode(request['bmp_b64'])[:2] == b'BM'
        assert [src['tag'] for src in page.evaluate('__captureSources')] == (['VIDEO', 'IMG'] if tainted else ['VIDEO'])
        # Normal launches use the same video-first capture path as the preview.
        page.locator('#play').click()
        page.wait_for_function('__curtainRequests.length===2')
        assert page.evaluate('__curtainRequests[1].bmp_b64===__curtainRequests[0].bmp_b64')
        assert page.evaluate('__curtainRequests[1].clean_scene') is (not tainted)
        assert not page._desktop_errors
    finally:
        page.close()


def test_desktop_motion_without_reader(browser):
    card = dict(CARD,block={},facts=[],universal={},progress_state="unsupported")
    page = mount(browser,card)
    page.wait_for_selector(".continue-motion-only")
    assert not page.locator('.continue-desktop-overlay, .continue-desktop-stats, video').count()
    assert page.locator('#play-label').inner_text() == 'Play'
    page.locator('.continue-banner-tools > button').click()
    page.locator('[data-field="library"]').check()
    assert page.locator('video').count() == 1
    page.locator('.continue-banner-tools input[type=range]').fill("72")
    assert page.locator('video').evaluate('v=>v.style.objectPosition') == 'center 72%'
    page.locator('[data-field="live"]').uncheck()
    assert not page.locator('video').count()
    page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
    page.wait_for_selector('.continue-desktop-motion-marker[data-appid="999"]',state="attached")
    assert page.locator('video').count() == 1
    page.evaluate("window.__fixture.card.appid=2124490; window.__navigate('/library/app/2124490')")
    page.wait_for_selector('.continue-desktop-motion-marker[data-appid="2124490"]',state="attached")
    assert not page.locator('video').count()
    assert not page._desktop_errors
    page.close()


def test_desktop_light_without_media(browser):
    page = mount(browser,dict(CARD,media={},facts=[],block={},universal={}))
    page.locator('.continue-banner-tools > button').click()
    page.locator('[data-field="live"]').check()
    assert page.locator('.continue-banner-light').count()==1
    assert not page.locator('video').count()
    page.locator('[data-field="live"]').uncheck()
    assert not page.locator('.continue-banner-light').count()
    assert not page._desktop_errors
    page.close()


@pytest.mark.parametrize("width", [910, 3440])
def test_banner_controls_clear_steam_collections(browser, width):
    page = mount(browser)
    page.set_viewport_size({"width":width,"height":900})
    hero(page)
    page.evaluate("""() => {
        const badge = document.createElement('button');
        badge.id = 'collection-tag';
        badge.style.cssText = 'position:absolute;right:12px;top:10px;width:190px;height:44px;z-index:1000';
        badge.textContent = 'Steam collection';
        badge.onclick = () => { badge.dataset.hit = 'yes'; };
        document.querySelector('#hero').append(badge);
    }""")
    badge = page.locator('#collection-tag')
    button = page.locator('.continue-banner-tools > button')
    panel = page.locator('.continue-banner-tools > div')
    before = button.bounding_box()
    bottom = badge.bounding_box()['y'] + badge.bounding_box()['height']
    assert before['y'] >= bottom + 6
    button.click()
    assert button.bounding_box() == before
    assert panel.bounding_box()['y'] >= bottom + 6
    assert panel.evaluate("e=>e.getBoundingClientRect().bottom <= e.closest('#hero').getBoundingClientRect().bottom")
    badge.click()
    assert badge.get_attribute('data-hit') == 'yes'
    assert not panel.is_visible()
    assert not page._desktop_errors
    page.close()


# Steam lists a running game's overlay before its own library window, and both call themselves desktop windows.
OVERLAY_FIRST = """() => {
  const store=window.SteamUIStore.WindowStore, main=store.SteamUIWindows[0], frame=document.createElement('iframe');
  document.body.append(frame);
  main.IsMainDesktopWindow=()=>true;
  const overlay={BrowserWindow:frame.contentWindow,IsDesktopUIWindow:()=>true,IsGamepadUIWindow:()=>false,IsMainDesktopWindow:()=>false};
  store.SteamUIWindows=[overlay,main];
}"""


def test_card_stays_in_the_library_while_a_game_overlay_exists(browser):
    page = mount(browser)
    hero(page)
    page.evaluate(OVERLAY_FIRST)
    page.wait_for_timeout(1700)  # two ticks
    assert page.locator('.continue-desktop-overlay').count() == 1
    assert page.locator('#play-label').inner_text() == 'Continue'
    assert page.evaluate("document.querySelector('iframe').contentDocument.querySelectorAll('[class*=continue-desktop]').length") == 0
    page.close()


# A 16:9 frame from the repository stands in for the screenshot a game keeps next to its save.
PICTURE = (ROOT / "docs/img/hl-gameplay-ru.jpg").read_bytes()
WITH_PICTURE = {**CARD, "media": {**CARD["media"], "shot": "media/2124490_save.jpg?v=1700000000000"}}
BOXES = """() => {
  const box = s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect();
    return {left:r.left, right:r.right, top:r.top, bottom:r.bottom, width:r.width, height:r.height}; };
  return {hero:box('#hero'), shot:box('.continue-desktop-shot'), where:box('.continue-desktop-where'),
    rail:box('.continue-desktop-rail'), tools:box('.continue-banner-tools > button')};
}"""


def pictured(browser, card=WITH_PICTURE, picture=PICTURE, width=1440):
    page = mount(browser, card, {**SETTINGS, "live_bg": "off"}, picture=picture)
    page.set_viewport_size({"width": width, "height": 900})
    hero(page)
    if picture:
        page.wait_for_function("document.querySelector('.continue-desktop-shot img')?.naturalWidth > 0")
    return page


@pytest.mark.parametrize("width", [1280, 1440, 2560, 3440])
def test_save_picture_stands_beside_the_text(browser, width, shots):
    long = {**WITH_PICTURE, "block": {"title": "Long district and location " * 4, "sub": "Current mission " * 9,
                                      "detail": "Additional details " * 15}}
    for name, card in (("plain", WITH_PICTURE), ("long", long)):
        page = pictured(browser, card, width=width)
        box = page.evaluate(BOXES)
        shot, frame = box["shot"], box["hero"]
        assert abs(shot["width"] / shot["height"] - 16 / 9) < 0.02 and shot["height"] > 110
        assert frame["left"] < shot["left"] and abs(shot["right"] - box["tools"]["right"]) < 1
        assert box["tools"]["bottom"] <= shot["top"] and shot["bottom"] <= box["rail"]["top"]
        assert box["where"]["right"] <= shot["left"] - 8
        assert page.locator(".continue-desktop-shot figcaption").inner_text().upper() == "SAVE SCREENSHOT"
        page.screenshot(path=str(shots / f"desktop_picture_{name}_{width}.png"))
        assert page._desktop_errors == []
        page.close()


def test_save_picture_can_be_switched_off(browser):
    page = pictured(browser)
    wide = page.evaluate("getComputedStyle(document.querySelector('.continue-desktop-where')).maxWidth")
    picture, toggle = page.locator(".continue-desktop-shot"), page.locator('.continue-banner-tools [data-field="show.shot"]')
    page.locator(".continue-banner-tools > button").click()
    assert toggle.is_checked() and picture.is_visible()
    toggle.uncheck()
    assert not picture.is_visible()
    assert page.evaluate("getComputedStyle(document.querySelector('.continue-desktop-where')).maxWidth") != wide
    page.locator('.continue-banner-tools [data-field="reset-view"]').click()
    assert picture.is_visible()
    assert page._desktop_errors == []
    page.close()


def test_save_picture_that_does_not_load_leaves_no_trace(browser):
    page = pictured(browser, picture=None)
    page.wait_for_function("!document.querySelector('.continue-desktop-shot')")
    assert page.locator(SHOWN_FACTS).count() == 2
    plain = pictured(browser, CARD, picture=None)
    where = "getComputedStyle(document.querySelector('.continue-desktop-where')).maxWidth"
    assert page.evaluate(where) == plain.evaluate(where)
    assert page._desktop_errors == plain._desktop_errors == []
    page.close()
    plain.close()


def test_save_picture_on_a_narrow_banner_and_without_facts(browser):
    page = pictured(browser, width=940)
    assert not page.locator(".continue-desktop-shot").is_visible() and page.locator(SHOWN_FACTS).count() == 2
    page.set_viewport_size({"width": 1440, "height": 900})
    page.locator(".continue-desktop-shot").wait_for(state="visible")
    page.close()
    page = pictured(browser, {**WITH_PICTURE, "facts": [], "universal": {}})
    box = page.evaluate(BOXES)
    assert box["rail"] is None and box["shot"]["bottom"] <= box["hero"]["bottom"] - 16
    assert box["where"]["right"] <= box["shot"]["left"] - 8
    page.close()


def test_save_picture_caption_in_all_languages(browser):
    page = pictured(browser)
    seen = {}
    for code in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
        page.evaluate("code => window.__dt.language(code)", code)
        page.wait_for_function("text => document.querySelector('.continue-desktop-shot figcaption')?.textContent === text",
                               arg=page.evaluate("window.__dt.text('save_frame')"))
        seen[code] = page.locator(".continue-desktop-shot figcaption").text_content()
    assert len(set(seen.values())) == 7, seen
    page.close()


@pytest.mark.parametrize("size", [(1280, 800), (1280, 720), (1920, 1080)])
def test_save_picture_in_big_picture(browser, size, shots):
    """The Deck and Big Picture draw the same panel: the picture sits at the right, on the line of the facts."""
    bare = {**WITH_PICTURE, "facts": [], "universal": {}}
    for name, card, picture in (("facts", WITH_PICTURE, PICTURE), ("bare", bare, PICTURE), ("lost", WITH_PICTURE, None)):
        page = mount(browser, card, {**SETTINGS, "live_bg": "off"}, desktop=False, gamepad=True, picture=picture)
        page.set_viewport_size({"width": size[0], "height": size[1]})
        # Big Picture fills the window; the desktop frame of this fixture would make it narrower.
        page.add_style_tag(content="#bp{position:fixed!important;inset:0;z-index:99;background:#0b1016}nav,aside{display:none}")
        page.evaluate("window.__dt.bp()")
        page.wait_for_selector(".gh-title")
        if picture is None:
            page.wait_for_function("!document.querySelector('.gh-shot')")
            page.wait_for_selector(".gh-factbar")
        else:
            page.wait_for_function("document.querySelector('.gh-shot img')?.naturalWidth > 0")
            page.wait_for_timeout(700)   # the panel is fitted again when fonts and logo have arrived
            box = page.evaluate("""() => { const b = s => { const e = document.querySelector(s); if (!e) return null;
              const r = e.getBoundingClientRect(); return {left:r.left, right:r.right, top:r.top, bottom:r.bottom}; };
              return {shot:b('.gh-shot'), panel:b('.gh-panel'), bar:b('.gh-factbar'), root:b('.gh-root')}; }""")
            shot, root = box["shot"], box["root"]
            wide, high = shot["right"] - shot["left"], shot["bottom"] - shot["top"]
            assert abs(wide / high - 16 / 9) < 0.05 and high < (root["bottom"] - root["top"]) * 0.3, box
            assert shot["left"] >= box["panel"]["right"] and shot["right"] <= root["right"], box
            if box["bar"]:
                assert box["bar"]["right"] <= shot["left"] and abs(box["bar"]["bottom"] - shot["bottom"]) < 3, box
        page.screenshot(path=str(shots / f"bp_picture_{name}_{size[0]}x{size[1]}.png"))
        assert page._desktop_errors == []
        page.close()


@pytest.mark.parametrize('got,total,pct', [(0, 0, 0), (1, 200, 1), (198, 200, 99), (199, 200, 99), (200, 200, 100), (201, 200, 100)])
@pytest.mark.parametrize('native', [False, True])
def test_desktop_completion_only_reaches_100_when_complete(browser, got, total, pct, native):
    card = {**CARD, 'block': None, 'facts': [], 'media': {},
            'universal': {'achievements_unlocked': got, 'achievements_total': total},
            'trophies_summary': {'unlocked': got, 'total': total}}
    page = mount(browser, card)
    try:
        if native:
            page.evaluate('(counts) => { window.appDetailsStore.GetAchievements = () => ({nAchieved: counts[0], nTotal: counts[1]}); window.__dt.source(); }', [got, total])
        page.wait_for_function('window.__cardReplies > 0')
        if total:
            page.wait_for_function("document.querySelectorAll('.continue-desktop-fact').length >= 2")
            values = page.locator(SHOWN_FACTS).all_text_contents()
            assert len(values) == 2 and all(f'{got} / {total} \u00b7 {pct}%' in value for value in values)
        else:
            assert page.locator(SHOWN_FACTS).count() == 0
        assert not page._desktop_errors
    finally:
        page.close()
