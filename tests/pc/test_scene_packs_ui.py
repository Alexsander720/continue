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

    def bundle(baseline=False):
        source, version = original(baseline)
        extra = """
window.__writes=[];const __native=window.__ghBridge;
window.__ghBridge=raw=>{const r=JSON.parse(raw);if(r.method!=='set_game_bg')return __native(raw);
  window.__writes.push(r.args[1]);if(window.__card)window.__card.bg_mode=r.args[1];window.__fixture.card.bg_mode=r.args[1];
  Promise.resolve().then(()=>window.__ghPC.reply(r.id,true,window.__refuse?null:{},r.generation));};
window.__scene={view:media=>setViewing({appid:2124490,name:'Fixture',media,mode:'scene:city'}),
  button:()=>window.__PW_MOUNT__('bp',BpSceneButton,{appid:2124490}),dialog:()=>window.__PW_MOUNT__('bp',BpSceneDialog,{appid:2124490})};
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
    select = page.locator(".continue-banner-tools select")
    assert select.locator("option").all_inner_texts() == ["Auto", "City: by time of day", "City: Day", "City: Night"]
    select.select_option("scene:city/night")
    page.wait_for_function("document.querySelector('video')?.src.includes('night-wide.mp4')")
    assert video.evaluate("v=>v.style.objectPosition") == "center 68%"
    page.evaluate("setTimeout(()=>window.__dt.source())")
    page.locator(".continue-banner-tools > button").click()
    page.locator(".continue-banner-tools select").select_option("scene:city/day")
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
