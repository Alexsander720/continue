"""Steam clients built with Vite: no webpack registry, class names recovered from steamui files."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pc'))
import gamehub_bp  # noqa: E402
import steam_vite  # noqa: E402

NODE = shutil.which('node')


def steamui(tmp_path, stamp='1', chunk=''):
    ui = tmp_path / 'steamui'
    ui.mkdir(exist_ok=True)
    (ui / 'index.html').write_text('<script>CLSTAMP="%s"</script>' % stamp, encoding='utf-8')
    (ui / 'chunk~a.js').write_text(chunk, encoding='utf-8')
    return ui


HEADER = ('var aa=`topcapsule01-`,bb=`titleimage01-`;var x={TopCapsule:()=>aa,TitleImageContainer:()=>bb};'
          'var y={TopCapsule:aa,TitleImageContainer:bb};f(`#AppDetails_SectionTitle_PlayTime`);')


def test_unknown_layout_is_reported_without_guessing(tmp_path):
    result = steam_vite.extract(steamui(tmp_path, chunk=HEADER))
    assert result['ok'] is False
    assert result['appDetailsHeaderClasses'] == {'TopCapsule': 'topcapsule01-', 'TitleImageContainer': 'titleimage01-'}
    assert not any(result['playSectionClasses'].values())


def test_missing_steamui_is_not_an_error(tmp_path):
    assert steam_vite.extract(tmp_path / 'absent') == {'clstamp': '', 'ok': False}


def test_cache_is_reused_only_for_the_same_steam_build(tmp_path):
    cache = tmp_path / 'cache.json'
    good = {'clstamp': '7', 'ok': True, 'schema': steam_vite.SCHEMA, 'marker': 1}
    cache.write_text(json.dumps(good), encoding='utf-8')
    assert steam_vite.extract(steamui(tmp_path, '7'), cache) == good
    assert steam_vite.extract(steamui(tmp_path, '8'), cache)['ok'] is False
    cache.write_text(json.dumps({**good, 'schema': steam_vite.SCHEMA - 1}), encoding='utf-8')
    assert 'marker' not in steam_vite.extract(steamui(tmp_path, '7'), cache)


class FakeSession:
    context_revision = 0

    def __init__(self, pending=True, boots=True):
        self.pending, self.boots, self.installed, self.calls = pending, boots, None, []

    def evaluate(self, expression, timeout=30):
        self.calls.append(expression)
        if expression == steam_vite.PENDING_JS:
            return self.pending
        if '__continueVite = {' in expression:
            self.pending = not self.boots
            return self.boots
        if expression == 'window.__ghPC && window.__ghPC.ver':
            return self.installed
        if expression == 'READY':
            return not self.pending
        if expression == 'BUNDLE':
            self.installed = 'v1'
        return None


class FakeConfig:
    def __init__(self, tmp_path):
        self.steam, self.data = tmp_path, tmp_path


def test_injection_collects_modules_first_and_backs_off_when_they_are_unknown(tmp_path):
    steamui(tmp_path)
    prepare = gamehub_bp.ViteModules(FakeConfig(tmp_path))
    session = FakeSession()
    assert gamehub_bp.InjectionRetry().tick(session, 'BUNDLE', 'v1', 'READY', now=0, prepare=prepare) is True

    broken, retry = FakeSession(boots=False), gamehub_bp.InjectionRetry()
    assert retry.tick(broken, 'BUNDLE', 'v1', 'READY', now=0, prepare=prepare) is False
    assert 'BUNDLE' not in broken.calls and retry.failures == 1
    before = len(broken.calls)
    assert retry.tick(broken, 'BUNDLE', 'v1', 'READY', now=1, prepare=prepare) is False
    assert len(broken.calls) == before


def test_webpack_clients_never_read_steamui(tmp_path):
    session = FakeSession(pending=False)
    prepare = gamehub_bp.ViteModules(FakeConfig(tmp_path / 'absent'))
    assert prepare(session) is True and prepare.classes is None and session.calls == [steam_vite.PENDING_JS]


@pytest.mark.skipif(not NODE, reason='node is required')
@pytest.mark.parametrize('ready', [True, False])
def test_prelude_uses_collected_modules(tmp_path, ready):
    prelude = (ROOT / 'pc/bp_prelude.js').read_text(encoding='utf-8')
    script = tmp_path / 'vite.cjs'
    script.write_text('''
const window = globalThis; const React = {}, JSX = {}, Focusable = () => {};
if (%s) window.__continueVite = {ready: true, React, JSX, Focusable, classes: {
  playSectionClasses: {MenuButton: 'm', GameStatsSection: 's', PlayBarDetailLabel: 'd'},
  desktopOverviewClasses: {ColumnContainer: 'c'}}};
%s
if (window.SP_REACT !== React || window.SP_JSX !== JSX || window.DFL.Focusable !== Focusable) process.exit(2);
if (window.DFL.playSectionClasses.MenuButton !== 'm' || Object.keys(window.DFL.footerClasses).length) process.exit(3);
if (__ghBoot.cls(m => m.ColumnContainer).ColumnContainer !== 'c' || Object.keys(__ghBoot.cls(m => m.Nope)).length) process.exit(4);
''' % (json.dumps(ready), prelude), encoding='utf-8')
    result = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=30)
    assert (result.returncode == 0) is ready, result.stderr
