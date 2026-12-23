"""Headless Chromium Playwright smoke tests for site/ showcase and PcSettings CSS/focus."""
from __future__ import annotations

import re
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


def _extract_js_template_const(path: Path, const_name: str) -> str:
    txt = path.read_text(encoding="utf-8")
    m = re.search(rf"const\s+{re.escape(const_name)}\s*=\s*`([\s\S]*?)`;", txt)
    if not m:
        raise AssertionError(f"Could not extract {const_name} from {path}")
    return m.group(1)


class SiteAndPcSettingsPlaywrightTests(unittest.TestCase):
    def test_site_presets_3langs_3viewports_and_pc_settings_focus_layout(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright not installed")

        import preview

        class _QuietPreviewHandler(preview.PreviewHandler):
            def log_message(self, fmt, *args):
                pass

        server = preview._PreviewHTTPServer(("127.0.0.1", 0), _QuietPreviewHandler)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        pc_settings_css = _extract_js_template_const(ROOT / "pc" / "bp_public_settings.js", "PC_SETTINGS_CSS")
        pc_suffix_css = _extract_js_template_const(ROOT / "pc" / "bp_suffix.js", "__pcSettingsStyle")
        ctrl_src = (ROOT / "pc" / "bp_public_controls.js").read_text(encoding="utf-8")
        art_m = re.search(r'h\("style",\s*null,\s*`([\s\S]*?)`\)', ctrl_src)
        self.assertIsNotNone(art_m, "Could not extract ArtPicker <style> CSS")
        art_picker_css = art_m.group(1).replace('${t(\'pc_applying\')}', "Applying...")

        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception as exc:
                    self.skipTest(f"chromium unavailable: {type(exc).__name__}")
                try:
                    context = browser.new_context()
                    # Keep test strictly offline: stub external font CDN requests with 200 empty CSS.
                    context.route(
                        "**://fonts.googleapis.com/**",
                        lambda route: route.fulfill(status=200, content_type="text/css", body=""),
                    )
                    context.route(
                        "**://fonts.gstatic.com/**",
                        lambda route: route.fulfill(status=200, content_type="font/woff2", body=b""),
                    )
                    page = context.new_page()

                    console_errors: list[str] = []
                    page_errors: list[str] = []
                    http_errors: list[str] = []
                    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: page_errors.append(str(e)))
                    page.on(
                        "response",
                        lambda r: http_errors.append(f"{r.status} {r.url}")
                        if r.status >= 400 and f"127.0.0.1:{port}" in r.url
                        else None,
                    )

                    # 1. Site layout, RU/UK/EN #presetSeg clickability (R4 Bug 2), music hidden, images, XSS
                    preset_clicks = 0
                    for vp in ((360, 800), (768, 1024), (1280, 800)):
                        page.set_viewport_size({"width": vp[0], "height": vp[1]})
                        for lang in ("en", "uk", "ru"):
                            page.mouse.move(0, 0)
                            page.goto(f"http://127.0.0.1:{port}/?lang={lang}", wait_until="networkidle")
                            actual_lang = page.evaluate("() => document.documentElement.lang")
                            self.assertEqual(actual_lang, lang, f"?lang={lang} did not activate language (got {actual_lang!r})")
                            expected_readers = {"en": "38 readers", "uk": "38 рідерів", "ru": "38 ридеров"}[lang]
                            self.assertEqual(page.locator("#v020EmuReaders").inner_text().strip(), expected_readers)
                            # VERIFY-R10 #7: tiles #1, #5 & #tourClose aria-label localized in all 3 languages
                            exp_boss = {"en": "Boss attempts", "uk": "Спроби на боса", "ru": "Попытки на босса"}[lang]
                            exp_trailer = {"en": "store trailer", "uk": "трейлер із магазину", "ru": "трейлер из магазина"}[lang]
                            exp_close = {"en": "Close demo", "uk": "Закрити демо", "ru": "Закрыть демо"}[lang]
                            self.assertEqual(page.locator('[data-i18n="v020.f1.boss"]').inner_text().strip(), exp_boss)
                            self.assertEqual(page.locator('[data-i18n="v020.f5.trailer"]').inner_text().strip(), exp_trailer)
                            self.assertEqual(page.locator("#tourClose").get_attribute("aria-label"), exp_close)
                            music_hidden = page.evaluate("() => document.getElementById('musicBtn')?.hidden === true")
                            self.assertTrue(music_hidden, f"#musicBtn not hidden on {lang} {vp}")

                            overflow = page.evaluate(
                                "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
                            )
                            self.assertLessEqual(overflow, 1, f"Horizontal overflow {overflow}px on {lang} {vp}")

                            broken_imgs = page.evaluate(
                                """async () => {
                                    const imgs = [...document.images].filter(i => i.getAttribute('src'));
                                    // Covers are loading="lazy": ask for them now, or a busy machine reports "not started" as broken.
                                    imgs.forEach(i => { i.loading = 'eager'; });
                                    await Promise.all(imgs.map(i => i.complete ? Promise.resolve() : new Promise(res => {
                                        i.addEventListener('load', res, { once: true });
                                        i.addEventListener('error', res, { once: true });
                                        setTimeout(res, 15000);
                                    })));
                                    return imgs.filter(i => i.naturalWidth === 0).map(i => i.src);
                                }"""
                            )
                            self.assertEqual(broken_imgs, [], f"Broken images on {lang} {vp}: {broken_imgs}")

                            btns = page.locator("#presetSeg button")
                            self.assertEqual(btns.count(), 3, f"Expected 3 preset buttons on {lang} {vp}")
                            for idx in range(3):
                                btn = btns.nth(idx)
                                btn.scroll_into_view_if_needed()
                                hit_ok = page.evaluate(
                                    """(i) => {
                                        const b = document.querySelectorAll('#presetSeg button')[i];
                                        const r = b.getBoundingClientRect();
                                        const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                                        return b === el || b.contains(el);
                                    }""",
                                    idx,
                                )
                                self.assertTrue(hit_ok, f"Preset button #{idx} occluded on {lang} {vp}")
                                btn.click(timeout=3000)
                                preset_clicks += 1

                    self.assertEqual(preset_clicks, 27)

                    # 1b. 4K viewport + real Deck/PC & Stock/Continue toggles + real #catalogSearch XSS + Range/NUL HTTP checks
                    page.set_viewport_size({"width": 3840, "height": 2160})
                    page.goto(f"http://127.0.0.1:{port}/?lang=en", wait_until="networkidle")
                    ov4k = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    self.assertLessEqual(ov4k, 1, f"4K horizontal overflow {ov4k}px")
                    for sel in ("#viewStock", "#viewContinue", 'button[data-dev="pc"]', 'button[data-dev="deck"]'):
                        loc = page.locator(sel)
                        self.assertEqual(loc.count(), 1, f"Expected live selector {sel} in site/index.html")
                        loc.click(timeout=3000)
                        self.assertEqual(loc.get_attribute("aria-pressed"), "true", f"{sel} did not toggle aria-pressed")

                    # Real #catalogSearch XSS smoke check (R6-Bug 5)
                    search = page.locator("#catalogSearch")
                    self.assertEqual(search.count(), 1, "#catalogSearch missing from site/index.html")
                    search.fill('<img src=x onerror="window.__xss=1">')
                    self.assertIsNone(page.evaluate("() => window.__xss ?? null"))
                    self.assertTrue(page.locator("#catalogEmpty").is_visible())

                    # Interactive v0.2.0 Live Trophy Toast tile click + localized grade check across EN/UK/RU
                    tbtn = page.locator("#v020TrophyBtn")
                    self.assertEqual(tbtn.count(), 1, "#v020TrophyBtn missing from site/index.html")
                    tbtn.scroll_into_view_if_needed()
                    before_cnt = page.locator("#v020TrophyCount").inner_text()
                    tbtn.click(timeout=3000)
                    after_cnt = page.locator("#v020TrophyCount").inner_text()
                    self.assertNotEqual(before_cnt, after_cnt, "#v020TrophyBtn did not increment trophy count")
                    self.assertEqual(page.locator("#v020TrophyGrade").inner_text().strip(), "SILVER")
                    page.locator('.lang button[data-lang="uk"]').click(timeout=3000)
                    self.assertEqual(page.evaluate("() => document.documentElement.lang"), "uk")
                    self.assertEqual(page.locator("#v020TrophyGrade").inner_text().strip(), "СРІБЛО")
                    self.assertEqual(page.locator("#v020TrophyName").inner_text().strip(), "Бездоганний забіг")
                    page.locator('.lang button[data-lang="ru"]').click(timeout=3000)
                    self.assertEqual(page.locator("#v020TrophyGrade").inner_text().strip(), "СЕРЕБРО")
                    self.assertEqual(page.locator("#v020TrophyName").inner_text().strip(), "Без единого урона")

                    # Byte-range HTTP 206 / 416 + NUL URL HTTP 400 smoke check on PreviewHandler (R6-Item 7)
                    import urllib.error
                    import urllib.request
                    r206_req = urllib.request.Request(f"http://127.0.0.1:{port}/index.html", headers={"Range": "bytes=0-127"})
                    with urllib.request.urlopen(r206_req, timeout=5) as resp:
                        self.assertEqual(resp.status, 206)
                        self.assertEqual(len(resp.read()), 128)
                    r416_req = urllib.request.Request(f"http://127.0.0.1:{port}/index.html", headers={"Range": "bytes=999999999-"})
                    with self.assertRaises(urllib.error.HTTPError) as ctx416:
                        urllib.request.urlopen(r416_req, timeout=5)
                    self.assertEqual(ctx416.exception.code, 416)
                    ctx416.exception.close()
                    with self.assertRaises(urllib.error.HTTPError) as ctx400:
                        urllib.request.urlopen(f"http://127.0.0.1:{port}/%00", timeout=5)
                    self.assertEqual(ctx400.exception.code, 400)
                    ctx400.exception.close()

                    self.assertEqual(console_errors, [], f"Console errors: {console_errors}")
                    self.assertEqual(page_errors, [], f"Page errors: {page_errors}")
                    self.assertEqual(http_errors, [], f"HTTP errors: {http_errors}")

                    # 2. PcSettings & ArtPicker CSS/DOM checks: NoteEditor focus ring, gamepad .gpfocus,
                    #    UpdateRow width, disabled controls (R6-Bug 4), ArtPicker password input (R6-Bug 3)
                    pc_page = context.new_page()
                    pc_page.set_viewport_size({"width": 1280, "height": 800})
                    pc_page.set_content(
                        f"""<!doctype html><html><head><style>{pc_settings_css}\n{pc_suffix_css}\n{art_picker_css}</style></head>
                        <body style="margin:0;background:#101820">
                          <div class="cps" style="width:1040px">
                            <div class="cps-layout">
                              <div class="cps-nav"></div>
                              <div class="cps-content" style="width:840px;box-sizing:border-box">
                                <div class="cps-row choices">
                                  <div id="taWrap" class="cps-ta-wrap">
                                    <textarea id="ta" rows="3" style="resize:none">Boss 3</textarea>
                                  </div>
                                </div>
                                <div class="cps-field">
                                  <div id="inWrap" class="cps-input-wrap">
                                    <input id="inp" type="text" value="XXXX-XXXX-XXXX" />
                                  </div>
                                </div>
                                <div id="uRow" class="continue-pc-row">
                                  <div id="uCtrl" class="continue-pc-control" role="button">Install update · 0.2.0</div>
                                  <div id="uDis" class="continue-pc-control" role="button" aria-disabled="true">Disabled</div>
                                </div>
                              </div>
                            </div>
                          </div>
                          <div class="gh-art" style="width:900px">
                            <div id="artRow" class="gh-art-key-row">
                              <div id="artWrap" class="gh-art-inw gpfocus">
                                <input id="artIn" class="gh-art-in" type="password" value="secret" />
                              </div>
                              <div class="gh-art-reset">Save</div>
                            </div>
                          </div>
                        </body></html>""",
                        wait_until="load",
                    )

                    unfocused = pc_page.evaluate(
                        """() => {
                            const s = getComputedStyle(document.getElementById('ta'));
                            return { outlineStyle: s.outlineStyle, bg: s.backgroundColor };
                        }"""
                    )
                    self.assertEqual(unfocused["outlineStyle"], "none")

                    focused = pc_page.evaluate(
                        """() => {
                            const ta = document.getElementById('ta');
                            ta.focus();
                            const s = getComputedStyle(ta);
                            return { outlineStyle: s.outlineStyle, outlineWidth: s.outlineWidth, bg: s.backgroundColor };
                        }"""
                    )
                    self.assertEqual(focused["outlineStyle"], "solid")
                    self.assertEqual(focused["outlineWidth"], "2px")
                    self.assertEqual(focused["bg"], "rgba(255, 255, 255, 0.14)")

                    gp = pc_page.evaluate(
                        """() => {
                            document.activeElement?.blur?.();
                            const tw = document.getElementById('taWrap');
                            const iw = document.getElementById('inWrap');
                            tw.classList.add('gpfocus');
                            iw.classList.add('gpfocus');
                            const tws = getComputedStyle(tw);
                            const tas = getComputedStyle(document.getElementById('ta'));
                            const iws = getComputedStyle(iw);
                            const ins = getComputedStyle(document.getElementById('inp'));
                            const uRect = document.getElementById('uCtrl').getBoundingClientRect();
                            return {
                                twOutline: tws.outlineStyle + ' ' + tws.outlineWidth,
                                taBg: tas.backgroundColor,
                                iwOutline: iws.outlineStyle + ' ' + iws.outlineWidth,
                                inBg: ins.backgroundColor,
                                uWidth: uRect.width,
                            };
                        }"""
                    )
                    self.assertEqual(gp["twOutline"], "solid 2px")
                    self.assertEqual(gp["taBg"], "rgba(255, 255, 255, 0.14)")
                    self.assertEqual(gp["iwOutline"], "solid 2px")
                    self.assertEqual(gp["inBg"], "rgba(255, 255, 255, 0.14)")
                    self.assertGreater(gp["uWidth"], 700.0, f"UpdateRow control too narrow: {gp['uWidth']}px")

                    # R6-Bug 3 (ArtPicker dark password input + gpfocus) & R6-Bug 4 (disabled control style)
                    art_and_dis = pc_page.evaluate(
                        """() => {
                            const dis = getComputedStyle(document.getElementById('uDis'));
                            const row = getComputedStyle(document.getElementById('artRow'));
                            const wrap = getComputedStyle(document.getElementById('artWrap'));
                            const inp = getComputedStyle(document.getElementById('artIn'));
                            const inpRect = document.getElementById('artIn').getBoundingClientRect();
                            return {
                                disOpacity: dis.opacity,
                                disCursor: dis.cursor,
                                artRowDisplay: row.display,
                                artWrapOutline: wrap.outlineStyle + ' ' + wrap.outlineWidth,
                                artInBg: inp.backgroundColor,
                                artInColor: inp.color,
                                artInWidth: inpRect.width,
                            };
                        }"""
                    )
                    self.assertEqual(art_and_dis["disOpacity"], "0.5")
                    self.assertEqual(art_and_dis["disCursor"], "default")
                    self.assertEqual(art_and_dis["artRowDisplay"], "flex")
                    self.assertEqual(art_and_dis["artWrapOutline"], "solid 2px")
                    self.assertEqual(art_and_dis["artInBg"], "rgba(255, 255, 255, 0.08)")
                    self.assertEqual(art_and_dis["artInColor"], "rgb(232, 237, 243)")
                    self.assertGreater(art_and_dis["artInWidth"], 500.0)
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
