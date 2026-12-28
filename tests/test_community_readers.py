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


@pytest.mark.parametrize('content', [b'[' * 80 + b'0' + b']' * 80, b'[' + b'0,' * 100001 + b'0]'], ids=['deep', 'wide'])
def test_security_json_node_and_depth_caps(content):
    import community_readers as cr
    with pytest.raises(ValueError):
        cr._decode_json_bytes(content)
    assert cr._decode_json_bytes(b'{"x":[1,2,{"text":"[escaped\\\" ]"}]}')['x'][1] == 2


def test_security_aggregate_regex_budget(env, monkeypatch):
    import community_readers as cr
    # Every individual extractor fits; the whole card has a single shared work allowance.
    monkeypatch.setattr(cr, 'MAX_REGEX_STEPS', 600, raising=False)
    assert cr._regex('(a+)', 'a' * 50) == 'a' * 50
    fixture(env, 'a' * 50, format='regex', place=None,
            facts=[{'id': f'field{i}', 'label': 'Field', 'pattern': '(a+)'} for i in range(32)])
    assert read(env) is None
    fixture(env)
    assert read(env)['place'] == 'Forest'  # work exhaustion does not poison the next observation


def test_security_json_caps_cover_wrapped_inputs_and_boundaries(monkeypatch):
    import base64
    import community_readers as cr
    monkeypatch.setattr(cr, 'MAX_JSON_NODES', 8)
    monkeypatch.setattr(cr, 'MAX_JSON_DEPTH', 3)
    valid = b'{"a":[["escaped\\\" [ ]"]]}'
    assert cr._decode_json_bytes(valid)['a'][0][0] == 'escaped" [ ]'
    assert cr._decode_json_bytes(b'"' + b'x' * 100000 + b'"') == 'x' * 100000
    oversized = b'[' + b'0,' * 8 + b'0]'
    wrapped = b'{"a":' + oversized + b'}'
    for payload in (oversized, base64.b64encode(wrapped), b'HEAD' + wrapped):
        with pytest.raises(ValueError, match='JSON node/depth limit'):
            cr._decode_json_bytes(payload)
    with pytest.raises(ValueError, match='JSON node/depth limit'):
        cr._decode_json_bytes(b'[[[[0]]]]')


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


def test_objective_only_json_reaches_display_block(env):
    from hubcard import block_from_save
    fixture(env, '{"goal":"Reach the bridge"}', place=None, facts=[], objective={'path': 'goal'})
    assert read(env)['objective'] == 'Reach the bridge'
    adapted = deck_saves.read(999999, env[1])
    assert adapted['save']['progress']['objective_desc'] == 'Reach the bridge'
    block = block_from_save(adapted['save'])
    assert block['title'] and block['detail'] == 'Reach the bridge'


def test_empty_and_chapter_only_display_fallbacks():
    from hubcard import block_from_save
    assert block_from_save({}) is None
    assert block_from_save({'progress': {'objective_desc': 'Hidden'}, 'unproven': ['objective']}) is None
    block = block_from_save({'chapter': 'Prologue'})
    assert block['title'] == 'Prologue' and block['detail'] == ''


@pytest.mark.parametrize('fmt,content,path,value', [
    ('ini', '[player]\nlevel=12\n', 'player.level', '12'),
    ('xml', '<save><player><level>9</level></player></save>', 'save/player/level', '9'),
    ('regex', 'level = 42\n', r'level\s*=\s*(\d+)', '42'),
])
def test_extractors(env, fmt, content, path, value):
    extractor = {'pattern': path} if fmt == 'regex' else {'path': path}
    fixture(env, content, format=fmt, place=None, facts=[dict(id='level', label='Level', **extractor)])
    assert read(env)['facts'][0]['value'] == value


def test_ini_whitespace_backtracking_is_bounded():
    # A process deadline also makes a regression fail without hanging pytest.
    probe = '''
import sys, time
sys.path.insert(0, sys.argv[1])
import community_readers as cr
for count in (1000, 4000, 40000, 100000):
    start = time.perf_counter()
    try:
        cr._card({'format': 'ini', 'facts': []},
                 ('[player]\\nkey' + ' ' * count + '!').encode(), None, 0)
    except (ValueError, cr.configparser.Error):
        pass
    assert time.perf_counter() - start < 0.05
'''
    result = subprocess.run([sys.executable, '-B', '-c', probe, str(ROOT / 'plugin/py_modules')],
                            capture_output=True, text=True, timeout=3)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('header', ['', '[root]\n'])
