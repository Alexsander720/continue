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


def test_unhashable_reader_fact_ids_are_normalized(tmp_path):
    for raw_id in ([], {}):
        result = cl.apply_card_layout({'facts': [{'id': raw_id, 'icon': 'star', 'value': '7'}]}, 1, tmp_path)
        assert result['facts'][0]['value'] == '7'
        assert isinstance(result['facts'][0]['id'], str)


def test_security_reader_achievement_groups_respect_section_and_secrets(tmp_path):
    card = {'facts': [
        {'id': 'episode_left', 'groups': [{'kind': 'ach', 'label': 'Goals', 'people': [
            {'key': 'secret', 'name': 'Secret name', 'condition': 'Secret detail', 'hidden': True, 'unlocked': False},
            {'key': 'earned', 'name': 'Earned name', 'hidden': True, 'unlocked': True}]}]},
        {'id': 'chapter_achievements', 'groups': [{'kind': 'ach', 'people': [{'key': 'goal', 'name': 'Goal'}]}]},
        {'id': 'pocket', 'groups': [{'kind': 'items', 'people': [{'key': 'key', 'name': 'Key'}]}]}]}
    enabled = cl.apply_card_layout(card, 42, tmp_path, {'card_details': 'all'})
    assert 'Secret name' not in json.dumps(enabled)
    assert 'Earned name' in json.dumps(enabled)
    cl.set_game_layout(tmp_path, 42, {'sections': {'achievements': False}})
    disabled = cl.apply_card_layout(card, 42, tmp_path, {'card_details': 'all'})
    assert [f['id'] for f in disabled['facts']] == ['pocket']
    assert not any(f['id'] in ('episode_left', 'chapter_achievements') for f in disabled['available_facts'])


