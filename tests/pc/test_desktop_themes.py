"""Offline desktop game themes in the actual PC bundle."""
import base64

import pytest

from deck_saves import READERS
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
# Also stress these scrims with a solid white banner behind the image-logo layout.
BRIGHT_ART_THEMES = [
    (108710, "#eee0b9"), (362680, "#d96c84"),
    (391540, "#ffffff"), (424840, "#f0c43c"),
    (504230, "#ff6b8b"), (532210, "#e8a85c"),
    (541570, "#79c8f0"), (588650, "#58f0e8"),
    (646570, "#e8c26b"), (731490, "#ff9636"),
    (860510, "#86b4c8"), (1313140, "#e63946"),
    (1426210, "#edb969"), (1659420, "#e2b96c"),
    (1809540, "#5de0b8"), (2149010, "#f0c43c"),
    (2172010, "#9cd8f5"), (2592160, "#6ec6ff"),
    (4358690, "#e5cfa0"),
]
THEMES += BRIGHT_ART_THEMES
WIDTHS = (900, 1440, 2560, 3440)


def test_all_shipped_readers_have_offline_themes():
    assert len(THEMES) == len(READERS) == 39
    assert {appid for appid, _ in THEMES} == set(READERS)
    source = (ROOT / "pc/desktop_page.js").read_text(encoding="utf-8")
    themes = source.split("function gameTypography(id) {", 1)[1].split("\n  }", 1)[0].lower()
    for token in ("url(", "@import", "@font-face", "data:image", "https://", "http://"):
        assert token not in themes


def assert_contrast(page, overlay, width, image=False):
    # Remove only glyphs and their shadows. Chromium still paints the real gradients,
    # paper captions and badges, including the transforms and any layered backgrounds.
    png = page.screenshot(clip=page.locator("#hero").bounding_box(), style="""
        .continue-desktop-overlay * {
            -webkit-text-fill-color: transparent !important;
            text-shadow: none !important;
        }""")
    ratios = overlay.evaluate("""async (overlay, png) => {
        const bytes = Uint8Array.from(atob(png), ch => ch.charCodeAt(0));
        const img = await createImageBitmap(new Blob([bytes], {type:'image/png'}));
        const canvas = document.createElement('canvas');
        canvas.width = img.width;
        canvas.height = img.height;
        const ctx = canvas.getContext('2d', {willReadFrequently:true});
        ctx.drawImage(img, 0, 0);
        img.close();
        const hero = overlay.parentElement.getBoundingClientRect();
        const linear = c => c <= .04045 ? c/12.92 : ((c+.055)/1.055)**2.4;
        function luminance(x,y) {
            const [r,g,b] = ctx.getImageData(x,y,1,1).data;
            return .2126*linear(r/255) + .7152*linear(g/255) + .0722*linear(b/255);
        }
        const checks = [];
        for (const node of overlay.querySelectorAll('.continue-desktop-logo-text, ' +
                '.continue-desktop-where > *, .continue-desktop-fact-label, .continue-desktop-fact-value')) {
            if (!node.getClientRects().length) continue;
            const rect = node.getBoundingClientRect(), css = getComputedStyle(node);
            const y = Math.floor(rect.top - hero.top + rect.height/2);
            const left = Math.ceil(rect.left - hero.left + parseFloat(css.paddingLeft) + 2);
            const right = rect.right - hero.left - parseFloat(css.paddingRight) - 2;
            // Composite computed text (including alpha and color-mix) over samples
            // along the text row, then compare WCAG relative luminances.
            ctx.fillStyle = css.color;
            ctx.globalAlpha = Number(css.opacity);
            const samples = [];
            for (let x = left; x < right; x += 12) {
                const bg = luminance(x,y);
                ctx.fillRect(x,y,1,1);
                const fg = luminance(x,y);
                samples.push((Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05));
            }
            checks.push([node.className, samples.length && Math.min(...samples)]);
        }
        return checks;
    }""", base64.b64encode(png).decode("ascii"))
    assert len(ratios) == 9 - int(image)  # optional text logo, four lines and two label/value pairs
    assert all(ratio >= 5 for _, ratio in ratios), (width, ratios)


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
        for (const selector of ['where','facts','fact-text']) {
            for (const group of overlay.querySelectorAll('.continue-desktop-' + selector)) {
                const items = [...group.children].filter(n => n.getClientRects().length);
                for (let i = 1; i < items.length; ++i) {
                    const a = items[i-1], b = items[i];
                    const x = a.getBoundingClientRect(), y = b.getBoundingClientRect();
                    // Preserve subpixel line heights for adjacent label/value pairs.
                    // Only the original tilted story lines need layout coordinates.
                    const tilted = selector === 'where' &&
                        [a,b].some(n => getComputedStyle(n).transform !== 'none');
                    if (tilted ? a.offsetTop + a.offsetHeight > b.offsetTop :
                        selector === 'facts' ? x.right > y.left : x.bottom > y.top)
                        errors.push(a.className + ' overlaps ' + b.className);
                }
            }
        }
        return errors;
    }""")
    assert not problems, (width, problems)


def add_native_logo(page, appid):
    logo = ROOT / f"site/media/{appid}/logo.png"
    wide = ROOT / "site/media/1903340/logo.png"
    if not logo.exists():
        logo = wide
    if appid == 1809540:
        original = page.locator(".continue-desktop-logo-text").element_handle()
    page.route("**/fixture-logo.png", lambda route: route.fulfill(path=logo, content_type="image/png"))
    page.evaluate("""appid => {
        const img = new Image();
        img.dataset.appid = appid;
        img.src = '/fixture-logo.png';
        document.querySelector('#logo').append(img);
    }""", appid)
    if appid == 1809540:
        # Nine Sols ships a portrait mark. Verify the adapter replaces it with
        # text, then exercise a landscape Steam override like the other games.
        original.wait_for_element_state("hidden")
        page.locator(".continue-desktop-logo-text").wait_for()
        page.route("**/fixture-wide.png", lambda route: route.fulfill(path=wide, content_type="image/png"))
        page.eval_on_selector("#logo img", "img => img.src = '/fixture-wide.png'")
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
                assert overlay.locator(".continue-desktop-facts").evaluate(
                    "e => getComputedStyle(e).scrollBehavior") == "auto"
                if (appid, accent) in BRIGHT_ART_THEMES:
                    page.add_style_tag(content="#hero.continue-desktop-hero{background:white!important}")
            for width in (WIDTHS if image else WIDTHS + (1920, 1180, 830, 620)):
                page.set_viewport_size({"width": width, "height": 800})
                assert overlay.evaluate(get_accent) == accent
                assert overlay.locator(".continue-desktop-logo").count() == int(image)
                assert overlay.locator(".continue-desktop-title").get_attribute("title") == block["title"]
                assert_layout(overlay, width)
                if width in WIDTHS:
                    assert_contrast(page, overlay, width, image)
        page.evaluate("window.__fixture.card.appid=999; window.__navigate('/library/app/999')")
        page.wait_for_selector('.continue-desktop-overlay[data-appid="999"]')
        assert "NEW GAME" in hero(page).inner_text()
        styles = page.locator(".continue-desktop-style")
        assert styles.count() == 1
        assert accent not in styles.text_content().lower()
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 800})
            assert overlay.evaluate(get_accent) != accent
            assert overlay.evaluate("""e => getComputedStyle(e).getPropertyValue('--cd-accent') ===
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