def test_ini_multiline_defaults_and_delimiters(env, header):
    fixture(env, header + 'level = 12\n  continued\n', format='ini', place=None,
            facts=[{'id': 'level', 'label': 'Level', 'path': 'root.level'}])
    assert read(env)['facts'][0]['value'] == '12\ncontinued'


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
    target.write_bytes(b'# synthetic community reader\r\n')
    archive, _ = builder.build(tmp_path, '0.1.7')
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.read(prefix+'py_modules/community_readers.py') == b'# synthetic community reader\n'
        assert prefix+'py_modules/sfw.py' in zipped.namelist()


def test_starter_example_templates_all_valid_7lang_and_cli_validator(tmp_path):
    import subprocess
    import community_readers
    ex_dir = ROOT / 'examples' / 'community_readers'
    templates = sorted(ex_dir.glob('*.json'))
    assert len(templates) >= 6

    samples = {
        'template_json_rpg.json': json.dumps({
            'world': {'region': 'iron_citadel'},
            'quest': {'active_title': 'Defeat the Warden'},
            'player': {'level': 14, 'gold': 520},
            'story': {'chapter': 3},
        }).encode('utf-8'),
        'template_json_steam_cloud.json': json.dumps({
            'campaign': {'biome': 'glacier', 'day': 19, 'percent': 68},
        }).encode('utf-8'),
        'template_ini_gamemaker.json': b'[Save]\nroom=rm_forest\nobjective=Find the key\nchapter=2\n[Stats]\ndeaths=4\n',
        'template_xml_unity_prefs.json': (
            b'<SaveGame><World><CurrentArea>Sky Spire</CurrentArea></World>'
            b'<Player><Level>9</Level></Player>'
            b'<Progress><RelicsFound>12</RelicsFound></Progress>'
            b'<Meta><Hours>15</Hours></Meta></SaveGame>'
        ),
        'template_regex_text_log.json': b'zone=Northern Outpost\nrank=7\nscore=9400\n',
        'template_linux_roguelike.json': json.dumps({
            'run': {'zone': 'Crypt'},
            'stats': {'total_runs': 21, 'wins': 3, 'best_floor': 12},
        }).encode('utf-8'),
    }

    validator = ROOT / 'tools' / 'validate_community_reader.py'
    for tpl in templates:
        spec = json.loads(tpl.read_text(encoding='utf-8'))
        community_readers._schema(spec)
        # Every fact label must ship all 7 languages
        for fact in spec.get('facts', []):
            assert isinstance(fact['label'], dict), tpl.name
            assert set(fact['label']) == community_readers.LANGS, f'{tpl.name} fact {fact["id"]} missing langs'
        sample_bytes = samples[tpl.name]
        sample_file = tmp_path / (tpl.stem + '.sav')
        sample_file.write_bytes(sample_bytes)
        for lang in ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'):
            proc = subprocess.run(
                [sys.executable, '-B', str(validator), str(tpl), '--save', str(sample_file), '--lang', lang],
                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60,
                env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'},
            )
            assert proc.returncode == 0, f'{tpl.name} ({lang}): {proc.stderr}'
            out = json.loads(proc.stdout)
            assert out['ok'] is True
            card = out['card']
            assert card is not None and len(card['facts']) >= 2, f'{tpl.name} ({lang}): {card}'
            assert card.get('place'), f'{tpl.name} ({lang}) missing place: {card}'


def test_validator_previews_a_save_that_sits_in_an_account_folder(tmp_path):
    import subprocess
    import sys

    definition = tmp_path / '991236.json'
    definition.write_text(json.dumps({
        'version': 1, 'format': 'json', 'root': 'localappdata', 'path': 'Game/YOUR_STEAM_ID/save.json',
        'account_dir_wildcard': True, 'place': {'path': 'area'},
    }), encoding='utf-8')
    sample = tmp_path / 'copy.json'
    sample.write_text('{"area": "Harbour"}', encoding='utf-8')
    proc = subprocess.run(
        [sys.executable, '-B', str(ROOT / 'tools' / 'validate_community_reader.py'), str(definition), '--save', str(sample)],
        capture_output=True, text=True, encoding='utf-8', timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)['card']['place'] == 'Harbour'


