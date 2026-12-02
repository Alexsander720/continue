"""Synthetic declarative-reader fixtures: no game files or personal saves."""
import json
import os
import sys
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))
import deck_saves
from ddsaves import _common
from reader_sandbox import validate_card


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    data = tmp_path / 'data'
    (data / 'community_readers').mkdir(parents=True)
    monkeypatch.setattr(_common, 'deck_home', lambda: home)
    monkeypatch.setattr(_common, 'steam_libraries', lambda: [home / 'Steam'])
    monkeypatch.setattr(_common, 'steam_roots', lambda: [home / 'Steam'])
    return home, data


def fixture(env, content='{"player":{"level":7},"slots":[{"chapter":"forest"}]}', **changes):
    home, data = env
    spec = {'version': 1, 'format': 'json', 'root': 'documents', 'path': 'Indie/save.json',
            'place': {'path': 'slots.0.chapter', 'map': {'forest': 'Forest'}},
            'facts': [{'id': 'level', 'label': 'Level', 'path': 'player.level', 'prefix': '#', 'suffix': ' XP'}]}
    spec.update(changes)
    save = home / 'Documents/Indie/save.json'
    save.parent.mkdir(parents=True, exist_ok=True)
    save.write_text(content, encoding='utf-8')
    (data / 'community_readers/999999.json').write_text(json.dumps(spec), encoding='utf-8')
    return spec, save


def read(env, appid=999999, **kwargs):
    import community_readers
    return community_readers.read(appid, env[1], **kwargs)


def test_json_card_and_sandbox(env):
    fixture(env)
    card = read(env)
    assert card['place'] == 'Forest'
    assert card['facts'] == [{'id': 'level', 'label': 'Level', 'value': '#7 XP'}]
    assert card['proven'] == []
    assert validate_card(card) == card


@pytest.mark.parametrize('fmt,content,path,value', [
    ('ini', '[player]\nlevel=12\n', 'player.level', '12'),
    ('xml', '<save><player><level>9</level></player></save>', 'save/player/level', '9'),
    ('regex', 'level = 42\n', r'level\s*=\s*(\d+)', '42'),
])
def test_extractors(env, fmt, content, path, value):
    extractor = {'pattern': path} if fmt == 'regex' else {'path': path}
    fixture(env, content, format=fmt, place=None, facts=[dict(id='level', label='Level', **extractor)])
    assert read(env)['facts'][0]['value'] == value


def test_xml_without_etree(env, monkeypatch):
    monkeypatch.setitem(sys.modules, 'xml.etree', None)
    monkeypatch.setitem(sys.modules, 'xml.etree.ElementTree', None)
    fixture(env, '<save><level>5</level></save>', format='xml', place=None,
            facts=[{'id': 'level', 'label': 'Level', 'path': 'save/level'}])
    assert read(env)['facts'][0]['value'] == '5'


