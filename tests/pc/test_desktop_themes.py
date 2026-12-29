"""Offline desktop game themes in the actual PC bundle."""
import base64

import pytest

from test_desktop_page import CARD, ROOT, browser, hero, mount


@pytest.mark.parametrize("appid, accent", [
    (2322010, "#b6d9ef"), (2651280, "#89e6ff"),
    (1874000, "#d6c6fa"), (1903340, "#ecd196"),
])
def test_theme_switch_and_long_text(browser, appid, accent):
    block = {"title": "Летние луга " * 10, "sub": "Найти участников экспедиции " * 7,
             "detail": "Длинное описание " * 10}
    page = mount(browser, card={**CARD, "appid": appid, "block": block},
                 route=f"/library/app/{appid}", power={"ac": False})
    try:
        overlay = hero(page)
        assert overlay.evaluate("e=>getComputedStyle(e).getPropertyValue('--cd-accent')") == accent
        for width in (1920, 1180, 830, 620):
            page.set_viewport_size({"width": width, "height": 800})
            assert overlay.locator(".continue-desktop-title").get_attribute("title") == block["title"]
            assert overlay.evaluate("""e=>{
                const box = e.parentElement.getBoundingClientRect();
                return [...e.children].every(n=>{
                    const r=n.getBoundingClientRect();
                    return r.left>=box.left && r.right<=box.right && r.top>=box.top && r.bottom<=box.bottom;
                });
            }"""), width
        page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
        page.wait_for_selector('.continue-desktop-overlay[data-appid="999"]')
        assert "NEW GAME" in hero(page).inner_text()
        styles = page.locator(".continue-desktop-style")
        assert styles.count() == 1 and accent not in styles.text_content()
        assert not page._desktop_errors
    finally:
        page.close()


def test_expedition_logo_moves_above_text_on_resize(browser):
    page = mount(browser, card={**CARD, "appid": 1903340},
                 route="/library/app/1903340", power={"ac": False})
    try:
        overlay = hero(page)
        assert overlay.locator(".continue-desktop-logo-text").count() == 1
        logo = (ROOT / "site/media/1903340/logo.png").read_bytes()
        page.evaluate("""src=>{
            const img = new Image();
            img.dataset.appid = '1903340';
            img.src=src;
            document.querySelector('#logo').append(img);
        }""", "data:image/png;base64," + base64.b64encode(logo).decode())
        page.wait_for_function("document.querySelector('.continue-desktop-logo')?.naturalWidth > 0")
        for width, side_by_side in [(1440, True), (830, False), (1600, True)]:
            page.set_viewport_size({"width": width, "height": 900})
            image = overlay.locator(".continue-desktop-logo").bounding_box()
            where = overlay.locator(".continue-desktop-where").bounding_box()
            row = overlay.locator(".continue-desktop-rail").bounding_box()
            assert image["height"] > 0
            assert image["y"] + image["height"] <= row["y"]
            if side_by_side:
                assert image["x"] + image["width"] <= where["x"]
            else:
                assert image["y"] + image["height"] <= where["y"]
        assert not page._desktop_errors
    finally:
        page.close()