def test_validator_schema_preview_null_and_partial_results(tmp_path):
    import subprocess

    definition = tmp_path / 'template.json'
    spec = {'version': 1, 'format': 'json', 'root': 'documents', 'path': 'Game/save.json',
            'place': {'path': 'area'}, 'objective': {'path': 'goal'},
            'facts': [{'id': 'gold', 'label': 'Gold', 'path': 'gold'},
                      {'id': 'level', 'label': 'Level', 'path': 'level'}]}
    definition.write_text(json.dumps(spec), encoding='utf-8')
    sample = tmp_path / 'copy.json'
    command = [sys.executable, '-B', str(ROOT / 'tools/validate_community_reader.py'), str(definition)]

    def run(*args):
        proc = subprocess.run([*command, *args], capture_output=True, text=True, encoding='utf-8', timeout=30)
        return proc, json.loads(proc.stdout or proc.stderr)

    proc, result = run()
    assert proc.returncode == 0
    assert result['ok'] and result['schema_ok'] and result['preview_ok'] is None
    for content in ('{}', '{not json'):
        sample.write_text(content, encoding='utf-8')
        proc, result = run('--save', str(sample))
        assert proc.returncode != 0
        assert result['schema_ok'] and result['preview_ok'] is False and result['ok'] is False
        assert result['card'] is None and 'no_card_from_sample' in result['warnings']
        assert len(result['message']) < 400 and 'paths' in result['message']
        assert str(tmp_path) not in proc.stdout
        assert sample.read_text(encoding='utf-8') == content
    sample.write_text('{"area":"Harbour","gold":12}', encoding='utf-8')
    proc, result = run('--save', str(sample))
    assert proc.returncode == 0 and result['schema_ok'] and result['preview_ok'] and result['ok']
    assert result['matched_fields'] == ['place', 'facts.gold']
    assert result['missing_fields'] == ['objective', 'facts.level']
    assert 'source_path' not in result['card'] and str(tmp_path) not in proc.stdout
    definition.write_text('{"version":999}', encoding='utf-8')
    proc, result = run()
    assert proc.returncode != 0 and result['schema_ok'] is False


def _load_contributor_tool(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location('_fix37_' + name, ROOT / 'tools' / (name + '.py'))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


@pytest.mark.parametrize('root', [[], {}, 1, None])
def test_validator_invalid_root_is_structured_json(tmp_path, root):
    import community_readers as cr
    spec = {'version': 1, 'format': 'json', 'root': root, 'path': 'Game/save.json'}
    with pytest.raises(ValueError, match='root'):
        cr._schema(spec)
    definition = tmp_path / '999999.json'
    definition.write_text(json.dumps(spec), encoding='utf-8')
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/validate_community_reader.py'), str(definition)],
                            capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 1 and not result.stdout
    assert json.loads(result.stderr)['schema_ok'] is False
    assert 'Traceback' not in result.stderr


def test_validator_schema_typeerror_is_structured(tmp_path, monkeypatch, capsys):
    validator = _load_contributor_tool('validate_community_reader')

    def invalid(*args, **kwargs):
        raise TypeError('invalid schema value')

    monkeypatch.setattr(validator, 'validate_definition', invalid)
    assert validator.main([str(tmp_path / '999999.json')]) == 1
    assert json.loads(capsys.readouterr().err)['error'] == 'invalid schema value'


def test_bom_definitions_validate_preview_build_and_runtime(env, tmp_path):
    spec, save = fixture(env)
    spec.update(name='Synthetic BOM Game', author='Test Author')
    folder = tmp_path / 'catalog'
    folder.mkdir()
    definition = folder / '999999.json'
    raw = json.dumps(spec, ensure_ascii=False).encode('utf-8-sig')
    definition.write_bytes(raw)
    (env[1] / 'community_readers/999999.json').write_bytes(raw)
    assert read(env)['place'] == 'Forest'
    validator = _load_contributor_tool('validate_community_reader')
    assert validator.validate_definition(definition, save_sample=save)['card']['place'] == 'Forest'
    builder = _load_contributor_tool('build_community_catalog')
    assert builder.collect(folder) == {'999999': spec}
    for tool, args in [('validate_community_reader', [str(definition), '--save', str(save)]),
                       ('build_community_catalog', ['--folder', str(folder)])]:
        proc = subprocess.run([sys.executable, '-B', str(ROOT / 'tools' / (tool + '.py')), *args],
                              capture_output=True, text=True, encoding='utf-8', timeout=15)
        assert proc.returncode == 0, proc.stderr
    assert json.loads((folder / 'catalog-v1.json').read_text(encoding='utf-8'))['readers']['999999'] == spec


@pytest.mark.parametrize('alias_input', ['before', 'after'])
def test_inspector_rejects_output_hardlink_to_either_save(tmp_path, alias_input):
    first, last, draft = [tmp_path / name for name in ('before.json', 'after.json', 'draft.json')]
    first.write_bytes(b'{"gold":1}')
    last.write_bytes(b'{"gold":2}')
    source = first if alias_input == 'before' else last
    os.link(source, draft)
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/inspect_save.py'), str(first), str(last),
                             '--include', 'gold', '--out', str(draft)],
                            capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 1 and not result.stdout
    assert json.loads(result.stderr)['ok'] is False
    assert first.read_bytes() == b'{"gold":1}' and last.read_bytes() == b'{"gold":2}'
    assert os.path.samefile(source, draft)


