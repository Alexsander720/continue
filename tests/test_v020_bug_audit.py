"""Synthetic, offline regressions for the v0.2.0 audit."""
import ast
import asyncio
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys
import shutil
import threading
import types
import zipfile
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from unittest.mock import AsyncMock, Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))
import community_readers as community
import resume_notes
import steam_local_facts as steam
import tekken_wavu as wavu


def load_file(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def community_env(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    (data / 'community_readers').mkdir(parents=True)
    roots = [tmp_path / 'first', tmp_path / 'second']
    for root in roots:
        root.mkdir()
    monkeypatch.setattr(community, '_roots', lambda *args: roots)
    spec = {'version': 1, 'format': 'json', 'root': 'documents', 'path': 'save.json',
            'facts': [{'id': 'level', 'label': 'Level', 'path': 'player.level'}]}
    return data, roots, spec


def test_community_definition_and_save_bom(community_env):
    data, roots, spec = community_env
    (data / 'community_readers/999999.json').write_text(json.dumps(spec), encoding='utf-8-sig')
    (roots[0] / 'save.json').write_text('{"player":{"level":7}}', encoding='utf-8-sig')
    assert community.read(999999, data)['facts'][0]['value'] == '7'


def test_community_malformed_ini_does_not_stop_root_fallback(community_env):
    data, roots, spec = community_env
    spec['format'] = 'ini'
    (data / 'community_readers/999999.json').write_text(json.dumps(spec), encoding='utf-8')
    (roots[0] / 'save.json').write_text('[player]\nlevel=1\nlevel=2', encoding='utf-8')
    (roots[1] / 'save.json').write_text('[player]\nlevel=7', encoding='utf-8')
    assert community.read(999999, data)['facts'][0]['value'] == '7'


def test_community_windows_roots_respect_redirected_profile(tmp_path, monkeypatch):
    monkeypatch.setenv('USERPROFILE', str(tmp_path / 'profile'))
    monkeypatch.setenv('APPDATA', str(tmp_path / 'roaming'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    monkeypatch.setattr(community._common, 'documents_dirs', lambda: [tmp_path / 'docs'])
    monkeypatch.setattr(community._common, 'deck_home', lambda: tmp_path / 'wrong')
    monkeypatch.setattr(community, '_libraries', lambda: [])
    # Test Windows path selection without changing pathlib's host platform.
    monkeypatch.setattr(community, 'os', types.SimpleNamespace(name='nt', environ=os.environ))
    for kind, expected in [('documents', 'docs'), ('appdata', 'roaming'),
                           ('localappdata', 'local'), ('saved_games', 'profile/Saved Games')]:
        assert tmp_path / expected in community._roots('999999', kind)


@pytest.mark.parametrize('pattern,text', [('a*(a+)', 'aaa'), ('(a+)a*', 'aaa'),
                                         ('x(.*)y', 'xayby'), ('(a?)a', 'aa'),
                                         ('(a*)a', 'aaa'), ('(a*b*)a', 'aabba')])
def test_community_regex_preserves_greedy_capture_priority(pattern, text):
    expected = re.search(pattern, text)
    assert community._regex(pattern, text) == (expected.group(1) if expected else None)


def test_all_authored_i18n_has_key_parity_and_no_untranslated_values():
    import ui_i18n
    def flatten(value, prefix=''):
        if isinstance(value, dict):
            return {key: text for child, item in value.items()
                    for key, text in flatten(item, prefix + '.' + child).items()}
        return {prefix: value}
    baseline = None
    for code in ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'):
        data = flatten(json.loads((ROOT / 'i18n' / (code + '.json')).read_text(encoding='utf-8')))
        if baseline is None:
            baseline = set(data)
        assert set(data) == baseline
        assert set(ui_i18n.I18N[code]) == set(ui_i18n.I18N['en'])
        raw = json.loads((ROOT / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
        for filename, table in [('plugin/dist/index.js', 'I18N'), ('pc/bp_public_settings.js', 'PC_SETTINGS_TEXT')]:
            source = (ROOT / filename).read_text(encoding='utf-8')
            match = re.search(r'Object.assign\(' + table + r'\["' + code + r'"\], (\{"tekken_wavu_title":[^\n]+\})\);', source)
            assert json.loads(match[1]) == raw['ui']
        labels = json.loads((ROOT / 'plugin/py_modules/ddsaves/data/_labels.json').read_text(encoding='utf-8'))
        for key, text in raw['facts']['tekken_8'].items():
            assert labels['labels'][key][code] == text
            assert '?' not in text
        assert all('?' not in value for value in raw['ui'].values())
        for text in [*data.values(), *ui_i18n.I18N[code].values()]:
            assert str(text).strip() and not re.search(r'\b(?:TODO|FIXME|TRANSLATE)\b|\?{3,}', str(text))
            if code not in ('ru', 'uk'):
                assert not re.search('[\u0400-\u052f]', str(text))


@pytest.fixture
def audit_backend(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, 'decky', types.SimpleNamespace(
        DECKY_PLUGIN_RUNTIME_DIR=str(tmp_path), logger=types.SimpleNamespace(warning=lambda *a: None)))
    monkeypatch.setitem(sys.modules, 'hltb', types.SimpleNamespace(HLTB=type('HLTB', (), {})))
    main = load_file('audit_main', 'plugin/main.py')
    plugin = main.Plugin()
    plugin._is_standalone = lambda: False
    plugin._hub_index = lambda: {}
    plugin._apply_icons = lambda *a: None
    plugin._adult_game = lambda appid, settings: appid in settings.get('sfw_hidden_appids', [])
    plugin._resume_notes = types.SimpleNamespace(get_entry=lambda _: {'note': '', 'controls': ''})
    return main, plugin


def test_sfw_toggle_during_card_read_does_not_return_hidden_content(audit_backend):
    _, plugin = audit_backend
    settings = {'universal_steam_facts': False}
    plugin.get_settings = AsyncMock(side_effect=lambda: dict(settings))
    async def read(*_):
        settings.update(sfw_mode=True, sfw_hidden_appids=[42])
        return {'save': {'place': 'Hidden place'}, 'facts': []}
    plugin._read_card_save = read
    card = asyncio.run(plugin.get_card(42))
    assert card.get('sfw_hidden') is True and card['facts'] == [] and card['block'] is None


@pytest.mark.parametrize('settings', [{'sfw_mode': True, 'sfw_hidden_appids': [42]},
                                     {'universal_steam_facts': False}])
def test_universal_facts_rpc_obeys_settings(audit_backend, monkeypatch, settings):
    main, plugin = audit_backend
    plugin.get_settings = AsyncMock(return_value=settings)
    reader = Mock(return_value={'playtime_minutes': 5})
    monkeypatch.setattr(main.steam_local_facts, 'get_facts', reader)
    assert asyncio.run(plugin.get_universal_facts(42)) == {}
    reader.assert_not_called()


def test_screenshot_toggle_during_read_discards_preview(audit_backend, monkeypatch):
    main, plugin = audit_backend
    plugin.get_settings = AsyncMock(side_effect=[{}, {'universal_screenshot': False}])
    monkeypatch.setattr(main.steam_local_facts, 'read_latest_screenshot_preview',
                        lambda *_, **__: {'ok': True, 'data_url': 'synthetic preview'})
    assert asyncio.run(plugin.get_universal_screenshot(42)) == {'ok': False, 'error': 'disabled'}


def test_wavu_does_not_start_jobs_after_unload(audit_backend, monkeypatch):
    main, plugin = audit_backend
    build = Mock(return_value=None)
    monkeypatch.setattr(main.tekken_wavu, 'build_tekken_card', build)
    async def scenario():
        await plugin._unload()
        await plugin._tekken_card({'tekken_wavu_enabled': True, 'tekken_id': 'TEST1234ABCD'})
    asyncio.run(scenario())
    build.assert_not_called()


def test_pc_rpc_exposes_shared_note_and_screenshot_methods():
    tree = ast.parse((ROOT / 'pc/gamehub_bp.py').read_text(encoding='utf-8'))
    backend = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Backend')
    public = next(n.value for n in backend.body if isinstance(n, ast.Assign)
                  and any(getattr(t, 'id', '') == 'PUBLIC' for t in n.targets))
    assert {'get_resume_entry', 'get_universal_screenshot'} <= ast.literal_eval(public)
    server = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_serve_locked')
    assignment = next(n for n in ast.walk(server) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Attribute) and t.attr == 'screenshot_provider' for t in n.targets))
    provider = eval(compile(ast.Expression(assignment.value), '<shipped provider>', 'eval'),
                    {'backend': types.SimpleNamespace(call=lambda *a, **k: {'ok': False, 'error': 'disabled'}),
                     '_slf': types.SimpleNamespace(read_latest_screenshot_preview=lambda _: {'ok': True})})
    assert provider(42) == {'ok': False, 'error': 'disabled'}


def test_bundle_injected_home_never_scans_actual_appdata(tmp_path, monkeypatch):
    import save_request_bundle as bundle
    monkeypatch.setenv('USERPROFILE', str(tmp_path / 'actual'))
    monkeypatch.setenv('APPDATA', str(tmp_path / 'actual/roaming'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'actual/local'))
    assert all(not path.is_relative_to(tmp_path / 'actual')
               for path in bundle._profile_roots(tmp_path / 'injected'))


def test_bundle_actual_home_honors_redirected_desktop(tmp_path, monkeypatch):
    import save_request_bundle as bundle
    home = tmp_path / 'profile'
    home.mkdir()
    desktop = tmp_path / 'redirected-desktop'
    desktop.mkdir()
    monkeypatch.setattr(Path, 'home', lambda: home)
    monkeypatch.setattr(bundle, 'is_windows', lambda: True)
    monkeypatch.setitem(sys.modules, 'tester_report', types.SimpleNamespace(windows_known_folder=lambda _: desktop))
    assert bundle._default_out(home) == desktop


@pytest.mark.parametrize('body', [[], None, 7, {'note': []}, {'note': 'Text', 'controls': {}}])
def test_pc_note_endpoint_rejects_invalid_json_types(body):
    module = load_file('audit_pc_http', 'pc/gamehub_bp.py')
    encoded = json.dumps(body).encode()
    handler = types.SimpleNamespace(path='/api/note/42', headers={'Content-Length': str(len(encoded))},
                                    rfile=io.BytesIO(encoded), server=types.SimpleNamespace(notes=Mock()),
                                    _card_layout_request=lambda **_: False,
                                    send_error=Mock(), send_response=Mock())
    module.MediaHandler.do_POST(handler)
    handler.send_error.assert_called_once_with(400)
    handler.server.notes.set_entry.assert_not_called()


def test_note_writes_through_two_instances_do_not_lose_other_games(tmp_path, monkeypatch):
    first = resume_notes.ResumeNotes(tmp_path / 'notes.json')
    second = resume_notes.ResumeNotes(tmp_path / 'notes.json')
    loaded, release, started = threading.Event(), threading.Event(), threading.Event()
    original = first._load
    def slow_load():
        data = original()
        loaded.set()
        assert release.wait(3)
        return data
    monkeypatch.setattr(first, '_load', slow_load)
    def second_write():
        started.set()
        second.set('43', 'Second')
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(first.set, '42', 'First')
        assert loaded.wait(3)
        b = pool.submit(second_write)
        assert started.wait(3)
        try:
            b.result(timeout=0.1)
        except TimeoutError:
            pass  # Correctly serialized behind the first read-modify-write.
        finally:
            release.set()
        a.result(timeout=3)
        b.result(timeout=3)
    assert second.get('42') == 'First'
    assert second.get('43') == 'Second'


@pytest.mark.parametrize('builder,prefix', [('build_deck_zip', 'Continue/'), ('build_pc_zip', 'Continue/plugin/')])
def test_real_runtime_modules_tables_and_icons_packaged(tmp_path, builder, prefix):
    fixtures = load_file('audit_real_build_fixture', 'tests/test_pc_build.py')
    fixtures.create_fixture(tmp_path)
    plugin = ROOT / 'plugin'
    shutil.copytree(plugin, tmp_path / 'plugin', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    tool = load_file('audit_real_' + builder, 'tools/' + builder + '.py')
    required = ['py_modules/' + name + '.py' for name in ('community_readers', 'sfw', 'tekken_wavu',
                'card_layout', 'resume_notes', 'steam_local_facts', 'save_request_bundle', 'profile_sync', 'lan_sync')]
    manifest = json.loads((ROOT / 'tests/pc/r14_reader_icons.json').read_text(encoding='utf-8'))
    required += ['py_modules/ddsaves/' + row['slug'] + '.py' for row in manifest.values()]
    required += [path.relative_to(plugin).as_posix() for path in (plugin / 'py_modules/ddsaves/data').rglob('*.json')]
    required += [path.relative_to(plugin).as_posix() for path in (plugin / 'assets/game_icons').rglob('*.png')]
    archive, _ = tool.build(tmp_path, '0.2.0')
    with zipfile.ZipFile(archive) as zipped:
        for relative in required:
            assert zipped.read(prefix + relative) == (plugin / relative).read_bytes(), relative
        assert not any('/__pycache__/' in name or name.endswith(('.pyc', '.tmp', '.bak'))
                       for name in zipped.namelist())


@pytest.mark.parametrize('payload', ['[]', 'null', '7', '"note"'])
def test_resume_notes_recovers_nonobject_storage(tmp_path, payload):
    path = tmp_path / 'notes.json'
    path.write_text(payload, encoding='utf-8')
    notes = resume_notes.ResumeNotes(path)
    assert notes.get('42') is None
    assert notes.set_entry('42', 'Continue here', 'Jump') is not None
    assert notes.get('42') == 'Continue here'


@pytest.mark.parametrize('entry', [7, [], {'note': 7, 'controls': ['x']}])
def test_resume_notes_invalid_values_do_not_escape(tmp_path, entry):
    path = tmp_path / 'notes.json'
    path.write_text(json.dumps({'42': entry}), encoding='utf-8')
    notes = resume_notes.ResumeNotes(path)
    assert notes.get('42') is None
    assert notes.get_entry('42')['controls'] == ''


def test_legacy_note_edit_preserves_controls(tmp_path):
    notes = resume_notes.ResumeNotes(tmp_path / 'notes.json')
    notes.set_entry('42', 'Old note', 'Jump: A')
    notes.set('42', 'New note')
    assert notes.get_entry('42')['controls'] == 'Jump: A'
    notes.set('42', '')
    assert notes.get_entry('42')['controls'] == 'Jump: A'


def test_resume_appid_is_canonical_ascii(tmp_path):
    notes = resume_notes.ResumeNotes(tmp_path / 'notes.json')
    notes.set('00042', 'Note')
    assert notes.get(42) == 'Note'
    with pytest.raises(ValueError):
        notes.set('\u0664\u0662', 'Not a Steam ID')


@pytest.mark.parametrize('data', [{'character': 'Jin'}, {'character': 'Jin', 'rating': 'bad'},
                                {'character': 'Jin', 'rating': 1000, 'wins': 9, 'matches': 1}])
def test_wavu_corrupt_cache_refreshes_instead_of_hiding_card(tmp_path, monkeypatch, data):
    fixtures = load_file('audit_wavu_fixtures', 'tests/test_tekken_wavu.py')
    monkeypatch.setattr(wavu.time, 'time', lambda: 10000)
    cache = {fixtures.ID: {'fetched_at': 9999, 'attempted_at': 9999, 'data': data}}
    (tmp_path / 'tekken_wavu_cache.json').write_text(json.dumps(cache), encoding='utf-8')
    calls = []
    def fetch(url, *args, **kwargs):
        calls.append(url)
        return fixtures.replays() if '/api/' in url else fixtures.profile()
    card = wavu.build_tekken_card(1778820, fixtures.SETTINGS, tmp_path, fetcher=fetch)
    assert card is not None
    assert len(calls) == 2
    assert not card['stale']


def test_screenshot_rejects_path_appids_before_discovery(monkeypatch):
    def unexpected():
        pytest.fail('Invalid appid must not trigger filesystem discovery')
    monkeypatch.setattr(steam, '_steam_userdata_dirs', unexpected)
    assert steam.read_latest_screenshot_preview('../../other') == {'ok': False, 'error': 'invalid_appid'}
    assert steam.get_facts('../42') == {}


def test_screenshot_reparse_ancestor_is_rejected(tmp_path, monkeypatch):
    root = tmp_path / 'userdata'
    root.mkdir()
    nested = root / 'junction'
    nested.mkdir()
    original = Path.lstat
    def lstat(path, *args, **kwargs):
        info = original(path, *args, **kwargs)
        return types.SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400) if path == nested else info
    monkeypatch.setattr(Path, 'lstat', lstat)
    assert steam._ancestor_has_symlink(nested / 'shot.png', root)


@pytest.mark.parametrize('builder,prefix', [('build_deck_zip', 'Continue/'), ('build_pc_zip', 'Continue/plugin/')])
def test_packages_exclude_editor_and_temp_junk(tmp_path, builder, prefix):
    fixtures = load_file('audit_build_fixtures', 'tests/test_pc_build.py')
    fixtures.create_fixture(tmp_path)
    for relative in ['py_modules/reader.py.bak', 'py_modules/state.tmp', '.DS_Store', '.pytest_cache/README.md']:
        target = tmp_path / 'plugin' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('synthetic junk', encoding='utf-8')
    tool = load_file('audit_' + builder, 'tools/' + builder + '.py')
    archive, _ = tool.build(tmp_path, '0.2.0')
    with zipfile.ZipFile(archive) as zipped:
        assert not any(name.endswith(('.bak', '.tmp', '.DS_Store')) or '/.pytest_cache/' in name
                       for name in zipped.namelist())


def shipped_readers():
    return sum(1 for p in (ROOT / 'plugin/py_modules/ddsaves').glob('*.py')
               if not p.name.startswith('_') and p.stem != 'gvas')


@pytest.mark.parametrize('name, places', [
    ('README.md', 1), ('README.ru.md', 1), ('README.uk.md', 1), ('docs/SECURITY.md', 1),
    ('docs/quick-install.md', 1), ('docs/quick-install.ru.md', 1), ('docs/quick-install.uk.md', 1),
    ('docs/supported-games.md', 1), ('docs/supported-games.ru.md', 1), ('docs/supported-games.uk.md', 1),
    ('docs/non-steam-and-trophies.md', 1), ('docs/non-steam-and-trophies.ru.md', 1), ('docs/non-steam-and-trophies.uk.md', 1),
    ('pc/bp_public_settings.js', 7), ('site/data.js', 15)])
def test_every_text_gives_the_real_number_of_games(name, places):
    text = (ROOT / name).read_text(encoding='utf-8')
    words = (r'(?:games\b|Spiele\b|juegos\b|jogos\b|款|игр\b|ігор\b|deep |public |shipped |built-in |supported |readers'
             r'|встроенн|поддержив|публичн|читател|ридер|вбудован|підтримув|публічн|читач|рідер)')
    told = re.findall(r'(?<![\w.,#])(\d{2})(?=[ \u00a0]' + words + ')', text)
    history = {'site/data.js': {'22', '24'}}.get(name, ())   # notes about older releases
    told = [n for n in told if n not in history]
    assert told == [str(shipped_readers())] * places, (name, told)


def test_site_catalog_lists_every_reader():
    source = (ROOT / 'site/data.js').read_text(encoding='utf-8')
    catalog = source.split('const CATALOG = [', 1)[1].split('];', 1)[0]
    ids = re.findall(r'id: "(\d+)"', catalog)
    assert len(ids) == len(set(ids)) == shipped_readers()
    for appid in ('588650', '1145360', '1145350', '2379780', '2215430', '2592160', '413150', '504230', '1091500', '1313140', '2947440', '731490', '1850570', '362680'):
        assert appid in ids


@pytest.mark.parametrize('lang', ['', '.ru', '.uk'])
def test_table_of_games_matches_the_readers(lang):
    """Every reader has its row with the right appid and the number of saves its tests really use."""
    import deck_saves
    table = (ROOT / f'docs/supported-games{lang}.md').read_text(encoding='utf-8')
    rows = {appid: (title, int(saves)) for title, appid, saves in re.findall(r'^\| (.+?) \| (\d+) \| .+ \| (\d+) \|$', table, re.M)}
    enhanced = 2149010   # Little Nightmares Enhanced Edition shares the row and the reader of the first game
    assert set(rows) == {str(a) for a in deck_saves.READERS if a != enhanced}
    checked = json.loads((ROOT / 'tests/pc/r14_reader_icons.json').read_text(encoding='utf-8'))
    more = {'2322010': 22, '541570': 2}   # saves these two were compared on outside the shared set
    assert {a: n for a, (_, n) in rows.items()} == {a: more[a] if a in more else checked[a]['stages'] for a in rows}
    readme = (ROOT / f'README{lang}.md').read_text(encoding='utf-8')
    for title, _ in rows.values():
        short = re.sub(r" \(.+\)$| DIRECTOR'S CUT$| Remastered$| Collection$", '', title)
        assert short in readme, (lang, title)


def test_oserror_sanitization_no_path_leak_in_media_and_deck_saves(tmp_path, monkeypatch):
    import deck_saves
    import standalone_media

    secret = tmp_path / "SECRET_PROFILE_DIR" / "private.dat"
    err = PermissionError(13, "Permission denied", str(secret))
    assert "SECRET_PROFILE_DIR" not in standalone_media.MediaManager._safe_error(err)
    assert standalone_media.MediaManager._safe_error(err) == "PermissionError"
    assert "bad input" in standalone_media.MediaManager._safe_error(ValueError("bad input"))

    def _boom(_data_dir):
        raise err

    monkeypatch.setitem(deck_saves.READERS, 999999999, _boom)
    res = deck_saves.read(999999999, str(tmp_path))
    assert res == {"error": "PermissionError"}


def test_backend_get_card_empty_args_raises_value_error(tmp_path):
    bp = load_file("audit_bp_empty_args", "pc/gamehub_bp.py")
    orig_read_json = bp.read_json
    bp.read_json = lambda p: {"channel": "public", "version": "0.1.7"} if Path(p).name == "RELEASE.json" else orig_read_json(p)
    try:
        cfg = bp.Config(ROOT, root=tmp_path)
    finally:
        bp.read_json = orig_read_json
    backend = bp.Backend(cfg)
    try:
        with pytest.raises(ValueError):
            backend.call("get_card", [])
    finally:
        backend.close()


def test_dispatch_and_slay_the_spire_tolerate_oserror_during_scan(tmp_path, monkeypatch):
    from ddsaves import dispatch, slay_the_spire

    # dispatch._folder_slots must skip unreadable dirs instead of crashing
    locked_dir = tmp_path / "locked_dispatch"
    locked_dir.mkdir()
    orig_scandir = dispatch.os.scandir

    def _fail_scandir(p):
        if Path(p) == locked_dir:
            raise PermissionError("access denied")
        return orig_scandir(p)

    monkeypatch.setattr(dispatch.os, "scandir", _fail_scandir)
    assert dispatch._folder_slots(locked_dir) == []

    # slay_the_spire.find() must skip markers whose stat() races with deletion
    sts_dir = tmp_path / "sts_root"
    (sts_dir / "saves").mkdir(parents=True)
    autosave = sts_dir / "saves" / "IRONCLAD.autosave"
    autosave.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(slay_the_spire, "deck_home", lambda: tmp_path / "no_home")
    monkeypatch.setattr(slay_the_spire, "game_dirs", lambda _name: [sts_dir])
    monkeypatch.setattr(slay_the_spire, "proton_user", lambda _aid: [])
    orig_stat = Path.stat

    def _fail_stat(self, *args, **kwargs):
        if self == autosave:
            raise FileNotFoundError("vanished")
        return orig_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", _fail_stat)
    assert slay_the_spire.find() is None
