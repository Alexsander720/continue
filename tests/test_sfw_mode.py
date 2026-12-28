"""SFW behavior using cached synthetic Steam metadata; no games or network."""
import asyncio
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))


@pytest.mark.parametrize('metadata,expected', [
    ({'content_descriptors': {'ids': [3]}}, True),
    ({'content_descriptors': {'ids': [4]}}, True),
    ({'content_descriptors': {'ids': [1, 2, 5]}}, False),
    ({'content_descriptors': {'ids': ['4']}}, True),
    ({'is_adult': True}, True), ({'adult_only': True}, True),
    ({'is_adult': 'false'}, False), ({'required_age': 18}, False),
    ({'data': {'content_descriptors': {'ids': [3]}}}, True),
    ({'content_descriptors': None}, False), ({}, False), (None, False),
])
def test_adult_metadata(metadata, expected):
    from sfw import is_adult_game
    assert is_adult_game(42, metadata, {}) is expected


@pytest.mark.parametrize('hidden,expected', [([42], True), (['42'], True), ([43], False),
                                           (None, False), ('42', False), ([True], False)])
def test_manual_hidden(hidden, expected):
    from sfw import is_adult_game
    assert is_adult_game(42, {}, {'sfw_hidden_appids': hidden}) is expected


@pytest.fixture
def backend(tmp_path, monkeypatch):
    decky = types.ModuleType('decky')
    decky.DECKY_PLUGIN_RUNTIME_DIR = str(tmp_path)
    decky.logger = types.SimpleNamespace(warning=lambda *a: None)
    monkeypatch.setitem(sys.modules, 'decky', decky)
    hltb = types.ModuleType('hltb')
    hltb.HLTB = type('HLTB', (), {})
    monkeypatch.setitem(sys.modules, 'hltb', hltb)
    spec = importlib.util.spec_from_file_location('_sfw_main', ROOT / 'plugin/main.py')
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    monkeypatch.setattr(main.Plugin, '_is_standalone', lambda self: True)
    plugin = main.Plugin()
    # Make all non-policy dependencies deterministic and side-effect free.
    async def save(*_):
        return {'save': {'place': 'Forest', 'observed_at': 1, 'progress': {}},
                'facts': [{'id': 'level', 'label': 'Level', 'value': '7'}]}
    plugin._read_card_save = save
    plugin._apply_icons = lambda *args: None
    manager = types.SimpleNamespace(media_for=lambda *args: {'loop': 'loop.webm', 'theme': 'theme.mp3'},
                                    music_files=lambda *args: {'42': 'theme.mp3', '43': 'safe.mp3'})
    plugin._media = lambda: manager
    return main, plugin, tmp_path


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('manual', [False, True])
def test_card_video_music_suppression(backend, enabled, manual):
    main, plugin, path = backend
    (path/'settings.json').write_text(json.dumps({'sfw_mode': enabled, 'sfw_hidden_appids': [42] if manual else [],
                                                 'universal_steam_facts': False}))
    (path/'about.json').write_text(json.dumps({
        '42:de': {} if manual else {'content_descriptors': {'ids': [4]}},
        '43:en': {'short': 'Safe Game', 'content_descriptors': {'ids': []}, 'is_adult': False},
    }))
    card = asyncio.run(plugin.get_card(42, 'Example'))
    files = asyncio.run(plugin.get_music_files())
    if enabled:
        assert card['sfw_hidden'] is True
        assert card['facts'] == [] and card['block'] is None and card['media'] == {}
        assert card['bg_mode'] == 'steam'
        assert '42' not in files and files['43'] == 'safe.mp3'
    else:
        assert not card.get('sfw_hidden')
        assert card['facts'][0]['value'] == '7'
        assert card['media']['loop'] == 'loop.webm'
        assert files['42'] == 'theme.mp3'


@pytest.mark.parametrize('toggle_during', ['save', 'trophies', 'session'])
@pytest.mark.parametrize('classification', ['unknown', 'adult', 'safe'])
def test_mid_read_sfw_toggle_rechecks_fail_closed_policy(backend, monkeypatch, toggle_during, classification):
    _, plugin, path = backend
    import local_trophies
    import session_delta
    import steam_local_facts
    monkeypatch.setattr(steam_local_facts, 'get_facts', lambda *a, **k: {})
    plugin._write_settings({'sfw_mode': False, 'universal_steam_facts': False})
    metadata = {} if classification == 'unknown' else {'42:en': {
        'content_descriptors': {'ids': [4] if classification == 'adult' else []}}}
    (path / 'about.json').write_text(json.dumps(metadata), encoding='utf-8')

    def toggle():
        plugin._write_settings({'sfw_mode': True, 'universal_steam_facts': False})

    async def save(*args):
        if toggle_during == 'save':
            toggle()
        return {'save': {'place': 'SYNTHETIC PRIVATE PLACE', 'observed_at': 1, 'progress': {}},
                'facts': [{'id': 'level', 'label': 'Level', 'value': '7'}]}

    def trophies(*args, **kwargs):
        if toggle_during == 'trophies':
            toggle()
        return {'total': 1, 'unlocked': 1}

    def session(*args, **kwargs):
        if toggle_during == 'session':
            toggle()
        return 'SYNTHETIC PRIVATE RECAP'

    plugin._read_card_save = save
    monkeypatch.setattr(local_trophies, 'get_trophies', trophies)
    monkeypatch.setattr(session_delta, 'observe_and_recap', session)
    card = asyncio.run(plugin.get_card(42))
    if classification == 'safe':
        assert not card.get('sfw_hidden')
        assert card['facts'] and card['block']['title'] == 'SYNTHETIC PRIVATE PLACE'
    else:
        assert card['sfw_hidden'] is True
        assert card['sfw_pending'] is (classification == 'unknown')
        assert card['adult_game'] is (classification == 'adult')
        assert card['facts'] == [] and card['block'] is None and card['media'] == {}
        assert 'SYNTHETIC PRIVATE' not in json.dumps(card)