def test_inspector_atomic_replace_preserves_link_created_after_check(tmp_path, monkeypatch):
    inspector = _load_contributor_tool('inspect_save')
    first, last, draft = [tmp_path / name for name in ('before.json', 'after.json', 'draft.json')]
    first.write_bytes(b'{"gold":1}')
    last.write_bytes(b'{"gold":2}')
    replace = os.replace

    def race(source, destination):
        os.link(first, destination)
        return replace(source, destination)

    monkeypatch.setattr(inspector.os, 'replace', race)
    assert inspector.main([str(first), str(last), '--include', 'gold', '--out', str(draft)]) == 0
    assert first.read_bytes() == b'{"gold":1}' and last.read_bytes() == b'{"gold":2}'
    assert json.loads(draft.read_text(encoding='utf-8'))['facts'][0]['path'] == 'gold'
    assert not os.path.samefile(first, draft)
    assert not list(tmp_path.glob('.reader-draft-*'))


@pytest.mark.parametrize('tail_only', [True, False])
def test_inspector_duplicate_xml_paths_roundtrip(tmp_path, tail_only):
    inspector = _load_contributor_tool('inspect_save')
    validator = _load_contributor_tool('validate_community_reader')
    first, last, draft = [tmp_path / name for name in ('before.xml', 'after.xml', '999999.json')]
    first.write_text('<save><level>1</level><level>10</level></save>', encoding='utf-8')
    last.write_text(f'<save><level>{1 if tail_only else 2}</level><level>20</level></save>', encoding='utf-8')
    diff = inspector.diff_saves(first, last)
    assert any('duplicate_xml_paths' in warning for warning in diff['warnings'])
    if tail_only:
        assert diff['changed_count'] == 0
        with pytest.raises(ValueError, match='not a supported changed candidate'):
            inspector.build_community_reader_spec(diff, include=['save/level'])
    else:
        assert diff['changes'] == [{'path': 'save/level', 'before': 1, 'after': 2, 'kind': 'increased'}]
        draft.write_text(json.dumps(inspector.build_community_reader_spec(diff, include=['save/level'])), encoding='utf-8')
        for sample, expected in ((first, '1'), (last, '2')):
            card = validator.validate_definition(draft, save_sample=sample)['card']
            assert card['facts'][0]['value'] == expected


@pytest.mark.parametrize('duplicate', ['[Player]\nlevel=1\nlevel=2\n', '[Player]\nlevel=1\n[Player]\nlevel=2\n'])
def test_inspector_ini_duplicates_fail_before_drafting(tmp_path, duplicate):
    first, last, draft = [tmp_path / name for name in ('before.ini', 'after.ini', 'draft.json')]
    first.write_text('[Player]\nlevel=0\n', encoding='utf-8')
    last.write_text(duplicate, encoding='utf-8')
    proc = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/inspect_save.py'), str(first), str(last),
                           '--include', 'Player.level', '--out', str(draft)],
                          capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert proc.returncode == 1 and not draft.exists()
    assert 'Invalid INI' in json.loads(proc.stderr)['error']