def test_security_mixed_groups_and_malformed_achievements(tmp_path):
    card = {'facts': [
        {'id': 'mixed', 'groups': [{'kind': 'ach', 'people': None},
                                  {'kind': 'items', 'people': [{'name': 'Key'}]}]},
        {'id': 'secret_goal', 'section': 'achievements', 'hidden': True, 'value': 'Spoiler'}]}
    enabled = cl.apply_card_layout(card, 42, tmp_path, {'card_details': 'all'})
    assert 'Spoiler' not in json.dumps(enabled)
    assert enabled['facts'][0]['groups'][0]['people'] == []
    cl.set_game_layout(tmp_path, 42, {'sections': {'achievements': False}})
    disabled = cl.apply_card_layout(card, 42, tmp_path, {'card_details': 'all'})
    assert disabled['facts'][0]['groups'] == [{'kind': 'items', 'people': [{'name': 'Key'}]}]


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

    def shown(self, facts, settings=None, layout=None):
        cl.set_game_layout(self.root, 1, layout or {})
        card = cl.apply_card_layout({'facts': facts}, 1, self.root, settings)
        self.assertEqual([f['id'] for f in card['available_facts'] if not f['hidden']], [f['id'] for f in card['facts']])
        self.assertEqual(len(card['available_facts']), len(facts) + len((layout or {}).get('custom_facts', [])))
        self.assertFalse(any('extra' in f for f in card['facts']))
        return [f['id'] for f in card['facts']], card['card_details']

    def test_how_much_a_card_shows(self):
        facts = [{'id': 'play_time', 'value': '9 h'}, {'id': 'level', 'value': '5'}, {'id': 'gold', 'value': '1', 'extra': True},
                 {'id': 'relics', 'value': '3 / 9'}, {'id': 'boss', 'value': '1'}, {'id': 'maps', 'value': '2'}]
        main = ['level', 'relics', 'boss', 'maps']
        self.assertEqual(self.shown(facts), (main, 'main'), 'the time and what a reader calls extra wait for the player')
        self.assertEqual(self.shown(facts, {'card_details': 'few'}), (main[:3], 'few'))
        everything = [f['id'] for f in facts]
        self.assertEqual(self.shown(facts, {'card_details': 'all'}), (everything, 'all'))
        # One game may differ from the rest, and a field switched by hand wins over both.
        self.assertEqual(self.shown(facts, {'card_details': 'all'}, {'details': 'few'}), (main[:3], 'few'))
        self.assertEqual(self.shown(facts, {}, {'shown_facts': ['play_time', 'gold'], 'hidden_facts': ['level']})[0],
                         ['play_time', 'gold', 'relics', 'boss', 'maps'])
        self.assertEqual(self.shown(facts, {'card_details': 'all'}, {'hidden_facts': ['gold']})[0], [x for x in everything if x != 'gold'])
        self.assertEqual(self.shown(facts, {'card_details': 'few'}, {'custom_facts': [{'id': 'custom_1', 'label': 'Runs', 'value': '3'}]})[0],
                         [*main[:3], 'custom_1'], "the player's own field is always there")

    def test_a_card_is_never_left_with_nothing_to_say(self):
        extra = [{'id': key, 'value': '1', 'extra': True} for key in ('hands', 'wins', 'progress')]
        self.assertEqual(self.shown(extra)[0], ['hands', 'wins'])
        self.assertEqual(self.shown([{'id': 'level', 'value': '1'}, *extra])[0], ['level', 'hands'])
        self.assertEqual(self.shown([{'id': 'play_time', 'value': '9 h'}])[0], ['play_time'], 'the time is all this save has')

    def test_only_known_choices_are_stored(self):
        clean = cl.sanitize_layout({'details': 'most', 'shown_facts': ['a', 'a', 'Not an id!', 7], 'hidden_facts': 'x'})
        self.assertEqual((clean['details'], clean['shown_facts'], clean['hidden_facts']), (None, ['a'], []))
        self.assertEqual(cl.sanitize_layout({'details': 'few'})['details'], 'few')

    def test_reset_keeps_the_fields_the_player_wrote(self):
        own = {'id': 'custom_1', 'label': 'Runs', 'value': '3'}
        cl.set_game_layout(self.root, 1, {'hidden_facts': ['silver', 'custom_1'], 'fact_order': ['custom_1'],
                                          'sections': {'place': False}, 'custom_facts': [own]})
        self.assertEqual(cl.reset_game_layout(self.root, 1), {**cl.default_layout(), 'custom_facts': [own]})
        self.assertEqual(cl.get_game_layout(self.root, 1)['custom_facts'], [own])

    def test_settings_name_every_field_in_words(self):
        """A panel of counters used to be offered as "gow_favors: "."""
        groups = [{'kind': 'fav', 'label': 'Condition', 'people': []}, {'kind': 'items', 'label': 'In your pocket \u00b7 2', 'people': []}]
        facts = [{'id': 'condition', 'groups': groups}, {'id': 'pocket', 'groups': [{'label': 'Left in the episode \u00b7 1'}]},
                 {'id': 'silver', 'label': 'Silver', 'value': 0}, {'id': 'rank', 'value': 'Gold'},
                 {'id': 'alive_count', 'label': 'Alive', 'value': '8 / 8'}, {'id': 'cast', 'label': 'Cast', 'people': [{'key': 'sam'}]}]
        rows = cl.apply_card_layout({'facts': facts}, 1, self.root)['available_facts']
        self.assertEqual([(r['label'], r['value']) for r in rows],
                         [('Condition, In your pocket', ''), ('Left in the episode', ''), ('Silver', '0'), ('Gold', ''), ('Alive', '8 / 8'), ('Cast', '')])
        self.assertEqual([r['id'] for r in rows if r['people']], ['alive_count', 'cast'])

    def test_the_settings_say_what_a_panel_holds(self):
        def inside(*groups, **fact):
            rows = cl.apply_card_layout({'facts': [{'id': 'a', 'groups': list(groups), **fact}]}, 1, self.root)['available_facts']
            return rows[0].get('inside')
        cell = lambda name, done, value='': {'name': name, 'done': done, 'total': 1, 'value': value}
        self.assertEqual(inside({'kind': 'fav', 'label': 'Finds', 'people': [cell('Ravens', 41, '41/48'), cell('Lore', 0, '0/80')]}),
                         'Ravens 41/48 \u00b7 Lore 0/80')
        self.assertEqual(inside({'kind': 'fav', 'label': 'Hats \u00b7 2/9', 'people': [cell('Rain hat', 1), cell('Tin can', 1)]}), 'Rain hat \u00b7 Tin can')
        self.assertEqual(inside({'kind': 'fav', 'label': 'Level', 'people': [cell('Crystal', 1), cell('Gem', 0)]}), '1 / 2', 'a missing thing is not named')
        self.assertEqual(inside({'kind': 'items', 'label': 'Pocket', 'people': [{'name': 'key'}, {'name': 'coin', 'value': '\u00d72'}]}), 'key \u00b7 coin \u00d72')
        self.assertEqual(inside({'kind': 'ach', 'label': 'Left', 'people': [{'ach_key': 'x', 'name': 'Secret'}] * 3}), '3', 'hidden achievements keep their names')
        long = inside({'kind': 'fav', 'label': 'Many', 'people': [cell('A long name of a thing', n, str(n)) for n in range(1, 40)]})
        self.assertTrue(long.endswith(' \u2026') and len(long) <= 162, long)
        for broken in ({'people': None}, {'people': ['x', None]}, {}, None, {'kind': 'fav', 'people': []}):
            self.assertIsNone(inside(broken))
        self.assertIsNone(inside({'kind': 'fav', 'label': 'B', 'people': [cell('A', 1, '1')]}, value='5'), 'a value speaks for itself')

    def test_every_extra_line_of_a_reader_exists(self):
        """A misspelt id in `extra` would leave the line on the card for everybody."""
        import ast
        seen = 0
        for path in sorted((ROOT / 'plugin/py_modules/ddsaves').glob('*.py')):
            source = path.read_text(encoding='utf-8')
            if path.name.startswith('_') or 'extra=' not in source:
                continue
            tree = ast.parse(source)
            named = {node.targets[0].id: node.value for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
            for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
                for word in (w for w in call.keywords if w.arg == 'extra'):
                    value = named.get(word.value.id, word.value) if isinstance(word.value, ast.Name) else word.value
                    for ident in (n.value for n in ast.walk(value) if isinstance(n, ast.Constant) and isinstance(n.value, str)):
                        seen += 1
                        self.assertGreaterEqual(len(re.findall(rf"""['"]{re.escape(ident)}['"]""", source)), 2, (path.name, ident))
        self.assertGreater(seen, 30)

    def test_play_time_of_every_reader_can_be_dropped(self):
        """Each reader names the clock of the save in its own way; the switches must know all of them."""
        import ddsaves._common as common
        names = common.labels()['legacy']
        found = set()
        for path in sorted((ROOT / 'plugin/py_modules/ddsaves').glob('*.py')):
            source = path.read_text(encoding='utf-8')
            for label, tail in re.findall(r"""fact\(\s*['"]clock['"]\s*,\s*['"]([^'"]+)['"]([^\n]*)""", source):
                own = re.search(r"""\bid\s*=\s*['"](\w+)['"]""", tail)
                found.add((path.name, own[1] if own else names[label]))
            found |= {(path.name, ident) for ident in re.findall(r"""sfact\(\s*['"](\w+)['"]\s*,\s*['"]clock['"]""", source)}
        # A clock is also drawn next to a record and to the run in progress: neither is the time spent in the game.
        found = {(name, ident) for name, ident in found if ident not in ('best_time', 'run_time')}
        self.assertGreaterEqual(len(found), 8)
        self.assertEqual([row for row in sorted(found) if row[1] not in cl.PLAYTIME_FACT_IDS], [])

    def test_missing_malformed_and_fallback_ids(self):
        for card in (None, [], {}, {'facts': None}, {'facts': ['bad', None]}):
            self.assertEqual(cl.apply_card_layout(card, 1, self.root)['facts'], [])
        card = {'facts': [{'icon': 'coins', 'label': 'Silver', 'value': 0}, {'icon': 'map', 'value': 'Alfheim'}]}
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

    def test_deep_json_renders_defaults_but_refuses_all_writes(self):
        card = {'facts': [{'id': 'level', 'value': '9'}]}
        expected = cl.apply_card_layout(card, 1, self.root)
        path = self.root / 'card_layout.json'
        damaged = b'{"1":' + b'[' * 100000 + b'0' + b']' * 100000 + b'}'
        self.assertLess(len(damaged), cl.MAX_BYTES)
        with self.assertRaises(RecursionError):
            json.loads(damaged)
        path.write_bytes(damaged)
        for appid in (1, 2):
            self.assertEqual(cl.apply_card_layout(card, appid, self.root), expected)
            with self.assertRaisesRegex(ValueError, '^Invalid layout file$'):
                cl.get_game_layout(self.root, appid)
            with self.assertRaisesRegex(ValueError, '^Invalid layout file$'):
                cl.set_game_layout(self.root, appid, {})
            with self.assertRaisesRegex(ValueError, '^Invalid layout file$'):
                cl.reset_game_layout(self.root, appid)
            self.assertEqual(path.read_bytes(), damaged)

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
               'deck_saves': types.SimpleNamespace(READERS={}, EDITION_OF={}), 'hubcard': None,
               'scene_packs': types.SimpleNamespace(media=lambda *a: [])}
        cls = methods('plugin/main.py', 'Plugin', {'get_card', 'get_card_layout', 'set_card_layout', 'reset_card_layout', '_valid_setting'}, env)
        plugin = cls()
        async def settings():
            return {'universal_steam_facts': False}
        async def save(appid, places):
            return None
        async def about_cache():
            return {}
        plugin.get_settings = settings
        plugin._read_card_save = save
        plugin._about_cache_async = about_cache
        plugin._shortcut_userdata_dirs = lambda: []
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
        for value in cl.DETAILS:
            self.assertTrue(cls._valid_setting('card_details', value, True))
        for value in (True, 3, None, '', 'most'):
            self.assertFalse(cls._valid_setting('card_details', value, True))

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
        source = (ROOT / 'plugin/dist/index.js').read_text(encoding='utf-8')
        keys = None
        for lang in languages:
            match = re.search(re.escape('Object.assign(I18N[' + json.dumps(lang) + '], ') + r'(\{"card_layout_title"[^\n]+\})\);', source)
            self.assertIsNotNone(match)
            labels = json.loads(match[1])
            self.assertEqual(len(labels), 23)
            self.assertTrue(all(isinstance(text, str) and text.strip() for text in labels.values()))
            if keys is None:
                keys = set(labels)
            self.assertEqual(set(labels), keys)
            if lang not in ('ru', 'uk'):
                self.assertFalse(re.search('[\u0400-\u04ff]', json.dumps(labels, ensure_ascii=False)))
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


if __name__ == '__main__':
    unittest.main()