def test_hidden_card_does_not_read_save_or_prepare_media(backend):
    _, plugin, path = backend
    (path/'settings.json').write_text(json.dumps({'sfw_mode': True, 'sfw_hidden_appids': [42]}))
    async def forbidden(*args):
        pytest.fail('Hidden games must not invoke save reader')
    plugin._read_card_save = forbidden
    plugin._media = lambda: pytest.fail('Hidden games must not query media')
    assert asyncio.run(plugin.get_card(42))['sfw_hidden']
    assert asyncio.run(plugin.refresh_media(42)) == {'ok': False, 'disabled': True, 'reason': 'sfw_mode'}


def test_settings_defaults_validation_and_persistence(backend):
    main, plugin, _ = backend
    assert main.STANDALONE_DEFAULTS['sfw_mode'] is False
    assert asyncio.run(plugin.get_settings())['sfw_hidden_appids'] == []
    for key, value in [('sfw_mode', True), ('sfw_hidden_appids', [42, '43'])]:
        assert asyncio.run(plugin.set_setting(key, value))[key] == value
        assert asyncio.run(main.Plugin().get_settings())[key] == value
    for value in ['yes', 1, None]:
        assert not plugin._valid_setting('sfw_mode', value, True)
    for value in ['42', [True], [0], ['../42'], [4294967296]]:
        assert not plugin._valid_setting('sfw_hidden_appids', value, True)


def test_old_description_cache_gets_adult_metadata(backend, monkeypatch):
    main, plugin, path = backend
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    (path/'about.json').write_text(json.dumps({'42:en': {'short': 'Old description'}}))
    requested = []
    def fetch(appid, language):
        requested.append((appid, language))
        return {'short': 'Updated description', 'content_descriptors': {'ids': [3]}, 'is_adult': True}
    plugin._fetch_about = fetch
    result = asyncio.run(plugin._get_about_raw(42))
    assert result['is_adult'] and requested == [('42', 'en')]
    assert plugin._adult_game(42, {})
    assert asyncio.run(plugin._get_about_raw(42)) == result
    assert len(requested) == 1


def test_fetch_preserves_descriptors(backend, monkeypatch):
    main, plugin, _ = backend
    from io import BytesIO
    response = {'42': {'success': True, 'data': {'short_description': 'Example',
                                               'content_descriptors': {'ids': [4]}}}}
    monkeypatch.setattr(main.urllib.request, 'urlopen', lambda *a, **k: BytesIO(json.dumps(response).encode()))
    monkeypatch.setattr(main.ssl, 'create_default_context', lambda **kwargs: None)
    result = plugin._fetch_about('42', 'en')
    assert result['content_descriptors']['ids'] == [4] and result['is_adult']


def test_deck_music_rechecks_sfw_when_queued_work_starts(backend):
    main, _, path = backend
    from deck_music_backend import with_music
    plugin = with_music(main.Plugin, path)()
    plugin._music_allowed = lambda: True
    plugin._media = lambda: pytest.fail('Queued hidden music must not prepare')
    pending = []
    plugin._music_job = lambda key, work: (pending.append(work) or {'pending': True})
    plugin._write_settings({'sfw_mode': False, 'sfw_hidden_appids': [42], 'theme_music_consent': True, 'hub_music': True})
    assert asyncio.run(plugin.refresh_music(42))['pending']
    plugin._write_settings({'sfw_mode': True, 'sfw_hidden_appids': [42], 'theme_music_consent': True, 'hub_music': True})
    assert asyncio.run(pending[0]())['reason'] == 'sfw_mode'
    assert asyncio.run(plugin.refresh_music(42))['reason'] == 'sfw_mode'


def test_video_rechecks_sfw_after_waiting_for_lock(backend):
    _, plugin, _ = backend
    plugin._write_settings({'sfw_mode': False, 'sfw_hidden_appids': [42]})
    async def power():
        return {'ac': True}
    plugin.get_power = power
    plugin._media = lambda: pytest.fail('Queued hidden video must not prepare')
    class Lock:
        async def __aenter__(self):
            plugin._write_settings({'sfw_mode': True, 'sfw_hidden_appids': [42]})
        async def __aexit__(self, *args):
            pass
    plugin._media_lock = lambda: Lock()
    assert asyncio.run(plugin.refresh_media(42))['reason'] == 'sfw_mode'


def test_pc_theme_endpoint_blocks_hidden_game(backend):
    import ast
    main, _, path = backend
    tree = ast.parse((ROOT/'pc/gamehub_bp.py').read_text(encoding='utf-8'))
    pc = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == 'PCPlugin')
    pc.body = [n for n in pc.body if getattr(n, 'name', '') == 'get_theme']
    namespace = {'main': main}
    exec(compile(ast.Module(body=[pc], type_ignores=[]), '<shipped PC theme>', 'exec'), namespace)
    plugin = namespace['PCPlugin']()
    plugin._write_settings({'sfw_mode': True, 'sfw_hidden_appids': [42], 'theme_music_consent': True, 'home_music': True})
    async def forbidden():
        pytest.fail('Hidden theme must not request files or prepare media')
    plugin.get_music_files = forbidden
    assert asyncio.run(plugin.get_theme(42)) is None