@pytest.mark.parametrize('value', ['NaN', 'Infinity', '-Infinity', '1e999', '-1e999'])
def test_inspector_rejects_nonfinite_json_with_structured_error(tmp_path, value):
    first, last, draft = [tmp_path / name for name in ('before.json', 'after.json', 'draft.json')]
    content = '{"gold":' + value + '}'
    first.write_text(content, encoding='utf-8')
    last.write_text(content, encoding='utf-8')
    proc = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/inspect_save.py'), str(first), str(last),
                           '--auto-draft', '--out', str(draft)],
                          capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert proc.returncode == 1 and not proc.stdout and not draft.exists()
    assert json.loads(proc.stderr)['ok'] is False
    assert 'Nonfinite' in json.loads(proc.stderr)['error']
    assert first.read_text(encoding='utf-8') == last.read_text(encoding='utf-8') == content


def test_inspector_explicit_selection_labels_bounds_and_guidance(tmp_path):
    import importlib.util
    import subprocess

    source = ROOT / 'tools/inspect_save.py'
    loader = importlib.util.spec_from_file_location('inspector_polish', source)
    inspector = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(inspector)
    first, last, output = (tmp_path / name for name in ('before.json', 'after.json', '991239.json'))
    before = {'area': 'Camp', 'goal': 'Find gate', 'gold': 1, 'odd_internal_key': 2, 'slots': [1, 2]}
    after = {**before, 'area': 'Town', 'goal': 'Open gate', 'gold': 3, 'odd_internal_key': 4, 'slots': [2, 3]}
    first.write_text(json.dumps(before), encoding='utf-8')
    last.write_text(json.dumps(after), encoding='utf-8')
    cmd = [sys.executable, '-B', str(source), str(first), str(last), '--out', str(output)]

    def run(*args):
        return subprocess.run([*cmd, *args], capture_output=True, text=True, encoding='utf-8', timeout=30)

    proc = run()
    assert proc.returncode != 0 and not output.exists()
    assert '--include' in proc.stderr and '--auto-draft' in proc.stderr and 'gold' in proc.stderr
    proc = run('--place', 'area', '--objective', 'goal', '--include', 'gold', '--include', 'odd_internal_key', '--include', 'slots.0', '--include', 'slots.-1')
    assert proc.returncode == 0, proc.stderr
    definition = json.loads(output.read_text(encoding='utf-8'))
    assert definition['place']['path'] == 'area' and definition['objective']['path'] == 'goal'
    by_path = {fact['path']: fact for fact in definition['facts']}
    assert set(by_path) == {'gold', 'odd_internal_key', 'slots.0', 'slots.-1'}
    assert definition['facts'][3]['extra'] is True
    assert len(by_path['gold']['label']) == 7
    assert by_path['odd_internal_key']['label'] == {'en': 'Review label'}
    assert 'Review label' in proc.stdout and 'warnings' not in definition
    import community_readers
    community_readers._schema(definition)
    validator_loader = importlib.util.spec_from_file_location('validator_polish', ROOT / 'tools/validate_community_reader.py')
    validator = importlib.util.module_from_spec(validator_loader)
    validator_loader.loader.exec_module(validator)
    for sample in (first, last):
        preview = validator.validate_definition(output, save_sample=sample)
        assert preview['preview_ok'] and not preview['missing_fields']
    assert run('--include', 'missing').returncode != 0
    assert run('--include', 'slots.-9').returncode != 0
    assert run('--include', 'slots.1', '--include', 'slots.-1').returncode != 0
    assert run('--place', 'area', '--objective', 'area').returncode != 0
    assert run('--out', str(first), '--auto-draft').returncode != 0
    assert run('--auto-draft').returncode == 0
    assert json.loads(first.read_text(encoding='utf-8')) == before
    assert json.loads(last.read_text(encoding='utf-8')) == after

    flat = inspector._flatten_mapping({'items': list(range(70)), 'deep': {'a': {'b': {'c': 1}}}})
    assert len(flat) == 65 and any('truncated' in warning for warning in flat.warnings)
    deep = 1
    for _ in range(15):
        deep = {'a': deep}
    assert inspector._flatten_mapping(deep).warnings
    old_limit = inspector._MAX_FLAT_KEYS
    try:
        inspector._MAX_FLAT_KEYS = 2
        assert inspector._flatten_mapping({'a': 1, 'b': 2, 'c': 3}).warnings
    finally:
        inspector._MAX_FLAT_KEYS = old_limit
    xml = inspector._flatten_xml(b'<Save version="1"><Gold>2</Gold></Save>')
    assert any('skipped_xml_attribute' in warning for warning in xml.warnings)
    for fmt in ('gvas', 'sqlite'):
        with pytest.raises(ValueError, match='Runtime reads GVAS/SQLite'):
            inspector.build_community_reader_spec({'format': fmt, 'changes': []}, auto_draft=True)
    with pytest.raises(ValueError, match='No suitable'):
        inspector.build_community_reader_spec({'format': 'json', 'changes': []}, auto_draft=True)
    assert inspector._is_valid_community_path('json', 'slots.-1.level')
    assert not inspector._is_valid_community_path('xml', 'Save/@version')


