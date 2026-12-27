"""Steam clients built with Vite: no webpack registry, class names recovered from steamui files."""
import json
import os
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


@pytest.mark.parametrize('quote', ['"', "'", '`'])
@pytest.mark.parametrize('identifier', ['aa', 'longHeaderClassIdentifier'])
def test_header_resolves_bounded_css_literals(tmp_path, quote, identifier):
    source = HEADER.replace('aa', identifier).replace('`topcapsule01-`', quote + 'topcapsule01-' + quote)
    result = steam_vite.extract(steamui(tmp_path, chunk=source))
    assert result['appDetailsHeaderClasses']['TopCapsule'] == 'topcapsule01-'


@pytest.mark.parametrize('expression', ['unknown', 'makeClass()', '`interpolated${x}-`', '"bad class"',
                                        '"topcapsule01-" + dynamic', '"' + 'a' * 100 + '-"'])
def test_header_never_leaks_unresolved_identifier(tmp_path, expression):
    source = HEADER.replace('`topcapsule01-`', expression)
    result = steam_vite.extract(steamui(tmp_path, chunk=source))
    assert result['appDetailsHeaderClasses'].get('TopCapsule', '') == ''
    assert result['ok'] is False
    assert 'TopCapsule' in steam_vite.missing(result)


# Shortened from a real Vite bundle; only the class hashes are made up.
SHELF = ('var S1=`shelfhash001-`,Q1=`otherhash001-`;x=(0,Y.jsx)(`div`,{className:U(z,Q1),...q,children:1});return(0,Y.jsx)(`div`,'
         '{className:U(e,S1),...r,children:(0,Y.jsx)(So,{children:(0,Y.jsx)(sS,{className:void 0,name:A(`#LibraryHome_NewUpdates`)})})})')
COLUMNS = ('return(0,Y.jsxs)(`div`,{className:`columnhash01-`,children:[(0,Y.jsxs)(`div`,{className:U(`spotlight001-`,UM.rightPanelWidth>=1228'
           '&&`widehash0001-`),children:[]}),(0,Y.jsxs)(`div`,{className:`rightcol0001-`,children:[n.has(`controller`)&&1]}),'
           '(0,Y.jsxs)(`div`,{className:`leftcol00001-`,children:[n.has(`nonsteam`)&&1]})]})')


def test_desktop_names_come_from_the_code_next_to_the_anchor():
    names = steam_vite._desktop(SHELF + ';' + COLUMNS, steam_vite._build_vmap(SHELF))
    assert names == {'home': {'UpdatesContainer': 'shelfhash001-'},
                     'ov': {'ColumnContainer': 'columnhash01-', 'Spotlights': 'spotlight001-',
                            'RightColumn': 'rightcol0001-', 'LeftColumn': 'leftcol00001-'}}


def test_desktop_rule_that_no_longer_fits_leaves_the_name_out():
    moved = SHELF.replace('className:U(e,S1),...r', 'className:U(e),...r').replace('className:U(z,Q1),...q', 'className:U(z),...q')
    assert steam_vite._desktop(moved, steam_vite._build_vmap(moved)) == {}
    # A variable whose value is unknown is not a class name either.
    assert steam_vite._desktop(SHELF, {}) == {}


# The page below the hero in Big Picture and its row with Play; an update may move them, their readable props stay.
BIG_PICTURE = ('var P1=`pagehash0001-`,R1=`rowhash00001-`,B1=`btnshash0001-`;function N(e){return(0,Y.jsxs)(B,{className:P1,children:['
               '(0,Y.jsx)(V,{...e,onNav:f,ref:a}),(0,Y.jsx)(I,{...e,onFocus:f})]})}'
               'var M=q.forwardRef(function(e,t){return(0,Y.jsxs)(B,{children:[(0,Y.jsx)(n,{overview:e.overview,details:e.details,onSeek:void 0,statusPanelType:1}),'
               '(0,Y.jsxs)(B,{className:B1,children:[(0,Y.jsx)(k,{overview:e.overview,details:e.details}),(0,Y.jsx)(E,{...e})]})]})});'
               'V=q.forwardRef(function(e,t){let{onNav:n,...r}=e;return(0,Y.jsxs)(B,{className:R1,onFocusWithin:e=>e&&n(),children:[]})});')


def test_big_picture_layers_are_found_by_their_props(tmp_path):
    found = steam_vite.extract(steamui(tmp_path, chunk=HEADER + BIG_PICTURE))
    assert found['basicAppDetailsSectionStylerClasses'] == {'AppDetailsRoot': 'pagehash0001-', 'PlaySection': 'rowhash00001-', 'AppButtons': 'btnshash0001-'}
    lost = steam_vite.extract(steamui(tmp_path, '2', HEADER + BIG_PICTURE.replace('onNav', 'onGo')))
    assert not {'AppDetailsRoot', 'PlaySection'} & set(lost['basicAppDetailsSectionStylerClasses'])
    assert {'AppDetailsRoot', 'PlaySection'} <= set(steam_vite.missing(lost))   # and the log says so


