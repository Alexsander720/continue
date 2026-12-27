"""The website and the look of the PC settings in a real browser."""
from __future__ import annotations

import re
import sys
import threading
import unittest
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
    def test_the_website_and_the_pc_settings(self):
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

                    # 1. The page: three languages, a phone, a tablet and a monitor
                    address = f"http://127.0.0.1:{port}/"
                    heading = {"en": "Your games remember where you stopped", "uk": "Твої ігри пам'ятають, де ти зупинився",
                               "ru": "Твои игры помнят, где ты остановился"}
                    place = {"en": "Little China", "uk": "Малий Китай", "ru": "Маленький Китай"}
                    sideways = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
                    for width, height in ((360, 800), (768, 1024), (1280, 800)):
                        page.set_viewport_size({"width": width, "height": height})
                        for lang in ("en", "uk", "ru"):
                            with self.subTest(width=width, lang=lang):
                                page.goto(f"{address}?lang={lang}", wait_until="networkidle")
                                self.assertEqual(page.evaluate("() => document.documentElement.lang"), lang)
                                self.assertEqual(page.locator("h1").inner_text().replace("\n", " "), heading[lang])
                                self.assertIn(place[lang], page.locator("#title").inner_text())
                                self.assertLessEqual(page.evaluate(sideways), 1, "the page can be moved sideways")
                                broken = page.evaluate(
                                    """async () => {
                                        const all = [...document.images].filter(i => i.getAttribute('src'));
                                        // Covers are loading="lazy": ask for them now, or a busy machine reports "not started" as broken.
                                        all.forEach(i => { i.loading = 'eager'; });
                                        await Promise.all(all.map(i => i.complete ? 0 : new Promise(done => {
                                            i.addEventListener('load', done, { once: true });
                                            i.addEventListener('error', done, { once: true });
                                            setTimeout(done, 15000);
                                        })));
                                        return all.filter(i => i.naturalWidth === 0).map(i => i.src);
                                    }"""
                                )
                                self.assertEqual(broken, [])

                    # 1b. The demo: every control does what it says and nothing is drawn over the text
                    apart = """() => {
                        const box = id => document.getElementById(id).getBoundingClientRect();
                        return box('facts').top - box('panel').bottom;
                    }"""
                    page.goto(f"{address}?lang=en", wait_until="networkidle")
                    for device, label in (("pc", "Continue"), ("deck", "Play")):
                        button = page.locator(f'[data-device="{device}"]')
                        button.click(timeout=3000)
                        self.assertEqual(button.get_attribute("aria-pressed"), "true")
                        self.assertEqual(page.locator("#playLabel").inner_text().casefold(), label.casefold())
                    covers = page.locator("#covers button")
                    self.assertEqual(covers.count(), page.evaluate("() => DEMO.length"))
                    for index in (3, 4, 1):   # portraits, a long row of counters, a long description
                        covers.nth(index).click(timeout=3000)
                        page.wait_for_timeout(250)
                        self.assertEqual(page.locator("#gameName").inner_text(), covers.nth(index).get_attribute("aria-label"))
                        self.assertGreaterEqual(page.evaluate(apart), 0, "the facts stand in the text")
                    # Three levels for all games, and a switch for every line of this one
                    page.goto(f"{address}?lang=en&game=1145350", wait_until="networkidle")
                    lines = page.locator("#switches button")
                    on = page.locator('#switches button[aria-pressed="true"]')
                    seen = []
                    for level in ("few", "main", "all"):
                        page.locator(f'[data-level="{level}"]').click(timeout=3000)
                        page.wait_for_timeout(250)
                        self.assertEqual(page.locator('[data-level][aria-pressed="true"]').get_attribute("data-level"), level)
                        seen.append((on.count(), page.locator("#facts > *").count()))
                    self.assertTrue(seen[0][0] < seen[1][0] < seen[2][0] == lines.count(), seen)
                    self.assertTrue(seen[0][1] < seen[1][1] < seen[2][1], seen)
                    for _ in range(2):   # off and on again
                        before = (on.count(), page.locator("#facts > *").count())
                        lines.last.click(timeout=3000)
                        page.wait_for_timeout(250)
                        self.assertEqual(abs(on.count() - before[0]), 1)
                        self.assertNotEqual(page.locator("#facts > *").count(), before[1])
                    page.locator('[data-view="stock"]').click(timeout=3000)
                    self.assertFalse(page.locator("#card").is_visible())
                    page.locator('[data-view="card"]').click(timeout=3000)
                    self.assertTrue(page.locator("#card").is_visible())
                    self.assertFalse(page.locator("#pause").is_visible(), "this game has a picture and no video")
                    page.locator('.cover[data-game="2322010"]').click(timeout=3000)
                    page.locator("#spoilerReveal").click(timeout=3000)
                    page.locator("#pause").click(timeout=3000)
                    self.assertEqual(page.locator("#pause").get_attribute("aria-pressed"), "true")
                    page.locator("#expand").click(timeout=3000)
                    self.assertTrue(page.evaluate("() => document.getElementById('big').open"))
                    page.keyboard.press("Escape")
                    page.locator("#deviceMount #device").wait_for(state="visible", timeout=3000)

                    # 1c. The table of games; what is typed never becomes markup
                    rows = page.locator("#catalog > li")
                    self.assertLess(rows.count(), page.evaluate("() => CATALOG.length"))
                    page.locator("#search").fill("silent")
                    self.assertEqual(rows.locator("h3").all_inner_texts(), ["SILENT HILL 2", "SILENT HILL f"])
                    page.locator("#search").fill('<img src=x onerror="window.__xss=1">')
                    self.assertIsNone(page.evaluate("() => window.__xss ?? null"))
                    self.assertTrue(page.locator("#catalogEmpty").is_visible())
                    page.locator("#search").fill("")
                    page.locator("#catalogMore").click(timeout=3000)
                    self.assertEqual(rows.count(), page.evaluate("() => CATALOG.length"))
                    page.locator('[data-lang="uk"]').click(timeout=3000)
                    self.assertEqual(page.evaluate("() => document.documentElement.lang"), "uk")
                    page.set_viewport_size({"width": 3840, "height": 2160})
                    page.goto(f"{address}?lang=en", wait_until="networkidle")
                    self.assertLessEqual(page.evaluate(sideways), 1)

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
                    #    UpdateRow, disabled controls (R6-Bug 4), ArtPicker password input (R6-Bug 3)
                    pc_page = context.new_page()
                    pc_page.set_viewport_size({"width": 1280, "height": 800})
                    pc_page.set_content(
                        f"""<!doctype html><html><head><style>{pc_settings_css}\n{art_picker_css}</style></head>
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
                                <div id="uRow" class="cps-row"><div class="cps-label"><small>0.1.7</small></div>
                                  <div id="uCtrl" class="cps-btn" role="button">Install update · 0.2.0</div>
                                  <div id="uDis" class="cps-btn" role="button" aria-disabled="true">Disabled</div>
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
                            const uRow = document.getElementById('uRow');
                            return {
                                twOutline: tws.outlineStyle + ' ' + tws.outlineWidth,
                                taBg: tas.backgroundColor,
                                iwOutline: iws.outlineStyle + ' ' + iws.outlineWidth,
                                inBg: ins.backgroundColor,
                                uFits: uRow.scrollWidth <= uRow.clientWidth && document.querySelector('.cps').getBoundingClientRect().width === 1040,
                            };
                        }"""
                    )
                    self.assertEqual(gp["twOutline"], "solid 2px")
                    self.assertEqual(gp["taBg"], "rgba(255, 255, 255, 0.14)")
                    self.assertEqual(gp["iwOutline"], "solid 2px")
                    self.assertEqual(gp["inBg"], "rgba(255, 255, 255, 0.14)")
                    self.assertTrue(gp["uFits"], "the settings must not be wider than their dialog")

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