def _synthetic_gvas(gold):
    import struct

    def fstr(value):
        raw = value.encode('utf-8') + b'\x00'
        return struct.pack('<i', len(raw)) + raw

    header = b'GVAS' + struct.pack('<iiHHHi', 2, 522, 4, 27, 2, 0)
    header += fstr('++UE4+Test') + struct.pack('<ii', 3, 0) + fstr('/Script/Test.Save')
    # A serialized UE4 IntProperty, with a suffix that unwrap() must remove.
    prop = fstr('Gold_0') + fstr('IntProperty') + struct.pack('<ii', 4, 0) + b'\x00'
    return header + prop + struct.pack('<i', gold) + fstr('None')


def test_inspect_save_cli_compares_real_gvas_and_rejects_drafts(tmp_path):
    before, after = tmp_path / 'before.sav', tmp_path / 'after.sav'
    first, last = _synthetic_gvas(1), _synthetic_gvas(3)
    before.write_bytes(first)
    after.write_bytes(last)
    command = [sys.executable, '-B', str(ROOT / 'tools/inspect_save.py'), str(before), str(after)]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result['ok'] and result['format'] == 'gvas'
    assert result['total_fields'] == result['changed_count'] == 1
    assert result['changes'] == [{'path': 'Gold', 'before': 1, 'after': 3, 'kind': 'increased'}]
    assert any('manual templates' in warning for warning in result['warnings'])

    for option in ('--out', '--generate'):
        output = tmp_path / 'draft.json'
        proc = subprocess.run([*command, option, str(output), '--auto-draft'],
                              capture_output=True, text=True, timeout=30)
        assert proc.returncode == 1, proc.stderr
        error = json.loads(proc.stderr)
        assert error['ok'] is False
        assert 'manual templates' in error['error'] and 'GVAS' in error['error']
        assert not output.exists()
    assert before.read_bytes() == first and after.read_bytes() == last


@pytest.mark.parametrize('data', [b'GVAS', _synthetic_gvas(1)[:35], _synthetic_gvas(1)[:-10]])
def test_inspect_save_cli_invalid_gvas_returns_json_error(tmp_path, data):
    save = tmp_path / 'truncated.sav'
    save.write_bytes(data)
    proc = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/inspect_save.py'), str(save), str(save)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 1
    assert not proc.stdout and 'Traceback' not in proc.stderr
    error = json.loads(proc.stderr)
    assert error['ok'] is False and error['error'].startswith('Invalid GVAS save: ')
    assert save.read_bytes() == data


@pytest.mark.parametrize('document', [{}, {'props': None}, {'props': []}, {'props': 7}])
def test_inspect_save_rejects_invalid_gvas_properties(tmp_path, monkeypatch, document):
    import importlib.util
    from ddsaves import gvas

    spec = importlib.util.spec_from_file_location('inspector_gvas', ROOT / 'tools/inspect_save.py')
    inspector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inspector)
    save = tmp_path / 'save.sav'
    save.write_bytes(_synthetic_gvas(1))
    monkeypatch.setattr(gvas, 'read', lambda data: document)
    with pytest.raises(ValueError, match='Invalid GVAS save: '):
        inspector.extract_fields(save)