@pytest.mark.parametrize('platform', ['deck', 'pc'])
@pytest.mark.parametrize('scenario', ['sfw', 'sfw_manual'])
def test_live_music_stops_and_resumes(platform, scenario):
    result = subprocess.run(['node', str(ROOT/'tests/deck/r15_live_settings.cjs'), str(ROOT), platform, scenario],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr


def test_seven_language_ui_and_suppression_helper():
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const index=fs.readFileSync('plugin/dist/index.js','utf8');
const pc=fs.readFileSync('pc/bp_public_settings.js','utf8');
const ctx={};
vm.runInNewContext(index.slice(index.indexOf('const I18N = {'),index.indexOf('// I18N_END'))+';this.labels=I18N;',ctx);
vm.runInNewContext(pc.slice(0,pc.indexOf('function pcControllerChoices()'))+';this.pcLabels=PC_SETTINGS_TEXT;',ctx);
vm.runInNewContext(index.slice(index.indexOf('// BEGIN SFW POLICY'),index.indexOf('// END SFW POLICY'))+';this.hidden=sfwSuppressed;',ctx);
for(const lang of ['en','ru','uk','de','es','pt-br','zh-cn']) {
  assert(ctx.labels[lang].sfw_mode);assert(ctx.pcLabels[lang].sfw_mode);assert(ctx.pcLabels[lang].sfw_hide_game);
}
assert.equal(ctx.labels.en.sfw_mode,'No card or video in adult games');
assert(!ctx.hidden(42,{adult_game:true},{sfw_mode:false}));
assert(ctx.hidden(42,{adult_game:true},{sfw_mode:true}));
assert(ctx.hidden(42,{}, {sfw_mode:true,sfw_hidden_appids:['42']}));
assert(!ctx.hidden(43,{}, {sfw_mode:true,sfw_hidden_appids:[42]}));
assert(ctx.hidden(42,{sfw_hidden:true},{}));
console.log('SFW UI: 7 languages and suppression policy PASS');
// Execute the real panel with inert hooks: it must emit no overlay or style.
const states=[{sfw_hidden:true,adult_game:true,media:{}},null,null,{ac:true},{sfw_mode:true},null,false,0];
let music,visual;
Object.assign(ctx,{window:{},useLanguage:()=> 'en',pickScene:()=>null,useState:()=>[states.shift(),()=>{}],useRef:()=>({current:null}),
  useEffect:()=>{},useLayoutEffect:()=>{},useReducedMotion:()=>false,useAchievements:()=>null,useAchievementList:()=>({}),namesAchievements:()=>false,
  useStandaloneMusic:(id,s)=>{music=s;},usePlayBarHltb:()=>{},usePlaybackGate:()=>{},
  useGameVisualDocument:(id,ref,on)=>{visual=on;},FIT:{barRight:1200},h:()=>{throw Error('Hidden panel rendered');}});
vm.runInNewContext(index.slice(index.indexOf('function GameHubPanel('),index.indexOf('// An external monitor or a dock'))+';this.Panel=GameHubPanel;',ctx);
assert.equal(ctx.Panel({appid:42}),null);assert(music.sfw_suppressed);assert.equal(visual,false);
console.log('SFW game panel: no overlay, video, music or visual styles PASS');
'''
    result = subprocess.run(['node', '-e', script], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


def test_sfw_blocks_get_about_notes_http_media_and_trophy_toasts(backend, tmp_path):
    """Regression (VERIFY-R14 #3): SFW mode blocks get_about, resume notes, HTTP /api/note + /media, and trophy toasts."""
    import http.server
    import threading
    import urllib.error
    import urllib.request
    sys.path.insert(0, str(ROOT / 'pc'))
    import gamehub_bp
    from resume_notes import ResumeNotes

    main, plugin, path = backend
    (path / 'settings.json').write_text(json.dumps({
        'sfw_mode': True,
        'sfw_hidden_appids': [777010],
    }), encoding='utf-8')
    (path / 'about.json').write_text(json.dumps({
        '777010:en': {'short': 'Explicit 18+ secret description', 'content_descriptors': {'ids': [3]}, 'is_adult': True},
        '777010': {'short': 'Explicit 18+ secret description', 'content_descriptors': {'ids': [3]}, 'is_adult': True},
        '43:en': {'short': 'Safe public game', 'content_descriptors': {'ids': []}},
    }), encoding='utf-8')

    fetched = []
    plugin._fetch_about = lambda aid, lang: (fetched.append((aid, lang)) or {
        'short': 'Newly fetched adult', 'content_descriptors': {'ids': [4]}, 'is_adult': True,
    })

    # 1. get_about blocks hidden game without fetching, and also blocks newly discovered adult descriptors
    assert asyncio.run(plugin.get_about(777010)) is None
    assert fetched == []
    assert asyncio.run(plugin.get_about(777011)) is None  # newly fetched with descriptor 4 -> blocked!

    # 2. get_resume_note / get_resume_entry suppress hidden game
    notes = ResumeNotes(str(path / 'resume_notes.json'))
    notes.set_entry('777010', 'Secret adult note!', 'RB=hide')
    notes.set_entry('43', 'Safe note', 'A=jump')
    plugin._resume_notes = notes
    assert asyncio.run(plugin.get_resume_note(777010)) is None
    assert asyncio.run(plugin.get_resume_entry(777010))['note'] == ''
    assert asyncio.run(plugin.get_resume_note(43)) == 'Safe note'

    # 3. poll_trophy_toasts filters out queued hidden-game events while keeping visible & test events
    class _FakeWatcher:
        def pop_toasts(self):
            return [
                {'id': '1', 'appid': 777010, 'game_title': 'Secret Adult Game', 'name': 'Hidden', 'source': 'pack'},
                {'id': '2', 'appid': 43, 'game_title': 'Safe Game', 'name': 'Visible', 'source': 'pack'},
                {'id': 'test_trophy', 'game_title': 'Continue?', 'name': 'Test', 'source': 'test'},
            ]
    plugin._trophy_watcher = _FakeWatcher()
    polled = asyncio.run(plugin.poll_trophy_toasts())
    assert [ev['id'] for ev in polled] == ['2', 'test_trophy']

    # 4. HTTP MediaHandler blocks GET /api/note/777010 and GET /media/777010_hero.jpg with 404
    media_dir = path / 'media'
    media_dir.mkdir(exist_ok=True)
    (media_dir / '777010_hero.jpg').write_bytes(b'\xff\xd8\xff' + b'A' * 60000)
    (media_dir / '43_hero.jpg').write_bytes(b'\xff\xd8\xff' + b'B' * 60000)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), gamehub_bp.MediaHandler)
    srv.data = path
    srv.token = 'tok'
    srv.version = '0.1.7'
    srv.stop_event = threading.Event()
    srv.notes = notes
    port = srv.server_address[1]
    t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
    t_srv.start()
    try:
        for blocked_url in (f'http://127.0.0.1:{port}/api/note/777010', f'http://127.0.0.1:{port}/media/777010_hero.jpg'):
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(blocked_url, timeout=5)
            assert exc_info.value.code == 404
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/note/43', timeout=5) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode('utf-8'))['note'] == 'Safe note'
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/media/43_hero.jpg', timeout=5) as resp:
            assert resp.status == 200
            assert len(resp.read()) == 60003
    finally:
        srv.shutdown()
        srv.server_close()


def test_sfw_blocks_hltb_protondb_card_layout_trophy_and_icon_http_and_music_status(backend):
    """Regression (VERIFY-R15 #3): SFW mode blocks get_hltb, get_protondb, card_layout, /trophies & /icons HTTP, music_current, sgdb_list, and music status."""
    import http.server
    import threading
    import urllib.error
    import urllib.request
    sys.path.insert(0, str(ROOT / 'pc'))
    import card_layout
    import gamehub_bp
    import public_customization
    from deck_music_backend import with_music

    main, plugin, path = backend
    (path / 'settings.json').write_text(json.dumps({
        'sfw_mode': True,
        'sfw_hidden_appids': [777010],
        'theme_music_consent': True,
        'hub_music': True,
        'music_choices': {'777010': 'dQw4w9WgXcQ', '43': 'abc12345678'},
    }), encoding='utf-8')
    (path / 'about.json').write_text(json.dumps({
        '43:en': {'short': 'Safe Game', 'content_descriptors': {'ids': []}, 'is_adult': False},
    }), encoding='utf-8')

    # 1. get_hltb & get_protondb make zero external queries for hidden game
    hltb_calls = []
    class _StubHLTB:
        async def get(self, aid, name=''):
            hltb_calls.append((aid, name))
            return {'main': 12}
    plugin.hltb = _StubHLTB()
    pdb_calls = []
    plugin._fetch_protondb = lambda aid: (pdb_calls.append(aid) or {'tier': 'gold'})
    assert asyncio.run(plugin.get_hltb(777010, 'Secret Adult Game')) is None
    assert hltb_calls == []
    assert asyncio.run(plugin.get_protondb(777010)) is None
    assert pdb_calls == []
    assert asyncio.run(plugin.get_hltb(43, 'Safe Game')) == {'main': 12}

    # 2. get_card_layout RPC hides custom_facts on hidden game, preserves visible game
    card_layout.set_game_layout(path, 777010, {
        'custom_facts': [{'id': 'custom_1', 'label': 'Secret NSFW Route', 'value': 'Room 69'}],
    })
    card_layout.set_game_layout(path, 43, {
        'custom_facts': [{'id': 'custom_1', 'label': 'Safe Tip', 'value': 'Chapter 2'}],
    })
    assert asyncio.run(plugin.get_card_layout(777010))['custom_facts'] == []
    assert len(asyncio.run(plugin.get_card_layout(43))['custom_facts']) == 1

    # 3. DeckMusicPlugin.get_deck_music_status hides file & choice
    dm_plugin = with_music(main.Plugin, path)()
    dm_plugin._media = lambda: types.SimpleNamespace(
        _state=lambda: {'theme_attempts': {}, 'yt_dlp': {}},
        music_files=lambda _s: {'777010': 'media/777010_theme.m4a', '43': 'media/43_theme.m4a'},
        runtime=types.SimpleNamespace(status=lambda: {'ready': True}),
    )
    dm_hidden = asyncio.run(dm_plugin.get_deck_music_status(777010))
    assert dm_hidden['state'] == 'disabled' and dm_hidden['file'] is None and dm_hidden['reason'] == 'sfw_mode' and dm_hidden['choice'] == 'none'
    dm_vis = asyncio.run(dm_plugin.get_deck_music_status(43))
    assert dm_vis['file'] == 'media/43_theme.m4a'

    # 4. PublicCustomization.music_current & sgdb_list suppress hidden game
    pc_cust = public_customization.PublicCustomization(path, lambda: None, lambda: True)
    try:
        assert pc_cust.music_current(777010) == 'none'
        assert pc_cust.music_current(43) == 'abc12345678'
        assert pc_cust.sgdb_list(777010, 'Secret Adult Game', 'hero') == {'items': [], 'error': 'sfw_hidden'}
    finally:
        pc_cust.close()

    # 5. HTTP MediaHandler blocks /api/card_layout/777010, /trophies/777010/*, /icons/777010/*,
    #    case/trailing-dot NTFS bypasses, and private /Hub / /OWN directories with 404
    (path / 'trophies' / '777010').mkdir(parents=True, exist_ok=True)
    (path / 'trophies' / '777010' / 'explicit.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'X' * 50)
    (path / 'trophies' / '43').mkdir(parents=True, exist_ok=True)
    (path / 'trophies' / '43' / 'safe.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'Y' * 50)
    (path / 'icons' / '777010').mkdir(parents=True, exist_ok=True)
    (path / 'icons' / '777010' / 'secret_fact.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'Z' * 50)
    (path / 'game_icons' / '777010').mkdir(parents=True, exist_ok=True)
    (path / 'game_icons' / '777010' / 'icon.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'G' * 50)
    (path / 'media' / '777010').mkdir(parents=True, exist_ok=True)
    (path / 'media' / '777010' / 'loop.mp4').write_bytes(b'\x00\x00\x00\x18ftypmp42')
    (path / 'media' / '777010_theme.m4a').write_bytes(b'\x00\x00\x00\x18ftypM4A ')
    (path / 'hero4k').mkdir(parents=True, exist_ok=True)
    (path / 'hero4k' / '777010.jpg').write_bytes(b'\xff\xd8\xff\xe0')
    (path / 'hub').mkdir(parents=True, exist_ok=True)
    (path / 'hub' / 'private.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'H' * 50)
    (path / 'own').mkdir(parents=True, exist_ok=True)
    (path / 'own' / 'private.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'O' * 50)
    (path / 'icons' / 'chapter.svg').write_text('<svg/>', encoding='utf-8')
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), gamehub_bp.MediaHandler)
    srv.data = path
    srv.token = 'tok'
    srv.version = '0.1.7'
    srv.stop_event = threading.Event()
    srv.backend = types.SimpleNamespace(
        call=lambda method, args: card_layout.get_game_layout(path, args[0]) if method == 'get_card_layout' else {},
    )
    port = srv.server_address[1]
    t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
    t_srv.start()
    try:
        for blocked in (
            f'http://127.0.0.1:{port}/api/card_layout/777010',
            f'http://127.0.0.1:{port}/trophies/777010/explicit.png',
            f'http://127.0.0.1:{port}/icons/777010/secret_fact.png',
            f'http://127.0.0.1:{port}/Trophies/777010/explicit.png',
            f'http://127.0.0.1:{port}/Icons/777010/secret_fact.png',
            f'http://127.0.0.1:{port}/Game_Icons/777010/icon.png',
            f'http://127.0.0.1:{port}/Media/777010/loop.mp4',
            f'http://127.0.0.1:{port}/MEDIA/777010_theme.m4a',
            f'http://127.0.0.1:{port}/Hero4k/777010.jpg',
            f'http://127.0.0.1:{port}/trophies./777010/explicit.png',
            f'http://127.0.0.1:{port}/Hub/private.png',
            f'http://127.0.0.1:{port}/OWN/private.png',
        ):
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(blocked, timeout=5)
            assert exc_info.value.code == 404, blocked
        for ok_url in (
            f'http://127.0.0.1:{port}/api/card_layout/43',
            f'http://127.0.0.1:{port}/trophies/43/safe.png',
            f'http://127.0.0.1:{port}/icons/chapter.svg',
        ):
            with urllib.request.urlopen(ok_url, timeout=5) as resp:
                assert resp.status == 200, ok_url
        # POST /api/card_layout/<hidden> and /reset also return 404 without mutating disk
        for post_url, body in (
            (f'http://127.0.0.1:{port}/api/card_layout/777010', b'{"sections":{"note":false}}'),
            (f'http://127.0.0.1:{port}/api/card_layout/777010/reset', b'{}'),
        ):
            req = urllib.request.Request(post_url, data=body, method='POST', headers={'Content-Type': 'application/json'})
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(req, timeout=5)
            assert exc_info.value.code == 404, post_url
    finally:
        srv.shutdown()
        srv.server_close()


def test_sfw_blocks_tester_report_card_layout_mutators_and_non_steam_link(backend, monkeypatch):
    """Regression (VERIFY-R16 #3): tester_report.collect, set/reset_card_layout, and get_non_steam_link never leak hidden 18+ games."""
    import card_layout
    import non_steam_resolver
    import tester_report
    import ddsaves._common as ddc

    main, plugin, path = backend
    (path / 'settings.json').write_text(json.dumps({
        'sfw_mode': True,
        'sfw_hidden_appids': [777010, 2900000777],
        'game_bg': {'777010': 'image', '43': 'steam'},
        'game_source': {'777010': 'youtube', '43': 'steam'},
    }), encoding='utf-8')
    (path / 'about.json').write_text(json.dumps({
        '43:en': {'short': 'Safe Adventure', 'content_descriptors': {'ids': []}, 'is_adult': False},
    }), encoding='utf-8')

    # Seed sensitive custom_facts & non_steam_link before SFW calls
    card_layout.set_game_layout(path, 777010, {
        'custom_facts': [{'id': 'custom_1', 'label': 'Secret NSFW Route', 'value': 'Room 69'}],
    })
    non_steam_resolver.set_user_link(path, 2900000777, {
        'emulator': 'rpcs3', 'title_id': 'BLUS30428', 'ra_game_id': 99887,
    })
    non_steam_resolver.set_user_link(path, 2900000111, {
        'emulator': 'rpcs3', 'title_id': 'BLUS30443', 'ra_game_id': 11223,
    })

    # 1. set_card_layout / reset_card_layout must return default without leaking or mutating
    for res in (
        asyncio.run(plugin.set_card_layout(777010, {'sections': {'note': False}})),
        asyncio.run(plugin.reset_card_layout(777010)),
    ):
        assert res['custom_facts'] == []
        assert 'Secret NSFW Route' not in json.dumps(res)
    # Original layout on disk must remain untouched (no silent wipe when SFW is on)
    assert len(card_layout.get_game_layout(path, 777010)['custom_facts']) == 1

    # 2. get_non_steam_link suppresses hidden game and keeps visible game intact
    ns_hidden = asyncio.run(plugin.get_non_steam_link(2900000777, 'Secret Adult PS3 VN'))
    assert ns_hidden['ok'] is True and ns_hidden.get('sfw_suppressed') is True
    assert ns_hidden['resolved'] is None and ns_hidden['link'] == {}
    assert 'BLUS30428' not in json.dumps(ns_hidden) and '99887' not in json.dumps(ns_hidden)
    ns_vis = asyncio.run(plugin.get_non_steam_link(2900000111, 'Safe PS3 Game'))
    assert ns_vis['ok'] is True and ns_vis['link'].get('title_id') == 'BLUS30443'

    # 3. tester_report.collect omits hidden 18+ games from games list, game_bg, and game_source
    steam_lib = path / 'steam_lib'
    (steam_lib / 'steamapps').mkdir(parents=True)
    (steam_lib / 'steamapps' / 'appmanifest_777010.acf').write_text(
        '"AppState"\n{\n  "appid" "777010"\n  "name" "Explicit Honey Select 18+"\n}\n', encoding='utf-8'
    )
    (steam_lib / 'steamapps' / 'appmanifest_43.acf').write_text(
        '"AppState"\n{\n  "appid" "43"\n  "name" "Safe Adventure"\n}\n', encoding='utf-8'
    )
    monkeypatch.setattr(ddc, 'steam_libraries', lambda: [steam_lib])
    plugin._plugin_dir = lambda: path
    plugin._steam_root = lambda: steam_lib
    fake_decky = types.SimpleNamespace(DECKY_VERSION='3.0', logger=types.SimpleNamespace(handlers=[]))
    settings = asyncio.run(plugin.get_settings())
    report = tester_report.collect(plugin, settings, fake_decky, path)
    encoded = tester_report.encode(report)
    assert '777010' not in encoded
    assert 'Explicit Honey Select' not in encoded
    assert [g['appid'] for g in report['games']] == [43]
    assert report['settings']['game_bg'] == {'43': 'steam'}
    assert report['settings']['game_source'] == {'43': 'steam'}

    # 4. Uncached 18+ game under sfw_mode must NOT query protondb.com before about classification
    pdb_calls = []
    plugin._fetch_protondb = lambda aid: (pdb_calls.append(aid) or {'tier': 'platinum'})
    plugin._fetch_about = lambda aid, language='en': {'short': 'Adult', 'content_descriptors': {'ids': [3, 4]}, 'is_adult': True}
    assert asyncio.run(plugin.get_protondb(999180)) is None
    assert pdb_calls == []


def test_sfw_r18_blocks_mutators_preferences_bundle_cold_and_legacy_adult(backend, monkeypatch):
    """Regression (VERIFY-R17 #2 & #3): block remaining SFW mutators/leaks and verify cold/legacy 18+ games fail closed."""
    import http.server
    import threading
    import urllib.error
    import urllib.request
    sys.path.insert(0, str(ROOT / 'pc'))
    import gamehub_bp
    import non_steam_resolver
    import public_customization
    import public_preferences
    from resume_notes import ResumeNotes

    main, plugin, path = backend
    settings_doc = {
        'sfw_mode': True,
        'sfw_hidden_appids': [777010, 2900000777],
        'music_choices': {'777010': 'customTrack123', '43': 'safeTrack456'},
        'card_display_games': {
            '777010': {'hidden_fact_ids': ['lust_route', 'h_scene_count'], 'characters': False},
            '43': {'characters': False},
        },
    }
    (path / 'settings.json').write_text(json.dumps(settings_doc), encoding='utf-8')
    (path / 'about.json').write_text(json.dumps({
        '43:en': {'short': 'Safe Game', 'content_descriptors': {'ids': []}, 'is_adult': False},
        '999181': {'short': 'Legacy pre-SFW description without descriptors'},
    }), encoding='utf-8')

    # 1. PublicPreferences: get/set/reset must not leak or mutate hidden game overrides
    prefs = public_preferences.PublicPreferences(path)
    hidden_pref = prefs.get_card_preferences(777010)
    assert hidden_pref['game'] == {}
    assert 'lust_route' not in json.dumps(hidden_pref)
    prefs.set_card_preference(777010, 'characters', True)
    prefs.reset_card_preferences(777010)
    # Verify disk override for 777010 remained intact
    saved_after_prefs = json.loads((path / 'settings.json').read_text(encoding='utf-8'))
    assert saved_after_prefs['card_display_games']['777010']['hidden_fact_ids'] == ['lust_route', 'h_scene_count']
    assert prefs.get_card_preferences(43)['game'] == {'characters': False}

    # 2. collect_save_request_bundle refuses hidden 18+ game without reading saves
    import save_request_bundle
    monkeypatch.setattr(save_request_bundle, 'collect_bundle', lambda aid: pytest.fail(f'must not collect {aid}'))
    assert asyncio.run(plugin.collect_save_request_bundle(777010)) == {'ok': False, 'error': 'sfw_hidden'}

    # 3. POST /api/note/777010 returns 404 and set_resume_note / set_non_steam_link / music_choose refuse mutation
    notes = ResumeNotes(str(path / 'resume_notes.json'))
    notes.set_entry('777010', 'Keep hidden note', 'RB=keep')
    plugin._resume_notes = notes
    non_steam_resolver.set_user_link(path, 2900000777, {'emulator': 'rpcs3', 'title_id': 'BLUS30428'})
    media_dir = path / 'media'
    media_dir.mkdir(exist_ok=True)
    theme_file = media_dir / '777010_theme.m4a'
    theme_file.write_bytes(b'\x00\x00\x00\x18ftypM4A ')

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), gamehub_bp.MediaHandler)
    srv.data = path
    srv.token = 'tok'
    srv.version = '0.1.7'
    srv.stop_event = threading.Event()
    srv.notes = notes
    port = srv.server_address[1]
    t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
    t_srv.start()
    try:
        req = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/note/777010',
            data=json.dumps({'note': '', 'controls': ''}).encode('utf-8'),
            method='POST',
            headers={'Content-Type': 'application/json'},
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req, timeout=5)
        assert exc_info.value.code == 404
    finally:
        srv.shutdown()
        srv.server_close()

    assert notes.get_entry('777010')['note'] == 'Keep hidden note'
    rpc_note_res = asyncio.run(plugin.set_resume_note(777010, '', ''))
    assert rpc_note_res == {'error': 'sfw_hidden'}
    assert notes.get_entry('777010')['note'] == 'Keep hidden note'

    rpc_link_res = asyncio.run(plugin.set_non_steam_link(2900000777, {}))
    assert rpc_link_res == {'ok': False, 'error': 'sfw_hidden'}
    assert non_steam_resolver.load_user_links(path)['2900000777']['title_id'] == 'BLUS30428'

    pc_cust = public_customization.PublicCustomization(
        path, lambda: types.SimpleNamespace(media=media_dir, invalidate_theme=lambda _aid: None), lambda: True,
    )
    try:
        choose_res = pc_cust.music_choose(777010, 'none')
        assert choose_res['error'] == 'sfw_hidden'
        assert theme_file.exists()
        assert json.loads((path / 'settings.json').read_text(encoding='utf-8'))['music_choices']['777010'] == 'customTrack123'
    finally:
        pc_cust.close()

    # 4. Cold uncached 18+ game (999182) & legacy pre-SFW cached game (999181) classify via _fetch_about before card/HLTB/ProtonDB
    hltb_queries = []
    class _StubHLTB:
        async def get(self, aid, name=''):
            hltb_queries.append((aid, name))
            return {'main': 15}
    plugin.hltb = _StubHLTB()
    pdb_queries = []
    plugin._fetch_protondb = lambda aid: (pdb_queries.append(aid) or {'tier': 'gold'})

    def _fake_fetch_about(aid, language='en'):
        if str(aid) == '999182':
            return {'short': 'Cold Explicit 18+ VN', 'content_descriptors': {'ids': [3, 4]}, 'is_adult': True}
        if str(aid) == '999181':
            raise OSError('offline during legacy upgrade')
        return {'short': 'Safe', 'content_descriptors': {'ids': []}, 'is_adult': False}

    plugin._fetch_about = _fake_fetch_about
    notes.set_entry('999182', 'Cold 18+ secret note', '')
    cold_card = asyncio.run(plugin.get_card(999182, 'Uncached Explicit 18+ VN'))
    assert cold_card['sfw_hidden'] is True
    assert cold_card.get('resume_note') is None
    assert asyncio.run(plugin.get_hltb(999182, 'Uncached Explicit 18+ VN')) is None
    assert asyncio.run(plugin.get_protondb(999182)) is None
    assert asyncio.run(plugin.get_universal_facts(999182)) == {}
    assert asyncio.run(plugin.get_universal_screenshot(999182))['error'] == 'sfw_mode'
    assert asyncio.run(plugin.collect_save_request_bundle(999182)) == {'ok': False, 'error': 'sfw_hidden'}
    # Legacy pre-SFW about.json row without content_descriptors fails closed when refresh fails
    assert asyncio.run(plugin.get_protondb(999181)) is None
    assert asyncio.run(plugin.get_hltb(999181, 'Legacy 18+')) is None
    assert asyncio.run(plugin.get_card(999181, 'Legacy 18+'))['sfw_hidden'] is True
    assert hltb_queries == []
    assert pdb_queries == []


def test_sfw_r19_no_gate_starvation_fail_closed_cold_legacy_and_mutators(tmp_path):
    """Regression (VERIFY-R18 #1 & #2): fast SFW fail-closed never blocks Backend.gate/bridge-fast, blocks cold/legacy leaks & mutations, and guards set_game_bg/source + music_search."""
    import concurrent.futures
    import threading
    import time
    import urllib.error
    import urllib.request
    sys.path.insert(0, str(ROOT / 'pc'))
    import card_layout
    import gamehub_bp
    from resume_notes import ResumeNotes

    root = tmp_path / 'continue_root'
    data = root / 'data'
    media = data / 'media'
    media.mkdir(parents=True)
    steam = tmp_path / 'steam'
    steam.mkdir()
    (media / '999183_hero.jpg').write_bytes(b'\xff\xd8\xff' + b'A' * 60000)
    (media / '999183_theme.mp3').write_bytes(b'ID3\x03\x00' + b'\x00' * 100)
    (media / '43_hero.jpg').write_bytes(b'\xff\xd8\xff' + b'B' * 60000)

    (root / 'settings.json').write_text(json.dumps({
        'sfw_mode': True,
        'sfw_hidden_appids': [777010],
        'theme_music_consent': True,
        'game_bg': {'43': 'auto'},
        'game_source': {'43': 'steam'},
        'music_choices': {'999183': 'customId123', '777010': 'customId777'},
        'card_display_games': {
            '999183': {'hidden_fact_ids': ['explicit_scene'], 'characters': False},
            '999181': {'hidden_fact_ids': ['legacy_scene']},
            '43': {'characters': False},
        },
    }), encoding='utf-8')
    (data / 'about.json').write_text(json.dumps({
        '43:en': {'short': 'Safe Game', 'content_descriptors': {'ids': []}, 'is_adult': False},
        '999181': {'short_description': 'Legacy entry without content_descriptors'},
    }), encoding='utf-8')

    notes = ResumeNotes(str(data / 'resume_notes.json'))
    notes.set_entry('999183', 'Cold uncached 18+ secret note', 'RB=cold')
    notes.set_entry('999181', 'Legacy 18+ secret note', 'RB=legacy')
    notes.set_entry('43', 'Safe note', 'A=jump')

    card_layout.set_game_layout(data, 999183, {
        'custom_facts': [{'id': 'custom_1', 'label': 'Cold 18+ Scene', 'value': 'Secret'}],
    })
    card_layout.set_game_layout(data, 999181, {
        'custom_facts': [{'id': 'custom_1', 'label': 'Explicit H-Route', 'value': 'Secret'}],
    })

    stop = threading.Event()
    srv = gamehub_bp.media_server(data, 0, token='tok', stop_event=stop, version='0.1.7')
    port = srv.server_address[1]
    cfg = types.SimpleNamespace(
        root=root, app=ROOT, plugin=ROOT / 'plugin', data=data, steam=steam,
        media_port=port, media_url=f'http://127.0.0.1:{port}/', cdp_port=0,
        version='0.1.7', token='tok', ready=root / 'ready.json',
    )
    be = gamehub_bp.Backend(cfg)
    srv.backend = be
    srv.notes = notes
    be.plugin._resume_notes = notes
    t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
    t_srv.start()

    try:
        # 1. Bug #1: Slow Steam Store fetch must NEVER stall get_card, get_trophies, or get_settings on Backend.gate
        started_slow = threading.Event()
        def _slow_fetch(aid, language='en'):
            started_slow.set()
            time.sleep(1.2)
            return {'short': 'Slow 18+', 'content_descriptors': {'ids': [3]}, 'is_adult': True}
        be.plugin._fetch_about = _slow_fetch

        t0 = time.perf_counter()
        cold_card = be.call('get_card', [888777, 'Cold Game'])
        card_ms = (time.perf_counter() - t0) * 1000
        assert cold_card['sfw_hidden'] is True and cold_card.get('sfw_pending') is True
        assert card_ms < 250, f'Cold get_card blocked for {card_ms:.1f}ms'
        assert not started_slow.is_set(), 'Cold get_card must not block synchronously on _fetch_about'

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            fut_about = ex.submit(be.call, 'get_about', [888777])
            assert started_slow.wait(timeout=2.0), 'Slow get_about did not enter _fetch_about'
            t1 = time.perf_counter()
            s_fast = be.call('get_settings', [])
            settings_ms = (time.perf_counter() - t1) * 1000
            assert s_fast['sfw_mode'] is True
            assert settings_ms < 250, f'get_settings starved behind slow get_about ({settings_ms:.1f}ms)'
            assert fut_about.result(timeout=5) is None

        # 2. Bug #2: Cold (999183) and legacy (999181) 18+ games fail closed everywhere without leaking or mutating
        for aid in (999183, 999181):
            assert be.call('get_resume_note', [aid]) is None
            assert be.call('get_resume_entry', [aid])['note'] == ''
            assert be.call('set_resume_note', [aid, '', '']) == {'error': 'sfw_hidden'}
            assert be.call('get_card_layout', [aid])['custom_facts'] == []
            assert be.call('set_card_layout', [aid, {'sections': {'note': False}}])['custom_facts'] == []
            assert be.call('reset_card_layout', [aid])['custom_facts'] == []
            pref = be.call('get_card_preferences', [aid])
            assert pref['game'] == {} and 'explicit_scene' not in json.dumps(pref)
            be.call('set_card_preference', [aid, 'story', False])
            be.call('reset_card_preferences', [aid])
            assert be.call('get_hero4k', [aid]) == {'file': None, 'pending': False}
            assert be.call('music_choose', [aid, 'none'])['error'] == 'sfw_hidden'

        # Verify on-disk notes, custom_facts, preferences, and custom audio were NOT wiped!
        assert notes.get_entry('999183')['note'] == 'Cold uncached 18+ secret note'
        assert notes.get_entry('999181')['note'] == 'Legacy 18+ secret note'
        assert len(card_layout.get_game_layout(data, 999183)['custom_facts']) == 1
        assert len(card_layout.get_game_layout(data, 999181)['custom_facts']) == 1
        assert (media / '999183_theme.mp3').exists()
        saved_disk = json.loads((root / 'settings.json').read_text(encoding='utf-8'))
        assert saved_disk['card_display_games']['999183']['hidden_fact_ids'] == ['explicit_scene']

        # HTTP MediaHandler blocks cold & legacy GET/POST with 404
        for url in (
            f'http://127.0.0.1:{port}/media/999183_hero.jpg',
            f'http://127.0.0.1:{port}/api/note/999183',
            f'http://127.0.0.1:{port}/api/note/999181',
        ):
            with pytest.raises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(url, timeout=5)
            assert exc.value.code == 404, url
        post_req = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/note/999181',
            data=json.dumps({'note': '', 'controls': ''}).encode('utf-8'),
            method='POST',
            headers={'Content-Type': 'application/json'},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(post_req, timeout=5)
        assert exc.value.code == 404
        assert notes.get_entry('999181')['note'] == 'Legacy 18+ secret note'

        # Explicit hidden 777010: set_game_bg, set_game_source, and music_search(..., appid=777010) refuse without mutation/query
        assert be.call('set_game_bg', [777010, 'steam']) is None
        assert be.call('set_game_source', [777010, 'youtube']) is None
        saved_after = json.loads((root / 'settings.json').read_text(encoding='utf-8'))
        assert '777010' not in saved_after.get('game_bg', {})
        assert '777010' not in saved_after.get('game_source', {})
        ms_res = be.call('music_search', ['Explicit Honey Select 18+', 'theme', 777010])
        assert ms_res.get('error') == 'sfw_hidden' and ms_res.get('done') is True

        # Verified safe game 43 still works normally!
        assert be.call('get_resume_note', [43]) == 'Safe note'
        assert be.call('get_card_preferences', [43])['game'] == {'characters': False}
        assert be.call('get_hero4k', [43])['file'] == 'media/43_hero.jpg'
    finally:
        srv.shutdown()
        srv.server_close()
        be.close()




