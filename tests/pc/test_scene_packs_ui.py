"""Scene choice in the real PC bundle: desktop banner, Big Picture button, dialog and F8."""
import pytest

import test_desktop_page
from test_desktop_page import CARD, SETTINGS, browser, mount  # noqa: F401  (browser is a fixture)

FILES = {name: {cut: f"scenes/2124490/city/{name}-{cut}.mp4?v=1" for cut in ("wide", "tv")} for name in ("day", "night")}
PACK = {"mode": "scene:city", "name": "City", "scenes": [
    {"mode": "scene:city/day", "name": "Day", "files": FILES["day"], "focus_y": 32, "from": 420},
    {"mode": "scene:city/night", "name": "Night", "files": FILES["night"], "focus_y": 68, "from": 1200}]}
SCENE_CARD = {**CARD, "bg_mode": "scene:city/day", "media": {**CARD["media"], "scene_packs": [PACK]}}


@pytest.fixture
def writes(monkeypatch):
    """Answer set_game_bg in the offline bridge and expose the Big Picture parts."""
    original = test_desktop_page.bundle

    def bundle():
        source, version = original()
        extra = """
window.__writes=[];const __native=window.__ghBridge;
window.__ghBridge=raw=>{const r=JSON.parse(raw);if(r.method!=='set_game_bg')return __native(raw);
  window.__writes.push(r.args[1]);if(window.__card)window.__card.bg_mode=r.args[1];window.__fixture.card.bg_mode=r.args[1];
  Promise.resolve().then(()=>window.__ghPC.reply(r.id,true,window.__refuse?null:{},r.generation));};
window.__scene={view:media=>setViewing({appid:2124490,name:'Fixture',media,mode:'scene:city'}),
  button:()=>window.__PW_MOUNT__('bp',BpSceneButton,{appid:2124490}),dialog:()=>window.__PW_MOUNT__('bp',BpSceneDialog,{appid:2124490}),
  packs:media=>window.__PW_MOUNT__('bp',ScenePacks,{appid:2124490,media,Button:p=>h('button',p,p.children)})};
"""
        return source.rsplit("})();", 1)[0] + extra + "})();", version

    monkeypatch.setattr(test_desktop_page, "bundle", bundle)


def test_desktop_selector_changes_scene_and_keeps_framing_apart(browser, writes):  # noqa: F811
    page = mount(browser, SCENE_CARD)
    video = page.locator("video")
    page.wait_for_function("document.querySelector('video')?.src.includes('day-wide.mp4')")
    assert video.evaluate("v=>v.style.objectPosition") == "center 32%"
    video.evaluate("v=>{v.currentTime=50;v.dispatchEvent(new Event('timeupdate'))}")
    page.locator(".continue-banner-tools > button").click()
    page.locator(".continue-banner-tools input[type=range]").fill("20")
    page.locator(".continue-banner-tools input[type=range]").dispatch_event("change")
    select = page.locator(".continue-banner-tools select[aria-label='Live background']")
    assert select.locator("option").all_inner_texts() == ["Auto", "City: by time of day", "City: Day", "City: Night"]
    select.select_option("scene:city/night")
    page.wait_for_function("document.querySelector('video')?.src.includes('night-wide.mp4')")
    assert video.evaluate("v=>v.style.objectPosition") == "center 68%"
    page.evaluate("setTimeout(()=>window.__dt.source())")
    select.select_option("scene:city/day")   # the menu stays open while the banner is drawn again
    page.wait_for_function("document.querySelector('video')?.src.includes('day-wide.mp4')")
    assert video.evaluate("v=>v.style.objectPosition") == "center 20%"
    assert page.evaluate("window.__writes") == ["scene:city/night", "scene:city/day"]
    assert not page._desktop_errors
    page.close()


