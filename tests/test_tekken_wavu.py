"""Offline Wavu privacy, parser, cache, wiring and release tests; synthetic IDs only."""
import ast
import asyncio
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))
import tekken_wavu as wavu
import ui_i18n

ID = 'TEST1234ABCD'
SETTINGS = {'tekken_wavu_enabled': True, 'tekken_id': 'TEST-1234-ABCD'}
STAMP = 1700000000
LANGUAGES = ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn')


def profile():
    rows = ''.join('<tr><td><time datetime="'+str(STAMP-i)+'">recent</time></td>'
                   '<td>'+('WIN' if i < 31 else 'LOSE')+'</td>'
                   '<td>Fixture opponent</td></tr>' for i in range(50))
    return ('<html><h2>Ratings</h2><table>'
            '<tr><td>Jin</td><td>μ 1742</td><td>σ² 45</td><td>1,200 games</td></tr>'
            '<tr><td>Paul</td><td>μ 1900</td><td>σ² 30</td><td>10 games</td></tr>'
            '</table><h2>Replays</h2><table>'+rows+'</table></html>').encode()


def replays():
    return json.dumps([
        {'battle_at': STAMP-1, 'battle_type': 2, 'p1_polaris_id': ID,
         'p1_rank': 20, 'p1_power': 180000, 'p1_chara_id': 6},
        {'battle_at': STAMP, 'battle_type': 2, 'p2_polaris_id': ID,
         'p2_rank': 21, 'p2_power': 185400, 'p2_chara_id': 6,
         'p1_name': 'Fixture opponent'},
        {'battle_at': STAMP, 'battle_type': 1, 'p1_polaris_id': ID, 'p1_rank': 29},
    ]).encode()


def fixture_fetcher(url, limit, timeout):
    assert timeout == 12
    assert url.startswith(wavu.BASE_URL)
    return profile() if '/player/' in url else replays()