@pytest.mark.skipif(not os.environ.get('CONTINUE_LIVE_STEAM'), reason='set CONTINUE_LIVE_STEAM to the steamui folder of a Vite client')
def test_installed_client_gives_up_every_name():
    result = steam_vite.extract(Path(os.environ['CONTINUE_LIVE_STEAM']))
    assert result['ok'] is True
    found = {(group, key) for group, keys in result['desktop'].items() for key in keys}
    found |= {('play', key) for key in result['playSectionClasses']}
    wanted = {(group, key) for group, _, _, _, _, keys in steam_vite._DESKTOP for key in keys.split()}
    assert sorted(wanted - found) == []


def every_name():
    """What extract() returns when nothing is lost: the names of the group "play" sit in playSectionClasses."""
    classes = {group: dict.fromkeys(keys.split(), 'x') for group, keys in steam_vite._EXPECTED.items()}
    desktop = {}
    for group, *_, keys in steam_vite._DESKTOP:
        desktop.setdefault(group, {}).update(dict.fromkeys(keys.split(), 'x'))
    classes['playSectionClasses'].update(desktop.pop('play'))
    return {**classes, 'desktop': desktop}


def test_the_log_names_exactly_what_a_steam_update_moved():
    assert steam_vite.missing(every_name()) == []
    lost = every_name()
    lost['appDetailsHeaderClasses'] = {}
    del lost['playSectionClasses']['StickyHeader']
    del lost['desktop']['ov']['RightColumn']
    assert sorted(steam_vite.missing(lost)) == ['TopCapsule', 'ov.RightColumn', 'play.StickyHeader']
    everything = steam_vite.missing({'ok': False})
    assert len(everything) == len(set(everything)) == len(steam_vite.missing({}))
    assert {'TopCapsule', 'home.UpdatesContainer', 'play.StickyHeader'} <= set(everything)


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


def test_failed_extraction_retries_same_stamp_after_backoff(tmp_path, monkeypatch):
    steamui(tmp_path)
    now = [100.0]
    monkeypatch.setattr(gamehub_bp.time, 'monotonic', lambda: now[0])
    calls = []
    def extract(*args):
        calls.append(args)
        return {'clstamp': '1', 'ok': len(calls) > 1}
    monkeypatch.setattr(steam_vite, 'extract', extract)
    monkeypatch.setattr(steam_vite, 'missing', lambda row: [] if row['ok'] else ['fixture'])
    monkeypatch.setattr(steam_vite, 'boot_js', lambda row: 'boot')
    class Session:
        def evaluate(self, expression, **kwargs):
            return True
    prepare = gamehub_bp.ViteModules(FakeConfig(tmp_path))
    prepare(Session())
    prepare(Session())
    assert len(calls) == 1
    now[0] += 61
    prepare(Session())
    assert len(calls) == 2
    now[0] += 61
    prepare(Session())
    assert len(calls) == 2


@pytest.mark.skipif(not NODE, reason='node is required')
@pytest.mark.parametrize('ready', [True, False])
def test_prelude_uses_collected_modules(tmp_path, ready):
    prelude = (ROOT / 'pc/bp_prelude.js').read_text(encoding='utf-8')
    script = tmp_path / 'vite.cjs'
    script.write_text('''
const window = globalThis; const React = {}, JSX = {}, Focusable = () => {};
if (%s) window.__continueVite = {ready: true, React, JSX, Focusable, classes: {
  playSectionClasses: {MenuButton: 'm', GameStatsSection: 's', PlayBarDetailLabel: 'd'},
  desktop: {ov: {ColumnContainer: 'c'}}, footerClasses: {}, appDetailsClasses: {HeaderLoaded: 'h'}}};
%s
if (window.SP_REACT !== React || window.SP_JSX !== JSX || window.DFL.Focusable !== Focusable) process.exit(2);
if (window.DFL.playSectionClasses.MenuButton !== 'm' || Object.keys(window.DFL.footerClasses).length) process.exit(3);
if (__ghBoot.cls(m => m.HeaderLoaded).HeaderLoaded !== 'h' || Object.keys(__ghBoot.cls(m => m.Nope)).length) process.exit(4);
''' % (json.dumps(ready), prelude), encoding='utf-8')
    result = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=30)
    assert (result.returncode == 0) is ready, result.stderr