def test_big_picture_f8_cycles_and_dialog_picks(browser, writes):  # noqa: F811
    page = mount(browser, SCENE_CARD, SETTINGS, desktop=False, gamepad=True)
    page.evaluate("""media=>{window.__media=media;window.__scene.button();window.__scene.view(media);}""", SCENE_CARD["media"])
    page.wait_for_timeout(50)
    release = "k=>window.dispatchEvent(new KeyboardEvent('keyup',{key:'F8',...k}))"
    for _ in range(3):
        page.evaluate(release, {})
        page.wait_for_timeout(300)
    assert page.evaluate("window.__writes") == ["scene:city/day", "scene:city/night", "scene:city"]
    page.evaluate(release, {"ctrlKey": True})
    page.evaluate("window.__hidden=true")
    page.evaluate(release, {})
    page.wait_for_timeout(50)
    assert len(page.evaluate("window.__writes")) == 3
    page.evaluate("window.__hidden=false;window.__scene.dialog()")
    page.wait_for_timeout(300)
    page.evaluate(release, {})   # the button is gone, so is its key
    assert len(page.evaluate("window.__writes")) == 3
    assert not page._desktop_errors
    page.close()


def prepare_big_picture_video(page):
    # Hold synthetic media requests until the test dispatches an error. No codec or network
    # timing should decide this lifecycle test; page.close disposes of the pending requests.
    page.route('**/scenes/**', lambda route: None)


def test_pack_bridge_errors_restore_controls_in_all_languages(browser, writes):
    page = mount(browser, SCENE_CARD, SETTINGS, desktop=False, gamepad=True)
    try:
        page.evaluate('''() => {
          const bridge=window.__ghBridge;
          window.__packCalls=[];
          window.__ghBridge=raw=>{const r=JSON.parse(raw);
            if(['import_scene_pack','remove_scene_pack'].includes(r.method))window.__packCalls.push(r.method);
            if(r.method!=='set_game_bg')return bridge(raw);
            Promise.resolve().then(()=>window.__ghPC.reply(r.id,false,'fixture failure',r.generation));};
        }''')
        messages = set()
        for language in ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'):
            page.evaluate('([language,media])=>{window.__dt.language(language);window.__scene.view(media);window.__scene.packs(media)}',
                          [language, SCENE_CARD['media']])
            buttons = page.locator('#bp').get_by_role('button')
            for action in ('import', 'remove'):
                if action == 'import':
                    buttons.first.click()
                else:
                    buttons.nth(1).click()
                    buttons.nth(1).click()
                alert = page.get_by_role('alert')
                alert.wait_for()
                message = alert.inner_text()
                assert message == page.evaluate("window.__dt.text('scene_failed')")
                assert message != 'scene_failed'
                messages.add(message)
                assert buttons.evaluate_all('nodes=>nodes.every(n=>!n.disabled)')
                assert page.evaluate('window.__packCalls') == []
        assert len(messages) == 7 and page._desktop_errors == []
    finally:
        page.close()


def test_pack_limit_is_visible_in_all_languages(browser, writes):  # noqa: F811
    page = mount(browser, SCENE_CARD, SETTINGS, desktop=False, gamepad=True)
    try:
        page.evaluate("""() => {
          const bridge=window.__ghBridge;
          window.__ghBridge=raw=>{const r=JSON.parse(raw); if(r.method!=='import_scene_pack')return bridge(raw);
            Promise.resolve().then(()=>window.__ghPC.reply(r.id,true,{ok:false,error:'limit'},r.generation));};
        }""")
        messages = set()
        for language in ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'):
            page.evaluate('language => { window.__dt.language(language); window.__scene.packs(); }', language)
            page.locator('#bp').get_by_role('button').click()
            alert = page.get_by_role('alert')
            alert.wait_for()
            message = alert.inner_text()
            assert message == page.evaluate("window.__dt.text('scene_limit')")
            assert '8' in message and '?' not in message
            messages.add(message)
        assert len(messages) == 7 and page._desktop_errors == []
    finally:
        page.close()