def load_tool(name):
    spec = importlib.util.spec_from_file_location('wavu_test_'+name, ROOT/'tools'/(name+'.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class WavuTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='wavu-test-')
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.fetch = Mock(side_effect=fixture_fetcher)

    def card(self, settings=None, **kwargs):
        return wavu.build_tekken_card(1778820, SETTINGS if settings is None else settings,
                                      self.directory, fetcher=self.fetch, **kwargs)

    def test_strict_opt_in_and_appid_zero_requests(self):
        for settings in ({}, {'tekken_id': ID}, {'tekken_wavu_enabled': True},
                         {'tekken_wavu_enabled': True, 'tekken_id': ''},
                         {**SETTINGS, 'tekken_wavu_enabled': 1},
                         {**SETTINGS, 'tekken_wavu_enabled': 'true'},
                         {**SETTINGS, 'sfw_mode': True, 'sfw_hidden_appids': 5}):
            with self.subTest(settings=settings):
                self.assertIsNone(self.card(settings))
        for appid in (0, None, 'broken', 1778821):
            self.assertIsNone(wavu.build_tekken_card(appid, SETTINGS, self.directory, fetcher=self.fetch))
        self.fetch.assert_not_called()
        self.assertFalse((self.directory/'tekken_wavu_cache.json').exists())

    def test_normalization_is_ascii_exact_and_preserves_case(self):
        self.assertEqual(wavu.normalize_polaris_id(' TEST-1234-ABCD '), ID)
        self.assertEqual(wavu.normalize_polaris_id('TeSt1234AbCd'), 'TeSt1234AbCd')
        invalid = [None, 12, [], {}, '', '../TEST1234ABCD', 'TEST/1234ABCD',
                   'TEST1234ABCD?', 'TEST1234ABCD#', 'TEST1234ABCD&', 'TEST1234ABC',
                   'TEST1234ABCDE', 'ＴＥＳＴ1234ABCD', 'TEST1234ABCД', 'TEST1234ABC\n',
                   'TEST_1234_ABCD', 'TEST\t1234ABCD', ' '*25+ID]
        for value in invalid:
            with self.subTest(value=value):
                self.assertIsNone(wavu.normalize_polaris_id(value))
                self.assertIsNone(self.card({**SETTINGS, 'tekken_id': value}))
        self.fetch.assert_not_called()

    def test_parsed_card_all_languages_and_cache(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                card = self.card(language=language)
                self.assertIsNotNone(card)
                self.assertEqual(card['place'], 'Jin · Fujin')
                self.assertEqual({f['id']: f['value'] for f in card['facts']}, {
                    'tekken_rank': 'Fujin', 'tekken_power': {'ru': '185\u00a0400', 'uk': '185\u00a0400', 'en': '185,400', 'zh-cn': '185,400'}.get(language, '185.400'),
                    'tekken_rating': '1742 ±45', 'tekken_matches': '62% (31/50)'})
                self.assertIn('Wavu Wank', card['detail'])
                self.assertFalse(card['stale'])
                if language not in ('ru', 'uk'):
                    self.assertIsNone(re.search('[\u0400-\u04ff]', json.dumps(card, ensure_ascii=False)))
                self.assertNotIn(ID, json.dumps(card))
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(self.fetch.call_args_list[1].args[0], wavu.BASE_URL+'/api/replays?before='+str(STAMP))
        cache = (self.directory/'tekken_wavu_cache.json').read_text(encoding='utf-8')
        self.assertNotIn('Fixture opponent', cache)
        self.assertFalse(list(self.directory.glob('*.tmp')))

    def test_cache_expires_and_failure_backs_off_with_stale(self):
        with patch.object(wavu.time, 'time', return_value=10000):
            self.assertIsNotNone(self.card())
        self.fetch.side_effect = OSError('offline')
        with patch.object(wavu.time, 'time', return_value=11799):
            self.assertFalse(self.card()['stale'])
        self.assertEqual(self.fetch.call_count, 2)
        with patch.object(wavu.time, 'time', return_value=11800):
            self.assertTrue(self.card()['stale'])
            self.assertTrue(self.card()['stale'])
        self.assertEqual(self.fetch.call_count, 3)
        self.assertNotIn('offline', json.dumps(self.card()))

    def test_no_cache_failure_and_malformed_payloads_fail_closed(self):
        for html, api in [(b'<html>Error</html>', replays()), (b'\xff', replays()),
                          (profile(), b'{invalid'), (profile(), b'{}'), (profile(), b'[null]')]:
            with self.subTest(html=html[:20], api=api[:20]):
                cache = self.directory/'tekken_wavu_cache.json'
                cache.unlink(missing_ok=True)
                wavu._ATTEMPTS.clear()
                self.fetch.side_effect = [html, api]
                self.assertIsNone(self.card())

    def test_sfw_is_checked_before_fetch_even_with_cached_profile(self):
        self.assertIsNone(self.card({**SETTINGS, 'sfw_mode': True, 'sfw_hidden_appids': [1778820]}))
        self.assertIsNone(self.card({**SETTINGS, 'sfw_mode': True, 'sfw_hidden_appids': ['1778820']}))
        self.fetch.assert_not_called()
        self.assertIsNotNone(self.card({**SETTINGS, 'sfw_mode': False, 'sfw_hidden_appids': [1778820]}))

    def test_revocation_between_requests_skips_replay_request(self):
        consent = Mock(side_effect=[True, False, False])
        self.assertIsNone(self.card(consent_check=consent))
        self.assertEqual(self.fetch.call_count, 1)

    def test_manual_refresh_is_throttled(self):
        with patch.object(wavu.time, 'time', return_value=10000):
            self.card()
            self.card(force=True)
        self.assertEqual(self.fetch.call_count, 2)
        with patch.object(wavu.time, 'time', return_value=10060):
            self.card(force=True)
        self.assertEqual(self.fetch.call_count, 4)

    def test_unknown_rank_and_nonmatching_window_never_invent_rank(self):
        rows = json.loads(replays())
        rows[1]['p2_rank'] = 35
        self.fetch.side_effect = [profile(), json.dumps(rows).encode()]
        card = self.card()
        self.assertEqual(card['facts'][0]['value'], 'God of Destruction +6')
        self.assertEqual(wavu.parse_replays(replays(), 'MOCK1234ABCD', STAMP), {})
        self.assertEqual(wavu.parse_replays(replays(), ID, STAMP+1000), {})

    def test_html_does_not_count_opponent_names_or_footer(self):
        html = profile().replace(b'<td>Fixture opponent</td>', b'<td>WIN fixture</td>')
        html += b'<h2>Footer</h2><table><tr><td>WIN</td></tr></table>'
        data = wavu.parse_profile(html)
        self.assertEqual((data['wins'], data['matches']), (31, 50))
        self.assertEqual(data['last_replay_at'], STAMP)

    def test_score_header_is_used_and_score_may_precede_result(self):
        html = profile().replace(b'<h2>Replays</h2><table>',
            b'<h2>Replays</h2><table><tr><th>When</th><th>Score</th><th>Opponent</th></tr>')
        html = html.replace(b'<td>WIN</td>', b'<td>3 - 1 WIN</td>')
        html = html.replace(b'<td>Fixture opponent</td>', b'<td>WIN</td>')
        data = wavu.parse_profile(html)
        self.assertEqual((data['wins'], data['matches']), (31, 50))

    def test_concurrent_callers_share_one_sequential_refresh(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            cards = list(pool.map(lambda _: self.card(), range(4)))
        self.assertTrue(all(card is not None for card in cards))
        self.assertEqual(self.fetch.call_count, 2)

    def test_readonly_cache_directory_still_throttles_network(self):
        with patch.object(wavu, '_write_cache', side_effect=OSError('readonly')):
            self.assertIsNotNone(self.card())
            self.assertIsNone(self.card())
        self.assertEqual(self.fetch.call_count, 2)

    def test_unknown_characters_use_numeric_fallback(self):
        self.assertEqual(wavu.character_name(999), '#999')
        self.assertEqual(wavu.character_name(10), 'Jack-8')
        html = profile().replace(b'<td>Jin</td>', b'<td>#999</td>')
        self.assertEqual(wavu.parse_profile(html)['character'], '#999')

    def test_missing_replay_time_omits_rank_without_api_call(self):
        self.fetch.side_effect = lambda *a, **k: profile().replace(b'datetime=', b'unknown=')
        card = self.card()
        self.assertIsNotNone(card)
        self.assertEqual([f['id'] for f in card['facts']], ['tekken_rating', 'tekken_matches'])
        self.assertEqual(self.fetch.call_count, 1)

    def test_oversized_injected_fetcher_rejected(self):
        self.fetch.side_effect = lambda *a, **k: b'x'*(wavu.MAX_HTML_BYTES+1)
        self.assertIsNone(self.card())

    def test_url_and_redirect_policy(self):
        urls = ['https://example.invalid/player/'+ID, 'http://wank.wavu.wiki/player/'+ID,
                'https://wank.wavu.wiki.evil.invalid/player/'+ID,
                'https://user@wank.wavu.wiki/player/'+ID,
                'https://wank.wavu.wiki:443/player/'+ID, wavu.BASE_URL+'/player/../api',
                wavu.BASE_URL+'/api/replays?before=1&next=bad']
        with patch.object(wavu.urllib.request, 'build_opener') as opener:
            for url in urls:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    wavu.fetch_url(url, 100)
            opener.assert_not_called()
        for url in [wavu.BASE_URL+'/player/'+ID, 'https://example.invalid/']:
            with self.assertRaises(ValueError):
                wavu._NoRedirect().redirect_request(None, None, 302, '', {}, url)

    def test_bounded_transport_including_compression(self):
        url = wavu.BASE_URL+'/player/'+ID
        for encoding in ('identity', 'gzip', 'deflate'):
            payload = b'fixture'
            encoded = gzip.compress(payload) if encoding == 'gzip' else zlib.compress(payload) if encoding == 'deflate' else payload
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.geturl.return_value = url
            response.headers = {'Content-Encoding': encoding}
            response.read.return_value = encoded
            opener = Mock()
            opener.open.return_value = response
            with patch.object(wavu.urllib.request, 'build_opener', return_value=opener):
                self.assertEqual(wavu.fetch_url(url, 100), payload)
                response.read.assert_called_once_with(101)
                self.assertEqual(opener.open.call_args.kwargs['timeout'], 12)
                response.read.return_value = gzip.compress(b'x'*1000) if encoding == 'gzip' else zlib.compress(b'x'*1000) if encoding == 'deflate' else b'x'*101
                with self.assertRaises(ValueError):
                    wavu.fetch_url(url, 100)

    def test_icons_are_original_white_rgba_and_registered_on_both_platforms(self):
        manifest = json.loads((ROOT/'plugin/assets/game_icons/manifest.json').read_text(encoding='utf-8'))
        for key, relative in manifest['1778820'].items():
            image = (ROOT/'plugin/assets/game_icons'/relative).read_bytes()
            self.assertEqual(struct.unpack('>IIBBBBB', image[16:29]), (256, 256, 8, 6, 0, 0, 0))
            offset, compressed = 8, b''
            while offset < len(image):
                size = struct.unpack('>I', image[offset:offset+4])[0]
                if image[offset+4:offset+8] == b'IDAT':
                    compressed += image[offset+8:offset+8+size]
                offset += size+12
            pixels = zlib.decompress(compressed)
            alphas = []
            for y in range(256):
                row = pixels[y*1025+1:(y+1)*1025]
                for i in range(0, len(row), 4):
                    r,g,b,a = row[i:i+4]
                    if a:
                        self.assertEqual((r,g,b), (255,255,255))
                    alphas.append(a)
            self.assertIn(0, alphas)
            self.assertIn(255, alphas)
            self.assertTrue(any(0 < a < 255 for a in alphas))
        from public_game_assets import seed_game_icons
        seed_game_icons(ROOT/'plugin/assets/game_icons', self.directory)
        seeded = json.loads((self.directory/'icons/manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(seeded['1778820'], manifest['1778820'])

    def test_localization_keys_have_parity_in_all_surfaces(self):
        shown = {'tekken_wavu_title', 'tekken_wavu_source', 'tekken_wavu_stale'}
        keys = shown | {'tekken_wavu_' + key for key in ('enabled', 'id', 'privacy', 'refresh', 'unavailable')}
        for language in LANGUAGES:
            self.assertEqual({k for k in ui_i18n.I18N[language] if k.startswith('tekken_wavu_')}, shown)
            labels = json.loads((ROOT/'plugin/py_modules/ddsaves/data/_labels.json').read_text(encoding='utf-8'))['labels']
            for key in ('tekken_rank', 'tekken_power', 'tekken_rating', 'tekken_matches'):
                self.assertTrue(labels[key][language].strip())
            for filename, table in [('plugin/dist/index.js','I18N'), ('pc/bp_public_settings.js','PC_SETTINGS_TEXT')]:
                source = (ROOT/filename).read_text(encoding='utf-8')
                match = re.search(r'Object.assign\('+table+r'\["'+language+r'"\], (\{"tekken_wavu_title":[^\n]+\})\);', source)
                self.assertIsNotNone(match)
                self.assertEqual(set(json.loads(match[1])), keys)

    def test_shared_deck_pc_controls_never_query_on_edit_or_disabled(self):
        result = subprocess.run(['node', str(ROOT/'tests/deck/tekken_wavu_settings.cjs'), str(ROOT)],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_backend_defaults_validation_and_pc_rpc_inheritance(self):
        tree = ast.parse((ROOT/'plugin/main.py').read_text(encoding='utf-8'))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') in ('DEFAULTS','STANDALONE_DEFAULTS') for t in node.targets):
                defaults = ast.literal_eval(node.value)
                self.assertIs(defaults['tekken_wavu_enabled'], False)
                self.assertEqual(defaults['tekken_id'], '')
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Plugin')
        names = {'_valid_setting', 'set_setting', '_tekken_card', 'refresh_tekken_wavu'}
        cls.body = [n for n in cls.body if getattr(n,'name','') in names]
        env = {'tekken_wavu': wavu, 'asyncio': asyncio, 'DATA': str(self.directory), 'ui_i18n': ui_i18n,
               '_read_json': lambda p: dict(SETTINGS), '_settings_io_lock': threading.RLock()}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), 'shipped wavu wiring', 'exec'), env)
        plugin = env['Plugin']()
        for value in (1, 'true', None):
            self.assertFalse(plugin._valid_setting('tekken_wavu_enabled', value, True))
        self.assertTrue(plugin._valid_setting('tekken_id', ' TEST-1234-ABCD ', True))
        self.assertFalse(plugin._valid_setting('tekken_id', '../invalid', True))
        plugin.get_settings = Mock(side_effect=None)
        async def disabled(): return {}
        plugin.get_settings = disabled
        with patch.object(wavu, 'build_tekken_card') as build:
            self.assertEqual(asyncio.run(plugin.refresh_tekken_wavu()), {'ok': False, 'stale': False})
            build.assert_not_called()
        source = (ROOT/'pc/gamehub_bp.py').read_text(encoding='utf-8')
        self.assertIn("'refresh_tekken_wavu'", source)
        self.assertIn('await super().get_card(appid, name)', source)

    def test_both_zip_builders_include_module_and_four_icons(self):
        spec = importlib.util.spec_from_file_location('wavu_pc_fixture', ROOT/'tests/test_pc_build.py')
        fixtures = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixtures)
        root = self.directory/'release'
        fixtures.create_fixture(root)
        module = root/'plugin/py_modules/tekken_wavu.py'
        module.write_bytes((ROOT/'plugin/py_modules/tekken_wavu.py').read_bytes())
        for image in (ROOT/'plugin/assets/game_icons/1778820').glob('*.png'):
            target = root/'plugin/assets/game_icons/1778820'/image.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(image.read_bytes())
        for builder, prefix in [('build_deck_zip','Continue/'), ('build_pc_zip','Continue/plugin/')]:
            archive, _ = load_tool(builder).build(root, '0.0.1')
            with zipfile.ZipFile(archive) as zipped:
                self.assertEqual(zipped.read(prefix+'py_modules/tekken_wavu.py'), module.read_bytes())
                for key in ('rank', 'power', 'rating', 'matches'):
                    name = 'assets/game_icons/1778820/tekken_'+key+'.png'
                    self.assertEqual(zipped.read(prefix+name), (root/'plugin'/name).read_bytes())

    def test_get_card_and_settings_use_actual_consent_and_preserve_save_priority(self):
        tree = ast.parse((ROOT/'plugin/main.py').read_text(encoding='utf-8'))
        defaults = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id in ('DEFAULTS', 'STANDALONE_DEFAULTS')}
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Plugin')
        methods = {'get_settings', '_get_settings', 'set_setting', '_valid_setting', '_tekken_card',
                   'refresh_tekken_wavu', 'get_card'}
        cls.body = [n for n in cls.body if getattr(n, 'name', '') in methods]
        env = {**defaults, 'tekken_wavu': wavu, 'asyncio': asyncio, 'DATA': str(self.directory),
               'ui_i18n': ui_i18n, 'os': os, 'valid_appid': lambda x: isinstance(x, (str,int)),
               '_settings_io_lock': threading.RLock(),
               '_read_json': lambda p: json.loads(Path(p).read_text(encoding='utf-8')),
               'deck_saves': types.SimpleNamespace(READERS={}, EDITION_OF={}),
               'scene_packs': types.SimpleNamespace(media=lambda *a: []),
               'hubcard': types.SimpleNamespace(block_from_save=lambda s: {'title': s['place']})}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), 'shipped card wiring', 'exec'), env)
        plugin = env['Plugin']()
        settings_file = self.directory/'settings.json'
        plugin._is_standalone = lambda: False
        plugin._settings_path = lambda: str(settings_file)
        plugin._write_settings = lambda s: settings_file.write_text(json.dumps(s), encoding='utf-8')
        plugin._adult_game = lambda appid, s, cache=None: appid in s.get('sfw_hidden_appids', [])
        plugin._about_cache_async = AsyncMock(return_value={})
        plugin._shortcut_userdata_dirs = lambda: []
        plugin._hub_index = lambda: {}
        plugin._apply_icons = Mock()
        plugin._read_card_save = AsyncMock(return_value=None)
        plugin._resume_notes = types.SimpleNamespace(get_entry=lambda _: {'note':'', 'controls':''})
        async def scenario():
            await plugin.set_setting('universal_steam_facts', False)
            self.assertIsNone((await plugin.get_card(1778820))['source'])
            await plugin.set_setting('tekken_wavu_enabled', True)
            self.assertIsNone((await plugin.get_card(1778820))['source'])
            self.fetch.assert_not_called()
            result = await plugin.set_setting('tekken_id', ' TEST-1234-ABCD ')
            self.assertEqual(result['tekken_id'], ID)
            self.assertEqual((await plugin.get_card(1778820))['source'], 'wavu')
            self.assertEqual(self.fetch.call_count, 2)
            await plugin.set_setting('tekken_wavu_enabled', False)
            self.assertIsNone((await plugin.get_card(1778820))['source'])
            await plugin.set_setting('tekken_id', '')
            self.assertEqual((await plugin.get_settings())['tekken_id'], '')
            await plugin.set_setting('tekken_id', ID)
            await plugin.set_setting('tekken_wavu_enabled', True)
            plugin._read_card_save.return_value = {'save': {'place':'Fixture stage'}, 'facts': []}
            with patch.object(wavu, 'build_tekken_card') as build:
                self.assertEqual((await plugin.get_card(1778820))['source'], 'deck')
                build.assert_not_called()
            plugin._read_card_save.return_value = None
            await plugin.set_setting('sfw_hidden_appids', [1778820])
            await plugin.set_setting('sfw_mode', True)
            self.assertTrue((await plugin.get_card(1778820))['sfw_hidden'])
            self.assertEqual(self.fetch.call_count, 2)
        with patch.object(wavu, 'fetch_url', self.fetch):
            asyncio.run(scenario())


if __name__ == '__main__':
    unittest.main()