@pytest.mark.parametrize('lang', ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn', 'fr'])
def test_localized_labels_and_maps(env, lang, monkeypatch):
    labels = {x: 'Level ' + x for x in ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn']}
    fixture(env, facts=[{'id': 'chapter', 'label': labels, 'path': 'slots.0.chapter',
                         'map': {'forest': {'en': 'Forest', 'ru': 'Forest RU'}}}])
    monkeypatch.setenv('CONTINUE_LANG', lang)
    card = read(env)
    assert card['facts'][0]['label'] == labels.get(lang, labels['en'])
    assert card['facts'][0]['value'] == ('Forest RU' if lang == 'ru' else 'Forest')


@pytest.mark.parametrize('path', ['../secret', '/etc/passwd', 'C:/Windows/win.ini', r'C:\Windows\win.ini',
                                  'Indie/../../secret', 'Indie//save.json', 'Indie/save.json:secret',
                                  'Indie/./save.json', 'Indie/*', 'Indie/save.json.', 'Indie/NUL'])
def test_reject_paths(env, path):
    fixture(env, path=path)
    assert read(env) is None


@pytest.mark.parametrize('appid', [0, -1, 4294967296, True, '../999999', '999999/..', '01', '1.0', 1.5])
def test_invalid_appids(env, appid):
    fixture(env)
    assert read(env, appid) is None


@pytest.mark.parametrize('changes', [{'format': 'python'}, {'root': '/etc'}, {'version': 2}, {'execute': 'anything'},
                                  {'facts': [{'id': 'x', 'label': 'X', 'path': 'player.level', 'eval': '1'}]}])
def test_reject_invalid_schema(env, changes):
    fixture(env, **changes)
    assert read(env) is None


def test_oversize_spec_and_save(env):
    _, save = fixture(env)
    save.write_bytes(b' ' * (16 * 1024 * 1024 + 1))
    assert read(env) is None
    definition = env[1] / 'community_readers/999999.json'
    definition.write_bytes(b' ' * (64 * 1024 + 1))
    assert read(env) is None


@pytest.mark.parametrize('pattern', ['(a+)+$', '(a|aa)+$', '(a*)*', '(?=a)(a)', r'(a)\1', 'x'*129, '(a+)(b+)', '(a){1000000}'])
def test_reject_regex_attacks(env, pattern):
    fixture(env, 'a'*1000+'!', format='regex', place=None,
            facts=[{'id': 'x', 'label': 'X', 'pattern': pattern}])
    assert read(env) is None


def test_regex_input_bound_and_linear_failure(env):
    fixture(env, 'a'*20000+'!', format='regex', place=None,
            facts=[{'id': 'x', 'label': 'X', 'pattern': '(a+)z'}])
    assert read(env) is None  # no match, including an otherwise quadratic search
    fixture(env, 'a'*(256*1024+1), format='regex', place=None,
            facts=[{'id': 'x', 'label': 'X', 'pattern': '(a+)'}])
    assert read(env) is None


@pytest.mark.parametrize('content', ['<!DOCTYPE s [<!ENTITY e "boom">]><s>&e;</s>', '<s><x></s>', '<s>'*66+'</s>'*66])
def test_xml_entity_malformed_depth_rejected(env, content):
    fixture(env, content, format='xml', place=None, facts=[{'id': 'x', 'label': 'X', 'path': 's/x'}])
    assert read(env) is None


@pytest.mark.parametrize('where', ['save', 'directory', 'spec', 'spec_directory', 'root'])
def test_symlinks_rejected(env, where):
    _, save = fixture(env)
    target = {'save': save, 'directory': save.parent, 'spec': env[1]/'community_readers/999999.json',
              'spec_directory': env[1]/'community_readers', 'root': env[0]/'Documents'}[where]
    other = target.with_name(target.name + '_real')
    target.rename(other)
    try:
        target.symlink_to(other, target_is_directory=other.is_dir())
    except OSError:
        pytest.skip('Creating symbolic links requires Windows developer mode or privilege')
    assert read(env) is None


@pytest.mark.parametrize('root,relative', [
    ('proton', 'Steam/steamapps/compatdata/999999/pfx/drive_c/users/steamuser/Documents'),
    ('remote', 'Steam/userdata/123/999999/remote'),
    ('appdata', 'AppData/Roaming'), ('localappdata', 'AppData/Local'),
    ('saved_games', 'Saved Games'), ('linux_data', '.local/share'), ('linux_config', '.config')])
def test_allowed_roots(env, root, relative):
    _, save = fixture(env, root=root, path=('Documents/Indie/save.json' if root == 'proton' else 'Indie/save.json'))
    target = env[0]/relative/'Indie/save.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(save.read_bytes())
    assert read(env)['place'] == 'Forest'


def test_builtin_precedence_and_community_fallback(env, monkeypatch):
    fixture(env)
    sentinel = {'built_in': True}
    monkeypatch.setitem(deck_saves.READERS, 999999, lambda _: sentinel)
    assert deck_saves.read(999999, env[1]) is sentinel
    monkeypatch.setitem(deck_saves.READERS, 999999, lambda _: None)
    assert deck_saves.read(999999, env[1]) is None
    monkeypatch.delitem(deck_saves.READERS, 999999)
    result = deck_saves.read(999999, env[1])
    assert result['save']['place'] == 'Forest'
    assert result['facts'][0]['value'] == '#7 XP'


@pytest.mark.parametrize('where', ['save_directory', 'spec_directory', 'allowed_root'])
def test_windows_junction_rejected(env, where):
    if os.name != 'nt':
        pytest.skip('Windows junction test')
    _, save = fixture(env)
    target = {'save_directory': save.parent, 'spec_directory': env[1]/'community_readers',
              'allowed_root': env[0]/'Documents'}[where]
    actual = target.with_name(target.name + '_actual')
    target.rename(actual)
    result = subprocess.run(['cmd', '/d', '/c', 'mklink', '/J', str(target), str(actual)],
                            stdin=subprocess.DEVNULL, capture_output=True)
    assert result.returncode == 0, result.stderr
    try:
        assert read(env) is None
    finally:
        target.rmdir()  # remove only the junction, never recurse into its target


def test_no_implicit_appid_coercion_in_fallback(env):
    fixture(env)
    assert deck_saves.read('0999999', env[1]) is None
    assert deck_saves.read(999999.5, env[1]) is None


def test_invalid_ini_and_json_fail_closed(env):
    for fmt, content in [('ini', '[x]\na=1\na=2'), ('json', '{'), ('json', '['*2000)]:
        fixture(env, content, format=fmt, place=None, facts=[{'id': 'x', 'label': 'X', 'path': 'x.a'}])
        assert read(env) is None


def test_docs_examples_execute(env):
    import re
    doc = (ROOT/'docs/community-readers.md').read_text(encoding='utf-8')
    specs = [json.loads(x) for x in re.findall(r'```json\n(.*?)\n```', doc, re.S)]
    assert len(specs) == 2
    for spec, content, expected in zip(specs, ['{"player":{"level":7,"area":"forest"}}', '[Progress]\nchapter=2\n'], ['7', '2']):
        save = env[0]/'Documents'/spec['path']
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(content, encoding='utf-8')
        (env[1]/'community_readers/999999.json').write_text(json.dumps(spec), encoding='utf-8')
        assert read(env)['facts'][0]['value'] == expected


def test_documents_proton_fallback(env):
    _, save = fixture(env)
    target = env[0]/'Steam/steamapps/compatdata/999999/pfx/drive_c/users/steamuser/Documents/Indie/save.json'
    target.parent.mkdir(parents=True)
    save.rename(target)
    assert read(env)['place'] == 'Forest'


def test_secondary_library_discovery_is_bounded_and_guarded(env, monkeypatch):
    _, save = fixture(env)
    steam = env[0]/'Steam'
    (steam/'steamapps').mkdir(parents=True)
    library = env[0]/'OtherLibrary'
    target = library/'steamapps/compatdata/999999/pfx/drive_c/users/steamuser/Documents/Indie/save.json'
    target.parent.mkdir(parents=True)
    save.rename(target)
    (steam/'steamapps/libraryfolders.vdf').write_text('"path" "'+library.as_posix()+'"', encoding='utf-8')
    # The legacy discovery helper reads VDFs without bounds/link checks.
    monkeypatch.setattr(_common, 'steam_libraries', lambda: pytest.fail('Use guarded VDF discovery'))
    assert read(env)['place'] == 'Forest'
    (steam/'steamapps/libraryfolders.vdf').write_bytes(b' '*(1024*1024+1))
    assert read(env) is None


def test_backend_executor_accepts_community_card(env, monkeypatch):
    import asyncio
    import importlib.util
    import types
    fixture(env)
    decky = types.ModuleType('decky')
    decky.DECKY_PLUGIN_RUNTIME_DIR = str(env[1])
    decky.logger = types.SimpleNamespace(warning=lambda *a: None)
    hltb = types.ModuleType('hltb')
    hltb.HLTB = type('HLTB', (), {})
    monkeypatch.setitem(sys.modules, 'decky', decky)
    monkeypatch.setitem(sys.modules, 'hltb', hltb)
    spec = importlib.util.spec_from_file_location('_community_backend', ROOT/'plugin/main.py')
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    plugin = main.Plugin()
    monkeypatch.setattr(plugin, '_is_standalone', lambda: True)
    plugin._media = lambda: types.SimpleNamespace(media_for=lambda *args: {})
    plugin._apply_icons = lambda *args: None
    (env[1]/'settings.json').write_text(json.dumps({'universal_steam_facts': False}))
    card = asyncio.run(plugin.get_card(999999, 'Example'))
    assert card['progress_state'] == 'ready'
    assert card['block']['title'] == 'Forest'
    assert card['facts'][0]['value'] == '#7 XP'


@pytest.mark.parametrize('platform,prefix', [('deck', 'Continue/'), ('pc', 'Continue/plugin/')])
def test_build_requires_and_ships_reader(tmp_path, platform, prefix):
    import importlib.util
    import zipfile
    def module(name, file):
        spec = importlib.util.spec_from_file_location(name, ROOT/file)
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        return loaded
    fixtures = module('_community_build_fixtures', 'tests/test_pc_build.py')
    fixtures.create_fixture(tmp_path)
    builder = module('_community_builder_' + platform, 'tools/build_' + platform + '_zip.py')
    target = tmp_path/'plugin/py_modules/community_readers.py'
    target.unlink()
    with pytest.raises(ValueError, match='community_readers'):
        builder.build(tmp_path, '0.1.7')
    target.write_text('# synthetic community reader\n', encoding='utf-8')
    archive, _ = builder.build(tmp_path, '0.1.7')
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.read(prefix+'py_modules/community_readers.py') == target.read_bytes()
        assert prefix+'py_modules/sfw.py' in zipped.namelist()