def test_home_scene_stops_and_resumes_with_reduced_motion(browser):  # noqa: F811
    page = mount(browser, SCENE_CARD, {**SETTINGS, 'home_music': False, 'home_live': True},
                 desktop=False, gamepad=True, route='/library/home')
    try:
        prepare_big_picture_video(page)
        page.emulate_media(reduced_motion='reduce')
        page.evaluate("""() => {
          const hero=document.createElement('img'); hero.src='/assets/2124490/library_hero.jpg';
          hero.style.cssText='width:100vw;height:300px;opacity:1'; document.body.append(hero);
        }""")
        # Home binds its target document on the first activity tick.
        page.wait_for_timeout(1500)
        assert page.locator('#gh-homelive video').count() == 0
        assert page.evaluate('window.__plays') == 0
        page.emulate_media(reduced_motion='no-preference')
        page.wait_for_function("document.querySelector('#gh-homelive video')?.src.includes('day-tv.mp4')")
        page.evaluate("window.__sceneVideo=document.querySelector('#gh-homelive video')")
        assert not page.evaluate('window.__sceneVideo.paused')
        page.emulate_media(reduced_motion='reduce')
        page.wait_for_function('window.__sceneVideo.paused')
        page.wait_for_function("!document.querySelector('#gh-homelive video')")
        assert page._desktop_errors == []
    finally:
        page.close()


def test_big_picture_scene_obeys_reduced_motion_and_live_changes(browser):  # noqa: F811
    page = mount(browser, SCENE_CARD, SETTINGS, desktop=False, gamepad=True)
    try:
        prepare_big_picture_video(page)
        page.emulate_media(reduced_motion='reduce')
        page.evaluate('window.__dt.bp()')
        page.wait_for_selector('.gh-root[data-progress-state="ready"]', state='attached')
        assert page.locator('.gh-root video').count() == 0
        assert page.evaluate('window.__plays') == 0
        assert page.locator('.gh-root img.gh-bg').get_attribute('src').endswith(SCENE_CARD['media']['wall'])
        page.emulate_media(reduced_motion='no-preference')
        page.wait_for_selector('.gh-root video', state='attached')
        page.evaluate("window.__sceneVideo=document.querySelector('.gh-root video'); window.__sceneVideo.play()")
        assert not page.evaluate('window.__sceneVideo.paused')
        page.emulate_media(reduced_motion='reduce')
        page.wait_for_function("!document.querySelector('.gh-root video') && window.__sceneVideo.paused")
        page.evaluate('window.__PW_UNMOUNT__()')
        page.emulate_media(reduced_motion='no-preference')
        assert page.locator('.gh-root').count() == 0
        assert page._desktop_errors == []
    finally:
        page.close()


@pytest.mark.parametrize('wall', [True, False], ids=['still', 'native-art'])
def test_big_picture_video_error_falls_back_and_new_url_retries(browser, wall):  # noqa: F811
    card = {**SCENE_CARD, 'media': {**SCENE_CARD['media']}}
    if not wall:
        card['media'].pop('wall', None)
    page = mount(browser, card, SETTINGS, desktop=False, gamepad=True)
    try:
        prepare_big_picture_video(page)
        page.evaluate('window.__dt.bp()')
        video = page.locator('.gh-root video')
        video.wait_for(state='attached')
        assert 'day-tv.mp4' in video.get_attribute('src')
        video.dispatch_event('error')
        page.wait_for_function("!document.querySelector('.gh-root video')")
        assert page.locator('.gh-root img.gh-bg').count() == int(wall)
        if wall:
            assert page.locator('.gh-root img.gh-bg').get_attribute('src').endswith(card['media']['wall'])
        for scene in ('night', 'day'):
            page.evaluate("scene => { window.__fixture.card.bg_mode='scene:city/'+scene; window.__dt.source(); }", scene)
            page.wait_for_function("scene => document.querySelector('.gh-root video')?.src.includes(scene+'-tv.mp4')", arg=scene)
        assert page._desktop_errors == []
    finally:
        page.close()
