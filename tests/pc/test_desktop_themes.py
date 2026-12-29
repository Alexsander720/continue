"""Offline desktop game themes in the actual PC bundle."""
import pytest

from test_desktop_page import CARD, ROOT, browser, hero, mount


THEMES = [
    (2322010, "#b6d9ef"), (2651280, "#89e6ff"),
    (1874000, "#d6c6fa"), (1903340, "#ecd196"),
    (2124490, "#b0120e"), (2531310, "#ffffff"),
    (1091500, "#f3e600"), (2215430, "#d93829"),
    (1850570, "#6fd3f5"), (2420110, "#6fe6e0"),
    (990080, "#dcbc76"), (524220, "#dad4bb"),
    (367520, "#d5e4ed"), (1145360, "#f06449"),
    (1145350, "#58e0b0"), (2379780, "#ff4d5a"),
    (413150, "#f2c56d"), (1092790, "#e29538"),
    (2129530, "#d63338"), (2947440, "#e03e4d"),
]
WIDTHS = (900, 1440, 2560, 3440)


def assert_layout(overlay, width):
    problems = overlay.evaluate("""overlay => {
        const errors = [];
        const hero = overlay.parentElement.getBoundingClientRect();
        const inside = (r,p) => r.left>=p.left && r.right<=p.right && r.top>=p.top && r.bottom<=p.bottom;
        for (const node of [overlay,...overlay.querySelectorAll('*')]) {
            if (!node.getClientRects().length || node.ownerSVGElement) continue;
            const r = node.getBoundingClientRect(), parent = node.parentElement;
            if (!inside(r,hero)) errors.push(node.className + ' outside hero');
            // The original skewed title and rotated caption paint beyond their
            // layout boxes. Check their untransformed layout within .where too.
            const tilted = node.matches('[data-appid="2651280"] .continue-desktop-title, ' +
                                        '[data-appid="1874000"] .continue-desktop-subtitle');
            if (tilted && getComputedStyle(node).transform !== 'none' && node.offsetParent === parent) {
                if (node.offsetLeft < 0 || node.offsetTop < 0 ||
                    node.offsetLeft + node.offsetWidth > parent.clientWidth ||
                    node.offsetTop + node.offsetHeight > parent.clientHeight)
                    errors.push(node.className + ' outside layout parent');
            } else if (!inside(r,parent.getBoundingClientRect())) {
                errors.push(node.className + ' outside ' + parent.className);
            }
        }
        const boxes = {};
        for (const name of ['logo','where','rail','facts']) {
            const node = overlay.querySelector('.continue-desktop-' + name) ||
                         (name === 'logo' && overlay.querySelector('.continue-desktop-logo-text'));
            const rect = node && node.getBoundingClientRect();
            if (!rect || rect.width <= 0 || rect.height <= 0) errors.push('missing or empty ' + name);
            else boxes[name] = rect;
        }
        // Facts must be contained by the rail. All other pairs must be disjoint.
        for (const [a,b] of [['logo','where'],['logo','rail'],['where','rail'],
                             ['logo','facts'],['where','facts']]) {
            const x = boxes[a], y = boxes[b];
            if (x && y && x.left < y.right && x.right > y.left && x.top < y.bottom && x.bottom > y.top)
                errors.push(a + ' overlaps ' + b);
        }
        return errors;
    }""")
    assert not problems, (width, problems)


def add_native_logo(page, appid):
    logo = ROOT / f"site/media/{appid}/logo.png"
    if not logo.exists():
        logo = ROOT / "site/media/1903340/logo.png"
    page.route("**/fixture-logo.png", lambda route: route.fulfill(path=logo, content_type="image/png"))
    page.evaluate("""appid => {
        const img = new Image();
        img.dataset.appid = appid;
        img.src = '/fixture-logo.png';
        document.querySelector('#logo').append(img);
    }""", appid)
    page.wait_for_function("document.querySelector('.continue-desktop-logo')?.naturalWidth > 0")


@pytest.mark.parametrize("appid, accent", THEMES)
def test_theme_switch_and_long_text(browser, appid, accent):
    block = {"kicker": "Место последнего сохранения " * 6,
             "title": "Летние луга " * 10, "sub": "Найти участников экспедиции " * 7,
             "detail": "Длинное описание " * 10}
    facts = [{**CARD["facts"][0], "label": "Здоровье"},
             {**CARD["facts"][1], "label": "Предметы", "value": "10 / 10", "full": True}]
    page = mount(browser, card={**CARD, "appid": appid, "block": block, "facts": facts},
                 route=f"/library/app/{appid}", power={"ac": False})
    try:
        overlay = hero(page)
        assert overlay.locator(".continue-desktop-logo-text").count() == 1
        assert overlay.locator(".continue-desktop-fact-value.is-full").inner_text() == "10 / 10"
        get_accent = "e=>getComputedStyle(e).getPropertyValue('--cd-accent')"
        for image in (False, True):
            if image:
                page.emulate_media(reduced_motion="reduce")
                add_native_logo(page, appid)
                assert overlay.evaluate("""e => e.getAnimations({subtree:true}).every(
                    animation => animation.effect.getTiming().iterations !== Infinity)""")
            for width in (WIDTHS if image else WIDTHS + (1920, 1180, 830, 620)):
                page.set_viewport_size({"width": width, "height": 800})
                assert overlay.evaluate(get_accent) == accent
                assert overlay.locator(".continue-desktop-logo").count() == int(image)
                assert overlay.locator(".continue-desktop-title").get_attribute("title") == block["title"]
                assert_layout(overlay, width)
        page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
        page.wait_for_selector('.continue-desktop-overlay[data-appid="999"]')
        assert "NEW GAME" in hero(page).inner_text()
        styles = page.locator(".continue-desktop-style")
        assert styles.count() == 1
        assert accent not in styles.text_content().lower()
        assert hero(page).evaluate(get_accent) != accent
        assert hero(page).evaluate("""e => getComputedStyle(e).getPropertyValue('--cd-accent') ===
            getComputedStyle(e.parentElement).getPropertyValue('--cd-accent')""")
        assert not [msg.text for msg in page.console_messages() if msg.type == "error"]
        assert not page._desktop_errors
    finally:
        page.close()


def test_expedition_logo_moves_above_text_on_resize(browser):
    page = mount(browser, card={**CARD, "appid": 1903340},
                 route="/library/app/1903340", power={"ac": False})
    try:
        overlay = hero(page)
        assert overlay.locator(".continue-desktop-logo-text").count() == 1
        add_native_logo(page, 1903340)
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
        assert not [msg.text for msg in page.console_messages() if msg.type == "error"]
        assert not page._desktop_errors
    finally:
        page.close()
