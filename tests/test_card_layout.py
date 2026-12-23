"""Offline card-layout contracts; synthetic saves, paths, transports and ZIPs."""
import ast
import asyncio
import copy
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))  # get_card imports card_layout by name


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cl = load('tested_card_layout', 'plugin/py_modules/card_layout.py')


def methods(path, cls, names, env):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == cls)
    node.body = [n for n in node.body if getattr(n, 'name', '') in names]
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, 'exec'), env)
    return env[cls]


class CardLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_filter_order_available_reset_and_isolation(self):
        card = {'facts': [{'id': 'silver', 'label': 'Silver', 'value': '42'},
                          {'id': 'level', 'label': 'Level', 'value': '9'}]}
        original = copy.deepcopy(card)
        layout = {'hidden_facts': ['silver'], 'fact_order': ['custom_runs', 'level'],
                  'custom_facts': [{'id': 'custom_runs', 'label': 'Runs', 'value': '0'}]}
        cl.set_game_layout(self.root, 4294967295, layout)
        result = cl.apply_card_layout(card, '4294967295', self.root)
        self.assertEqual(card, original)
        self.assertEqual([f['id'] for f in result['facts']], ['custom_runs', 'level'])
        self.assertEqual(len(result['available_facts']), 3)
        self.assertTrue(next(f for f in result['available_facts'] if f['id'] == 'silver')['hidden'])
        self.assertEqual(cl.get_game_layout(self.root, 1), cl.default_layout())
        layout['hidden_facts'] = []
        layout['custom_facts'][0]['value'] = '1'
        cl.set_game_layout(self.root, 4294967295, layout)
        self.assertEqual(cl.apply_card_layout(card, 4294967295, self.root)['facts'][0]['value'], '1')
        layout['custom_facts'] = []
        cl.set_game_layout(self.root, 4294967295, layout)
        self.assertEqual(len(cl.apply_card_layout(card, 4294967295, self.root)['facts']), 2)
        self.assertEqual(cl.reset_game_layout(self.root, 4294967295), cl.default_layout())
        self.assertEqual(cl.apply_card_layout(card, 4294967295, self.root)['facts'], card['facts'])

    def test_sections_clear_nested_runtime_fields(self):
        card = {'place': 'Town', 'chapter': 'One', 'objective': 'Go', 'note': 'Hello', 'controls': 'A',
                'screenshot': 'a', 'latest_screenshot': 'b', 'media': {'shot': 'c', 'logo': 'd'},
                'block': {'title': 'Town', 'sub': 'Go', 'detail': 'Find the key'},
                'save': {'place': 'Town', 'progress': {'objective_desc': 'Go'}},
                'universal': {'screenshot_data_url': 'data:', 'playtime_minutes': 42}}
        cl.set_game_layout(self.root, 1, {'sections': {k: False for k in cl.SECTION_KEYS}})
        result = cl.apply_card_layout(card, 1, self.root)
        for key in ('place', 'chapter', 'objective', 'note', 'controls', 'screenshot', 'latest_screenshot'):
            self.assertIsNone(result[key])
        self.assertIsNone(result['save']['place'])
        self.assertIsNone(result['save']['progress']['objective_desc'])
        self.assertIsNone(result['block']['title'])
        self.assertIsNone(result['block']['detail'])
        self.assertIsNone(result['media']['shot'])
        self.assertEqual(result['media']['logo'], 'd')
        self.assertFalse(result['layout_sections']['achievements'])
        self.assertEqual(card['place'], 'Town')

    def test_global_caps_and_playtime_keep_custom(self):
        facts = [{'id': key, 'value': '1'} for key in sorted(cl.PLAYTIME_FACT_IDS)]
        facts += [{'id': 'fact_' + str(n), 'value': str(n)} for n in range(6)]
        cl.set_game_layout(self.root, 1, {'custom_facts': [{'label': 'Playtime', 'value': '10'}]})
        total = len(cl.PLAYTIME_FACT_IDS) + 7
        for cap, count in ((0, 7), (3, 3), (5, 5)):
            result = cl.apply_card_layout({'facts': facts}, 1, self.root,
                                          {'hide_duplicate_playtime': True, 'max_visible_facts': cap})
            self.assertEqual(len(result['facts']), count)
            self.assertEqual(len(result['available_facts']), total)
            self.assertTrue(all(f['id'] not in cl.PLAYTIME_FACT_IDS for f in result['facts']))
        all_facts = cl.apply_card_layout({'facts': facts}, 1, self.root)['facts']
        self.assertEqual(len(all_facts), total)
        self.assertTrue(all_facts[-1]['custom'])
        # The desktop page keeps the clock of the save switched off next to Steam's own play time.
        self.assertEqual({f['id'] for f in all_facts if f.get('clock')}, set(cl.PLAYTIME_FACT_IDS))

    def test_reset_keeps_the_fields_the_player_wrote(self):
        own = {'id': 'custom_1', 'label': 'Runs', 'value': '3'}
        cl.set_game_layout(self.root, 1, {'hidden_facts': ['silver', 'custom_1'], 'fact_order': ['custom_1'],
                                          'sections': {'place': False}, 'custom_facts': [own]})
        self.assertEqual(cl.reset_game_layout(self.root, 1), {**cl.default_layout(), 'custom_facts': [own]})
        self.assertEqual(cl.get_game_layout(self.root, 1)['custom_facts'], [own])

    def test_settings_name_every_field_in_words(self):
        """A panel of counters used to be offered as "gow_favors: "."""
        groups = [{'kind': 'fav', 'label': 'Condition', 'people': []}, {'kind': 'items', 'label': 'In your pocket \u00b7 2', 'people': []}]
        facts = [{'id': 'sh2_panel', 'groups': groups}, {'id': 'sf_panel', 'groups': [{'label': 'Left in the episode \u00b7 1'}]},
                 {'id': 'silver', 'label': 'Silver', 'value': 0}, {'id': 'rank', 'value': 'Gold'},
                 {'id': 'alive_count', 'label': 'Alive', 'value': '8 / 8'}, {'id': 'cast', 'label': 'Cast', 'people': [{'key': 'sam'}]}]
        rows = cl.apply_card_layout({'facts': facts}, 1, self.root)['available_facts']
        self.assertEqual([(r['label'], r['value']) for r in rows],
                         [('Condition, In your pocket', ''), ('Left in the episode', ''), ('Silver', '0'), ('Gold', ''), ('Alive', '8 / 8'), ('Cast', '')])
        self.assertEqual([r['id'] for r in rows if r['people']], ['alive_count', 'cast'])

    def test_play_time_of_every_reader_can_be_dropped(self):
        """Each reader names the clock of the save in its own way; the switches must know all of them."""
        import ddsaves._common as common
        names = common.labels()['legacy']
        found = set()
        for path in sorted((ROOT / 'plugin/py_modules/ddsaves').glob('*.py')):
            source = path.read_text(encoding='utf-8')
            for label, tail in re.findall(r"""fact\(\s*['"]clock['"]\s*,\s*['"]([^'"]+)['"]([^\n]*)""", source):
                own = re.search(r"""\bid\s*=\s*['"](\w+)['"]""", tail)
                ident = own[1] if own else names[label]
                found.add(ident)
                self.assertIn(ident, cl.PLAYTIME_FACT_IDS, path.name)
        self.assertGreaterEqual(len(found), 2)

    def test_missing_malformed_and_fallback_ids(self):
        for card in (None, [], {}, {'facts': None}, {'facts': ['bad', None]}):
            self.assertEqual(cl.apply_card_layout(card, 1, self.root)['facts'], [])
        card = {'facts': [{'icon': 'coins', 'label': 'Silver', 'value': 0}, {'icon': 'clock', 'value': '2h'}]}
        first = cl.apply_card_layout(card, 1, self.root)
        second = cl.apply_card_layout(card, 1, self.root)
        self.assertEqual(first, second)
        cl.set_game_layout(self.root, 1, {'hidden_facts': [first['facts'][0]['id']]})
        self.assertEqual(len(cl.apply_card_layout(card, 1, self.root)['facts']), 1)

    def test_sanitize_bounds_types_controls_and_custom_ids(self):
        raw = {'hidden_facts': ['x'] * 99 + ['../bad', 3], 'sections': {'note': 0},
               'fact_order': ['f' + str(i) for i in range(100)],
               'custom_facts': [{'id': 'custom_a-b', 'label': 'A\x00\n' + 'B' * 90,
                                 'value': '<script>\x1b' + 'C' * 90}] * 20}
        result = cl.sanitize_layout(raw)
        self.assertEqual(result['hidden_facts'], ['x'])
        self.assertEqual(len(result['fact_order']), 64)
        self.assertTrue(result['sections']['note'])
        self.assertEqual(len(result['custom_facts']), 8)
        self.assertEqual(len({f['id'] for f in result['custom_facts']}), 8)
        self.assertEqual(result['custom_facts'][0]['id'], 'custom_a-b')
        self.assertTrue(all(len(f['label']) <= 40 and len(f['value']) <= 60 for f in result['custom_facts']))
        self.assertNotIn('\x00', json.dumps(result, ensure_ascii=False))
        self.assertEqual(cl.sanitize_layout([]), cl.default_layout())
        self.assertEqual(len(cl.sanitize_layout({'hidden_facts': ['f'+str(i) for i in range(99)]})['hidden_facts']), 64)

    def test_invalid_ids_oversized_payloads_and_files(self):
        for appid in (0, -1, 4294967296, True, 1.5, None, '../1', '01', '1/../2', '1.0'):
            for operation in (cl.get_game_layout, cl.reset_game_layout):
                with self.assertRaises(ValueError):
                    operation(self.root, appid)
            with self.assertRaises(ValueError):
                cl.set_game_layout(self.root, appid, {})
        with self.assertRaises(ValueError):
            cl.set_game_layout(self.root, 1, {'x': 'x' * cl.MAX_BYTES})
        with self.assertRaises(ValueError):
            cl.set_game_layout(self.root, 1, [])
        path = self.root / 'card_layout.json'
        path.write_bytes(b'x' * (cl.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            cl.get_game_layout(self.root, 1)
        path.write_text('{bad')
        with self.assertRaises(ValueError):
            cl.set_game_layout(self.root, 1, {})
        self.assertEqual(path.read_text(), '{bad')

    def test_symlink_paths_rejected(self):
        outside = self.root / 'outside.json'
        outside.write_text('{}')
        link = self.root / 'card_layout.json'
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest('OS does not permit creating symlinks')
        for fn in (cl.get_game_layout, cl.reset_game_layout):
            with self.assertRaises(ValueError):
                fn(self.root, 1)
        with self.assertRaises(ValueError):
            cl.set_game_layout(self.root, 1, {})
        self.assertEqual(outside.read_text(), '{}')
        link.unlink()
        directory = self.root / 'linked'
        directory.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            cl.get_game_layout(directory, 1)

    def test_atomic_failure_preserves_file_and_cleans_temp(self):
        from unittest.mock import patch
        cl.set_game_layout(self.root, 1, {'hidden_facts': ['silver']})
        before = (self.root / 'card_layout.json').read_bytes()
        with patch.object(cl.os, 'replace', side_effect=OSError('synthetic failure')):
            with self.assertRaises(OSError):
                cl.set_game_layout(self.root, 2, {})
        self.assertEqual((self.root / 'card_layout.json').read_bytes(), before)
        self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_reparse_points_rejected_without_symlink_privileges(self):
        from unittest.mock import patch
        original = Path.lstat
        def lstat(path, *args, **kwargs):
            if path.name == 'card_layout.json':
                return types.SimpleNamespace(st_mode=0o100600, st_file_attributes=0x400)
            return original(path, *args, **kwargs)
        with patch.object(Path, 'lstat', lstat):
            with self.assertRaises(ValueError):
                cl.set_game_layout(self.root, 1, {})

    def test_deck_rpc_and_card_integration(self):
        env = {'card_layout': cl, 'DATA': str(self.root), 'asyncio': asyncio,
               'ui_i18n': types.SimpleNamespace(translate_card=lambda c: c, lang=lambda: 'en'),
               'deck_saves': types.SimpleNamespace(READERS={}), 'hubcard': None,
               'scene_packs': types.SimpleNamespace(media=lambda *a: [])}
        cls = methods('plugin/main.py', 'Plugin', {'get_card', 'get_card_layout', 'set_card_layout', 'reset_card_layout', '_valid_setting'}, env)
        plugin = cls()
        async def settings():
            return {'universal_steam_facts': False}
        async def save(appid, places):
            return None
        plugin.get_settings = settings
        plugin._read_card_save = save
        plugin._is_standalone = lambda: False
        plugin._adult_game = lambda *a: False
        plugin._hub_index = lambda: {'cards': {}}
        plugin._apply_icons = lambda *a: None
        layout = {'custom_facts': [{'label': '<b>Runs</b>', 'value': '1'}]}
        stored = asyncio.run(plugin.set_card_layout(4294967295, layout))
        self.assertEqual(asyncio.run(plugin.get_card_layout(4294967295)), stored)
        card = asyncio.run(plugin.get_card(4294967295, 'Synthetic'))
        self.assertEqual(card['facts'][0]['label'], '<b>Runs</b>')
        self.assertEqual(card['available_facts'][0]['value'], '1')
        self.assertEqual(asyncio.run(plugin.reset_card_layout(4294967295)), stored)   # the player's own field stays
        for value in (0, 3, 5):
            self.assertTrue(cls._valid_setting('max_visible_facts', value, True))
        for value in (True, '3', 4):
            self.assertFalse(cls._valid_setting('max_visible_facts', value, True))
        self.assertTrue(cls._valid_setting('hide_duplicate_playtime', True, True))
        self.assertFalse(cls._valid_setting('hide_duplicate_playtime', 1, True))

    def test_pc_card_preserves_layout_metadata(self):
        class Base:
            async def get_card(self, *args):
                return cl.apply_card_layout({}, args[0], self.root)
        Base.root = self.root
        prefs = load('layout_pc_prefs', 'pc/public_preferences.py')
        env = {'main': types.SimpleNamespace(Plugin=Base, ui_i18n=types.SimpleNamespace(t=lambda k:k)), 'filter_card': prefs.filter_card}
        cls = methods('pc/gamehub_bp.py', 'PCPlugin', {'get_card'}, env)
        plugin = cls()
        plugin._pc_display_snapshot = {}
        cl.set_game_layout(self.root, 1, {'sections': {'achievements': False}, 'custom_facts': [{'label': 'Runs', 'value': '2'}]})
        card = asyncio.run(plugin.get_card(1))
        self.assertFalse(card['layout_sections']['achievements'])
        self.assertEqual(card['available_facts'][0]['label'], 'Runs')
        self.assertEqual(card['facts'][0]['value'], '2')

    def test_http_endpoints_without_sockets(self):
        import sys
        from unittest.mock import patch
        calls = []
        def call(method, args):
            calls.append((method, args))
            if method == 'get_card_layout':
                return cl.get_game_layout(self.root, *args)
            if method == 'set_card_layout':
                return cl.set_game_layout(self.root, *args)
            return cl.reset_game_layout(self.root, *args)
        cls = methods('pc/gamehub_bp.py', 'MediaHandler', {'_card_layout_request'},
                      {'re': re, 'json': json, 'BaseHTTPRequestHandler': object})
        handler = cls()
        handler.server = types.SimpleNamespace(backend=types.SimpleNamespace(call=call))
        handler.send_response = lambda code: setattr(handler, 'status', code)
        handler.send_error = handler.send_response
        handler.send_header = lambda *args: None
        handler.end_headers = lambda: None
        def request(path, post=False, payload=b''):
            handler.path = path
            handler.headers = {'Content-Length': str(len(payload))}
            handler.rfile, handler.wfile = io.BytesIO(payload), io.BytesIO()
            with patch.dict(sys.modules, {'card_layout': cl}):
                self.assertTrue(handler._card_layout_request(post=post))
            return handler.status
        self.assertEqual(request('/api/card_layout/4294967295'), 200)
        self.assertEqual(request('/api/card_layout/4294967295', True, b'{"sections":{"note":false}}'), 200)
        self.assertFalse(cl.get_game_layout(self.root, 4294967295)['sections']['note'])
        self.assertEqual(request('/api/card_layout/4294967295/reset', True), 200)
        self.assertEqual(request('/api/card_layout/0'), 400)
        self.assertEqual(request('/api/card_layout/1', True, b'[]'), 400)
        self.assertEqual(request('/api/card_layout/1', True, b'x' * (cl.MAX_BYTES + 1)), 413)
        self.assertEqual(request('/api/card_layout/1/reset'), 405)

    def test_translations_and_shared_plain_text_editor(self):
        languages = ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn')
        tree = ast.parse((ROOT / 'plugin/py_modules/ui_i18n.py').read_text(encoding='utf-8'))
        backend_labels = {}
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == 'update' and isinstance(node.func.value, ast.Subscript)
                    and isinstance(node.func.value.value, ast.Name) and node.func.value.value.id == 'I18N'
                    and node.args and isinstance(node.args[0], ast.Dict)):
                data = ast.literal_eval(node.args[0])
                if 'card_layout_title' in data:
                    backend_labels[ast.literal_eval(node.func.value.slice)] = data
        keys = None
        for lang in languages:
            data = json.loads((ROOT / 'i18n' / (lang + '.json')).read_text(encoding='utf-8'))
            labels = {k: v for k, v in data.items() if k.startswith('card_layout_') or k in ('hide_duplicate_playtime', 'max_visible_facts')}
            self.assertEqual(len(labels), 19)
            if keys is None:
                keys = set(labels)
            self.assertEqual(set(labels), keys)
            self.assertEqual(backend_labels[lang], labels)
            if lang not in ('ru', 'uk'):
                self.assertFalse(re.search('[\u0400-\u04ff]', json.dumps(labels, ensure_ascii=False)))
            for file, marker in [('plugin/dist/index.js', 'Object.assign(I18N['), ('pc/bp_public_settings.js', 'Object.assign(PC_SETTINGS_TEXT[')]:
                source = (ROOT / file).read_text(encoding='utf-8')
                match = re.search(re.escape(marker + json.dumps(lang) + '], ') + r'(\{"card_layout_title"[^\n]+\})\);', source)
                self.assertIsNotNone(match)
                self.assertEqual(json.loads(match[1]), labels)
        source = (ROOT / 'plugin/dist/index.js').read_text(encoding='utf-8')
        editor = source[source.index('function CardLayoutEditor('):source.index('function TekkenWavuSettings(')]
        self.assertNotIn('innerHTML', editor)
        self.assertNotIn('eval(', editor)
        self.assertIn('card.layout_sections?.achievements !== false', source)

    def test_built_packages_include_module(self):
        fixtures = load('layout_build_fixtures', 'tests/test_pc_build.py')
        fixtures.create_fixture(self.root)
        target = self.root / 'plugin/py_modules/card_layout.py'
        target.write_bytes((ROOT / 'plugin/py_modules/card_layout.py').read_bytes())
        for tool, entry in [('build_deck_zip', 'Continue/py_modules/card_layout.py'),
                            ('build_pc_zip', 'Continue/plugin/py_modules/card_layout.py')]:
            builder = load('layout_' + tool, 'tools/' + tool + '.py')
            archive, _ = builder.build(self.root, '0.1.0')
            with zipfile.ZipFile(archive) as zipped:
                self.assertEqual(zipped.read(entry), target.read_bytes())

    def test_layout_presets_preserve_custom_facts_and_validate(self):
        cl.set_game_layout(self.root, 367520, {
            'fact_order': ['geo', 'masks'],
            'custom_facts': [{'label': 'Boss', 'value': 'Hornet'}],
        })
        compact = cl.apply_layout_preset(self.root, 367520, 'compact')
        self.assertFalse(compact['sections']['objective'])
        self.assertFalse(compact['sections']['screenshot'])
        self.assertTrue(compact['sections']['place'])
        self.assertEqual(compact['custom_facts'][0]['label'], 'Boss')
        self.assertEqual(compact['fact_order'], ['geo', 'masks'])

        story = cl.apply_layout_preset(self.root, 367520, 'story')
        self.assertTrue(story['sections']['objective'])
        self.assertFalse(story['sections']['achievements'])

        comp = cl.apply_layout_preset(self.root, 367520, 'completionist')
        self.assertTrue(all(comp['sections'].values()))

        with self.assertRaises(ValueError):
            cl.apply_layout_preset(self.root, 367520, 'nonexistent')


if __name__ == '__main__':
    unittest.main()