def test_inspect_save_cli_diffs_and_generates_validated_community_reader(tmp_path):
    import sqlite3
    import subprocess
    import sys

    inspector = ROOT / 'tools' / 'inspect_save.py'
    validator = ROOT / 'tools' / 'validate_community_reader.py'

    # 1. JSON save before -> after generates schema-valid 7-lang Community Reader
    s1 = tmp_path / 'save_stage1.json'
    s2 = tmp_path / 'save_stage2.json'
    s1.write_text(json.dumps({
        'world': {'region': 'Forest Camp', 'static_version': 3},
        'quest': {'active_quest': 'Find the Key'},
        'player': {'level': 4, 'gold': 120},
    }), encoding='utf-8')
    s2.write_text(json.dumps({
        'world': {'region': 'Sunken Citadel', 'static_version': 3},
        'quest': {'active_quest': 'Defeat the Warden'},
        'player': {'level': 9, 'gold': 540},
    }), encoding='utf-8')
    out_spec = tmp_path / '991234.json'
    proc = subprocess.run(
        [sys.executable, '-B', str(inspector), str(s1), str(s2), '--auto-draft',
         '--root', 'documents', '--path', 'MyGame/save.json', '--out', str(out_spec)],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    diff_doc = json.loads(proc.stdout)
    assert diff_doc['ok'] and diff_doc['format'] == 'json' and diff_doc['changed_count'] == 4
    assert out_spec.is_file()

    # Validate generated spec through real validate_community_reader.py on stage 2 sample!
    val_proc = subprocess.run(
        [sys.executable, '-B', str(validator), str(out_spec), '--save', str(s2)],
        capture_output=True, text=True, timeout=30,
    )
    assert val_proc.returncode == 0, val_proc.stdout + val_proc.stderr
    val_doc = json.loads(val_proc.stdout)
    assert val_doc['ok'] and val_doc['card']['place'] == 'Sunken Citadel'

    # 2. INI save diff generates valid INI Community Reader
    i1 = tmp_path / 'a.ini'
    i2 = tmp_path / 'b.ini'
    i1.write_text('[Save]\nroom=Village\nchapter=1\n[Stats]\ndeaths=2\n', encoding='utf-8')
    i2.write_text('[Save]\nroom=Castle\nchapter=3\n[Stats]\ndeaths=7\n', encoding='utf-8')
    ini_spec = tmp_path / '991235.json'
    p_ini = subprocess.run(
        [sys.executable, '-B', str(inspector), str(i1), str(i2), '--auto-draft',
         '--root', 'localappdata', '--path', 'Game/save.ini', '--out', str(ini_spec)],
        capture_output=True, text=True, timeout=30,
    )
    assert p_ini.returncode == 0, p_ini.stderr
    assert json.loads(ini_spec.read_text(encoding='utf-8'))['format'] == 'ini'

    # 3. SQLite diff reports changed rows cleanly
    db1, db2 = tmp_path / 'one.db', tmp_path / 'two.db'
    for db_p, lvl in ((db1, 1), (db2, 5)):
        con = sqlite3.connect(str(db_p))
        con.execute('CREATE TABLE progress (id INTEGER, level INTEGER)')
        con.execute('INSERT INTO progress VALUES (1, ?)', (lvl,))
        con.commit()
        con.close()
    p_sql = subprocess.run(
        [sys.executable, '-B', str(inspector), str(db1), str(db2)],
        capture_output=True, text=True, timeout=60,
    )
    assert p_sql.returncode == 0, p_sql.stderr
    sql_doc = json.loads(p_sql.stdout)
    assert sql_doc['format'] == 'sqlite' and sql_doc['changed_count'] == 1
    assert any('table[0].column' in warning and 'table.column' in warning for warning in sql_doc['warnings'])
    p_sql_draft = subprocess.run(
        [sys.executable, '-B', str(inspector), str(db1), str(db2), '--auto-draft', '--out', str(tmp_path / 'sql.json')],
        capture_output=True, text=True, timeout=60,
    )
    assert p_sql_draft.returncode != 0 and 'manual templates' in p_sql_draft.stderr

    # 4. Regression (VERIFY #2): XML DOCTYPE/ENTITY bomb blocked, malformed XML/INI/SQLite return JSON error (no traceback),
    #    and XML @attr / spaced INI sections are skipped cleanly when generating a Community JSON spec.
    dtd_xml = tmp_path / 'bomb.xml'
    dtd_xml.write_text('<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "1234567890">]><Save><Val>&x;</Val></Save>', encoding='utf-8')
    p_dtd = subprocess.run(
        [sys.executable, '-B', str(inspector), str(dtd_xml), str(dtd_xml)],
        capture_output=True, text=True, timeout=60,
    )
    assert p_dtd.returncode == 1
    assert 'Traceback' not in p_dtd.stderr
    assert json.loads(p_dtd.stderr)['ok'] is False

    for bad_name, bad_fmt, bad_bytes in (
        ('bad.xml', 'xml', b'<Save><Broken'),
        ('bad.ini', 'ini', b'not a valid ini header'),
        ('bad.db', 'sqlite', b'SQLite format 3\x00' + b'\xff' * 64),
    ):
        bf = tmp_path / bad_name
        bf.write_bytes(bad_bytes)
        pb = subprocess.run(
            [sys.executable, '-B', str(inspector), str(bf), str(bf), '--format', bad_fmt],
            capture_output=True, text=True, timeout=60,
        )
        assert pb.returncode == 1, bad_name
        assert 'Traceback' not in pb.stderr, bad_name
        assert json.loads(pb.stderr)['ok'] is False, bad_name

    # XML with changed @attr + valid child element generates schema-valid spec
    x1, x2 = tmp_path / 's1.xml', tmp_path / 's2.xml'
    x1.write_text('<Save ver="1"><Gold>10</Gold></Save>', encoding='utf-8')
    x2.write_text('<Save ver="2"><Gold>50</Gold></Save>', encoding='utf-8')
    x_spec = tmp_path / '991236.json'
    px = subprocess.run(
        [sys.executable, '-B', str(inspector), str(x1), str(x2), '--auto-draft', '--root', 'documents', '--path', 'Game/save.xml', '--out', str(x_spec)],
        capture_output=True, text=True, timeout=60,
    )
    assert px.returncode == 0, px.stderr
    assert any('skipped_xml_attribute' in warning for warning in json.loads(px.stdout)['warnings'])
    assert json.loads(x_spec.read_text(encoding='utf-8'))['facts'][0]['path'] == 'Save/Gold'

    # INI with spaced section alongside valid section skips invalid spaced section cleanly
    sp1, sp2 = tmp_path / 'sp1.ini', tmp_path / 'sp2.ini'
    sp1.write_text('[Player Stats]\ngold=10\n[Stats]\nlevel=1\n', encoding='utf-8')
    sp2.write_text('[Player Stats]\ngold=50\n[Stats]\nlevel=4\n', encoding='utf-8')
    sp_spec = tmp_path / '991237.json'
    psp = subprocess.run(
        [sys.executable, '-B', str(inspector), str(sp1), str(sp2), '--auto-draft', '--root', 'documents', '--path', 'Game/save.ini', '--out', str(sp_spec)],
        capture_output=True, text=True, timeout=60,
    )
    assert psp.returncode == 0, psp.stderr
    assert json.loads(sp_spec.read_text(encoding='utf-8'))['facts'][0]['path'] == 'Stats.level'


def test_import_community_reader_spec_and_downloads(tmp_path):
    import community_readers
    data_dir = tmp_path / 'data'
    data_dir.mkdir()
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()

    spec = {
        'version': 1,
        'format': 'json',
        'root': 'documents',
        'path': 'MyGame/save.json',
        'place': {'path': 'world.region'},
        'facts': [{'id': 'level', 'label': {'en': 'Level'}, 'path': 'player.level'}],
    }
    (downloads / '995555.json').write_text(json.dumps(spec), encoding='utf-8')

    res = community_readers.import_reader_from_downloads(data_dir, 995555, search_dirs=[downloads])
    assert res['ok'] and res['appid'] == 995555 and res['facts_count'] == 1
    assert (data_dir / 'community_readers' / '995555.json').is_file()

    # Missing file fails cleanly
    miss = community_readers.import_reader_from_downloads(data_dir, 995556, search_dirs=[downloads])
    assert not miss['ok'] and miss['error'] == 'not_found'

    # Invalid spec rejected without writing file
    with pytest.raises(ValueError):
        community_readers.import_reader_spec(data_dir, 995557, {'version': 1, 'format': 'python', 'root': 'documents', 'path': '../evil'})
    assert not (data_dir / 'community_readers' / '995557.json').exists()
