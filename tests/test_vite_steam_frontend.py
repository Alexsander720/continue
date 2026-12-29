"""Vite-based Steam (12.2026, Decky Loader 4): no module registry. Shared frontend must work without it."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "plugin/dist/index.js").read_text(encoding="utf-8")


def run_node(tmp_path, body):
    script = tmp_path / "case.cjs"
    script.write_text(body, encoding="utf-8")
    result = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node is required")
def test_startup_movie_uses_client_settings_message(tmp_path):
    block = SOURCE[SOURCE.index('const NO_MOVIE = '):SOURCE.index("function StartupMovieToggle(")]
    run_node(tmp_path, """
const assert = require('node:assert/strict');
const log = () => {}, t = (k, fb) => fb || k, calls = [], sent = [];
let push, saved = {startup_movie_prev: {id: '18446744073709551615', path: 'C:/ролик.webm', shuffle: true}};
const call = async (name, ...args) => {
  calls.push([name, ...args]);
  if (name === 'set_setting') { saved = {...saved, [args[0]]: args[1]}; return saved; }
  if (name === 'ensure_blank_movie') return true;
  return saved;
};
const window = {SteamClient: {Settings: {
  RegisterForSettingsArrayChanges: f => { push = f; return {unregister() { push = null; }}; },
  SetSetting: async text => { sent.push(Uint8Array.from(atob(text), c => c.charCodeAt(0))); }}}};
""" + block + """
(async () => {
  assert.equal(startupMovieOn(), true);
  await assert.rejects(setStartupMovie(false), /not loaded/);
  assert.equal(sent.length, 0);
  // fixed32, fixed64 and unknown fields in the real message must be skipped; the big id keeps all digits.
  const id = Uint8Array.from(atob(writeMovieSetting('startup_movie_id', '18446744073709551615')), c => c.charCodeAt(0));
  const path = Uint8Array.from(atob(writeMovieSetting('startup_movie_local_path', 'C:/ролик.webm')), c => c.charCodeAt(0));
  push(Uint8Array.from([13, 1, 2, 3, 4, 17, 1, 2, 3, 4, 5, 6, 7, 8, 26, 2, 9, 9, ...id, ...path]).buffer);
  const now = () => steamSettingsApi().store.m_ClientSettings;
  assert.deepEqual(now(), {startup_movie_id: '18446744073709551615', startup_movie_local_path: 'C:/ролик.webm'});
  // field 16001 (length-delimited) = tag 128010 = 8a e8 07
  assert.deepEqual([...path.slice(0, 3)], [0x8a, 0xe8, 0x07]);
  assert.equal(await setStartupMovie(false), false);
  assert.deepEqual(calls[0], ['set_setting', 'startup_movie_prev', {id: '18446744073709551615', path: 'C:/ролик.webm', shuffle: false}]);
  const echoed = sent.reduce((all, bytes) => readMovieSettings(bytes, all), {});
  assert.deepEqual(echoed, {startup_movie_shuffle: false, startup_movie_id: '0', startup_movie_local_path: NO_MOVIE});
  assert.equal(await setStartupMovie(true), true);
  assert.equal(now().startup_movie_local_path, 'C:/ролик.webm');
  push(Uint8Array.from([255]).buffer);   // a damaged message changes nothing
  assert.equal(now().startup_movie_shuffle, false);
  steamSettingsApi().stop(); assert.equal(push, null);
})().catch(e => { console.error(e); process.exit(1); });
""")


def test_launch_notice_hides_only_the_two_notices():
    playwright = pytest.importorskip("playwright.sync_api")
    block = SOURCE[SOURCE.index("function launchNoticeCss("):SOURCE.index("function ensureLaunchNoticeHidden(")]
    overlay = """<div style="--controls-overview-height: 0px"><div id="logo">logo</div>%s
<div class="x Panel Focusable" id="focus"><div id="line">-</div>%s<div id="status">Starting<button id="skip">Skip</button></div></div></div>"""
    layout, notice = '<div id="layout">This game will use</div>', '<div id="res">Maximum resolution</div>'
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            for one in (layout, ""):
                for two in (notice, ""):
                    page = browser.new_page()
                    page.set_content(overlay % (one, two))
                    css = page.evaluate("() => {" + block + "; return launchNoticeCss();}")
                    page.add_style_tag(content=css)
                    shown = page.evaluate("() => [...document.querySelectorAll('[id]')].filter(n => n.getClientRects().length).map(n => n.id)")
                    assert shown == ["logo", "focus", "line", "status", "skip"]
                    page.close()
        finally:
            browser.close()


def test_no_unguarded_module_registry_use():
    for name in ("plugin/dist/index.js", "pc/bp_suffix.js", "pc/bp_public_controls.js", "pc/bp_public_settings.js"):
        source = (ROOT / name).read_text(encoding="utf-8")
        assert source.count("webpackChunksteamui.push") == source.count("if (!window.webpackChunksteamui) return"), name
