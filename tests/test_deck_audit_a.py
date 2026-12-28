"""Deck audit A regressions. Synthetic inputs only; never connect to Steam."""
import asyncio
import ast
import importlib.util
import json
import logging
import subprocess
import sys
import threading
import time
import types
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))


@pytest.mark.parametrize('case', ['source', 'music', 'scenes'])
def test_qam_async_generations_and_scene_failure_recovery(case):
    script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const source=fs.readFileSync('plugin/dist/index.js','utf8');
let cursor=0,slots=[],effects=[],setups=[],pending=[],intervals=new Set(),refreshes=0;
const c=vm.createContext({Promise,console,React:{Fragment:'fragment'},DFL:{DropdownItem:'dropdown',PanelSection:'section',PanelSectionRow:'row',ButtonItem:'button'},
 useLanguage(){},t:k=>k,dm:k=>k,sceneOptions:()=>[],
 h:(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)}),
 useState:v=>{const i=cursor++;if(!(i in slots))slots[i]=v;return [slots[i],v=>slots[i]=typeof v==='function'?v(slots[i]):v];},
 useRef:v=>{const i=cursor++;return slots[i]??={current:v}},
 useEffect:(fn,deps)=>{const i=cursor++,old=effects[i];if(!old||deps.some((v,j)=>v!==old.deps[j]))setups.push(()=>{
   old?.cleanup?.();effects[i]={deps,cleanup:fn()};
 });},
 setInterval:fn=>{intervals.add(fn);return fn},clearInterval:fn=>intervals.delete(fn),
 call:(...args)=>new Promise((resolve,reject)=>pending.push({args,resolve,reject})),
 refreshMediaLatest:()=>{refreshes++;return Promise.resolve({ok:true})},
 setGameBackground:(...args)=>new Promise((resolve,reject)=>pending.push({args:['background',...args],resolve,reject})),
});
vm.runInContext(source.slice(source.indexOf('let viewing ='),source.indexOf('// ─',source.indexOf('const SOURCE_LABELS'))),c);
vm.runInContext(source.slice(source.indexOf('function ScenePacks('),source.indexOf('// BEGIN SAVE REQUEST UX')),c);
vm.runInContext(source.slice(source.indexOf('function DeckMusicSection('),source.indexOf('// Shared Deck / PC controls.')),c);
const render=fn=>{cursor=0;const tree=fn();for(const setup of setups.splice(0))setup();return tree};
const unmount=()=>{for(const effect of effects)effect?.cleanup?.()};
const view=id=>c.setViewing({appid:id,mode:'scene:city/day',source:'steam',standalone:true,media:{}});
const flush=async()=>{for(let i=0;i<12;i++)await Promise.resolve()};
const nodes=n=>n&&typeof n==='object'?[n,...n.children.flatMap(nodes)]:[];
const sourcePick=()=>nodes(render(()=>c.GameBgPicker())).find(n=>n.props.label==='source_for_game').props.onChange;
const music=()=>render(()=>c.DeckMusicSection());
const replyMusic=(requests,app,state)=>{for(const r of requests)r.resolve(r.args[0]==='get_settings'?{theme_music_consent:true}:{app,state,runtime:{ready:true}})};
(async()=>{
 const kind=process.argv[1];view(101);
 if(kind==='source'){
   let pick=sourcePick();const a=pick({data:'youtube'}),old=pending.shift();
   view(202);sourcePick();view(101);pick=sourcePick();
   old.resolve({ok:true});await a;assert.equal(vm.runInContext('viewing.source',c),'steam');assert.equal(refreshes,0);
   const batched=pick({data:'youtube'}),obsolete=pending.shift();view(202);view(101);pick=sourcePick();
   obsolete.resolve({ok:true});await batched;assert.equal(vm.runInContext('viewing.source',c),'steam');
   const first=pick({data:'youtube'}),second=pick({data:'recording'});
   const one=pending.shift(),two=pending.shift();two.resolve({ok:true});await second;
   one.resolve({ok:true});await first;assert.equal(vm.runInContext('viewing.source',c),'recording');assert.equal(refreshes,1);
   pick=sourcePick();const gone=pick({data:'youtube'});unmount();pending.shift().resolve({ok:true});await gone;
   assert.equal(vm.runInContext('viewing.source',c),'recording');
 }else if(kind==='music'){
   music();const a=pending.splice(0);
   view(202);music();const b=pending.splice(0);replyMusic(b,202,'ready');await flush();assert.equal(slots[1].app,202);
   replyMusic(a,101,'error');await flush();assert.equal(slots[1].app,202);
   view(101);music();const old=pending.splice(0);
   view(202);music();const middle=pending.splice(0);view(101);music();const latest=pending.splice(0);
   replyMusic(latest,101,'ready');await flush();replyMusic(old,101,'error');replyMusic(middle,202,'error');await flush();
   assert.equal(slots[1].app,101);assert.equal(slots[1].state,'ready');
   [...intervals][0]();const batched=pending.splice(0);view(202);view(101);music();
   replyMusic(pending.splice(0),101,'ready');await flush();
   replyMusic(batched,101,'error');await flush();assert.equal(slots[1].state,'ready');
   // Overlapping polls within one target also obey newest-request order.
   const poll=[...intervals][0];poll();const early=pending.splice(0);poll();const late=pending.splice(0);
   replyMusic(late,101,'ready');await flush();replyMusic(early,101,'error');await flush();assert.equal(slots[1].state,'ready');
   poll();const gone=pending.splice(0);unmount();replyMusic(gone,101,'error');await flush();assert.equal(slots[1].state,'ready');assert.equal(intervals.size,0);
 }else{
   const pack={name:'City',scenes:[{mode:'scene:city/day'}]};
   const scenes=()=>render(()=>c.ScenePacks({appid:101,media:{scene_packs:[pack]}}));
   const click=key=>nodes(scenes()).find(n=>n.props.key===key).props.onClick();
   // Every await boundary: initial background RPC, mutation, final background RPC, restoration.
   for(const action of ['add','pack-city'])for(const failure of ['initial','initial-false','rpc','final','final-false']){
     if(action!=='add')await click(action); // arm removal
     const work=click(action);await flush();let request=pending.shift();assert.equal(request.args[0],'background');
     if(failure.startsWith('initial')){
       if(failure==='initial-false')request.resolve(false);else request.reject(Error('switch failed'));
     }
     else{
       request.resolve({});await flush();request=pending.shift();
       if(failure==='rpc')request.reject(Error('bridge failed'));
       else{
         request.resolve(action==='add'?{ok:true,mode:'scene:city/night'}:{ok:false});await flush();
         request=pending.shift();if(failure==='final-false')request.resolve(false);else request.reject(Error('final switch failed'));
       }
     }
     await work;const tree=scenes();assert.equal(slots[0].busy,false);assert.equal(slots[0].error,true);
     assert(nodes(tree).some(n=>n.props.role==='alert'));assert(nodes(tree).filter(n=>n.type==='button').every(n=>!n.props.disabled));
   }
   const restore=click('add');await flush();pending.shift().resolve({});await flush();
   pending.shift().resolve({ok:false,error:'not_found'});await flush();pending.shift().reject(Error('restore failed'));await restore;
   assert.equal(slots[0].busy,false);assert.equal(slots[0].error,true);
   // Controls can successfully retry after all preceding failures.
   const success=click('add');await flush();pending.shift().resolve({});await flush();
   pending.shift().resolve({ok:true,mode:'scene:city/day'});await flush();pending.shift().resolve({});await success;
   assert.equal(slots[0].busy,false);assert.equal(slots[0].error,false);assert.equal(slots[0].text,'scene_import_ok');
 }
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    result = subprocess.run(['node', '-e', script, case], cwd=ROOT, capture_output=True,
                            text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('case', [
    'noteRace', 'hltbIndependent', 'playbackReplacement', 'homePower',
    'cacheFeedback', 'lanExpiry', 'lanPendingExpiry', 'unsupported', 'trophyIdle', 'cardSettings',
])
def test_frontend(case):
    result = subprocess.run(['node', str(ROOT / 'tests/deck/deck_audit_a.cjs'),
                             str(ROOT / 'plugin/dist/index.js'), case],
                            capture_output=True, text=True, encoding='utf8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_completion_formatters_only_show_100_for_completed_counts():
    script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('plugin/dist/index.js','utf8');
const h=(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)});
const text=node=>node&&typeof node==='object'?(node.children||[]).map(text).join(''):String(node??'');
const c=vm.createContext({h,Math,Number,String,window:{},DFL:{Focusable:'div'},
  useState:initial=>[initial,()=>{}],useRef:value=>({current:value}),useEffect(){},useCardDialog(){},
  cardDialogPortal:node=>node,t:key=>key,Icon:'icon',TROPHY_MODAL_CSS:'',TROPHY_GRADE_COLORS:{},TROPHY_GRADE_KEYS:{}});
vm.runInContext(source.slice(source.indexOf('const completionPercent ='),source.indexOf('// Live in-game trophy toast')),c);
const start=source.indexOf('  if (ach?.got > 0) facts.push(');
const end=source.indexOf('  if (isUniversalCard && card.universal?.last_recording_marker',start);
const rows=source.slice(start,end); // Includes the layout_sections guard's closing brace.
for(const [got,total,want] of [[0,0,0],[0,200,0],[1,200,1],[198,200,99],[199,200,99],[200,200,100],[201,200,100]]) {
  const summary={unlocked:got,total}, expected=`${got} / ${total} · ${want}%`;
  assert(text(c.TrophyModal({summary,onClose(){}})).includes(expected),'modal '+expected);
  assert(text(c.TrophyPill({summary})).includes(expected),'pill '+expected);
  for(const native of [false,true]) {
    c.ach=native?{got,total}:null;
    c.card={universal:{achievements_unlocked:got,achievements_total:total}};
    const facts=vm.runInContext('(()=>{const facts=[];const isUniversalCard=false;let promotedNextAch=false;if(true){'+rows+'return facts;})()',c);
    assert.equal(facts.length,got>0?1:0);
    if(got>0)assert.equal(facts[0].value,expected,(native?'native':'fallback')+' fact');
  }
}
"""
    result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True,
                            text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def backend(tmp_path, monkeypatch):
    monkeypatch.setenv('CONTINUE_HOME', str(tmp_path))
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    for name in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA'):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    monkeypatch.setattr('urllib.request.urlopen', mock.Mock(side_effect=AssertionError('Network denied')))
    monkeypatch.setitem(sys.modules, 'decky', types.SimpleNamespace(
        DECKY_PLUGIN_RUNTIME_DIR=str(tmp_path), logger=logging.getLogger('deck-a-offline')))
    monkeypatch.setitem(sys.modules, 'hltb', types.SimpleNamespace(HLTB=object))
    from ddsaves import _common
    for name in ('steam_roots', 'steam_libraries', 'documents_dirs', 'game_dirs', 'steam_userdata', 'proton_user'):
        monkeypatch.setattr(_common, name, lambda *a, **kw: [])
    spec = importlib.util.spec_from_file_location('deck_a_offline', ROOT / 'plugin/main.py')
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    plugin = main.Plugin()
    plugin._is_standalone = lambda: True
    plugin._media = lambda: types.SimpleNamespace(status=lambda: {'cached_backgrounds':0}, media_for=lambda *a: {})
    plugin._adult_game = lambda *a: False
    plugin._sfw_hidden = lambda *a: False
    plugin._about_cache = lambda: {}
    plugin._apply_icons = lambda *a: None
    plugin._shortcut_userdata_dirs = lambda: []
    return main, plugin, tmp_path


@pytest.mark.parametrize('kind', ['posix', 'windows', 'message'])
def test_reader_diagnostics_never_expose_personal_data(backend, monkeypatch, caplog, kind):
    main, plugin, root = backend
    import reader_sandbox
    # Build synthetic fixtures at runtime so the public-source privacy scan stays strict.
    steamid = '76561198' + '0' * 9
    message = {
        'posix': '/'.join(('', 'home', 'SYNTHETIC_PERSON', '.steam', 'steam', 'userdata', steamid, 'save.dat')),
        'windows': '\\'.join(('C:', 'Users', 'SYNTHETIC_PERSON', 'Steam', 'userdata', steamid, 'save.dat')),
        'message': f'failed for SYNTHETIC_PERSON ({steamid})',
    }[kind]
    monkeypatch.setattr(main.deck_saves, '_LAST_REASONS', {})
    monkeypatch.setitem(main.deck_saves.READERS, 42, main.deck_saves._plain('synthetic'))
    monkeypatch.setattr(reader_sandbox, 'read_card', lambda *a: {'error': message})
    with caplog.at_level(logging.INFO, logger='continue.deck_saves'):
        error = main.deck_saves.read(42, root)
        assert error['error']
        main.deck_saves._record_empty_reason('synthetic', 42, message)
        # Empty-save reasons take the same safe path through the real reader wrapper.
        monkeypatch.setattr(reader_sandbox, 'read_card', lambda *a: {'reason': message})
        assert main.deck_saves.read(42, root) is None
    assert 'reader_empty' in caplog.text

    async def read(*args):
        return {'error': message}
    plugin._read_card_save = read
    plugin._write_settings({'universal_steam_facts': False})
    card = asyncio.run(plugin.get_card(42))
    # Direct exceptions, returned error dicts, and invalid appids must also be safe.
    monkeypatch.setitem(main.deck_saves.READERS, 42, lambda _: {'error': message})
    returned = main.deck_saves.read(42, root)
    monkeypatch.setitem(main.deck_saves.READERS, 42, mock.Mock(side_effect=RuntimeError(message)))
    raised = main.deck_saves.read(42, root)
    invalid = main.deck_saves.read(message, root)
    output = json.dumps([error, returned, raised, invalid, card]) + caplog.text
    for secret in (message, 'SYNTHETIC_PERSON', steamid):
        assert secret not in output
    assert card['deck_error'] and card['progress_state'] == 'reader_error'


@pytest.mark.parametrize('last,minutes,expected', [
    ('-1', '-12', (None, None)), ('0', '0', (None, 0)),
    ('1700000000', '10', (1700000000, 10)), ('invalid', 'invalid', (None, None)),
])
def test_localconfig_domains_reach_card_without_negative_values(backend, monkeypatch, last, minutes, expected):
    main, plugin, root = backend
    import steam_account
    import steam_local_facts as slf
    userdata = root / 'steam/userdata'
    uid = userdata / '101'
    (uid / 'config').mkdir(parents=True)
    (uid / 'config/localconfig.vdf').write_text(
        '"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "Apps" { "42" { '
        f'"LastPlayed" "{last}" "Playtime" "{minutes}"' + ' } } } } } }', encoding='utf-8')
    monkeypatch.setattr(steam_account, '_running_account', lambda: 0)
    monkeypatch.setattr(slf, '_steam_userdata_dirs', lambda: [userdata])
    async def read(*args):
        return None
    plugin._read_card_save = read
    assert slf._parse_localconfig_app(uid, userdata, '42') == expected
    assert slf._read_app_data(42) == expected
    facts = slf.get_facts(42)
    assert facts.get('last_played_ts') == expected[0]
    assert facts.get('playtime_minutes') == expected[1]
    card = asyncio.run(plugin.get_card(42))
    universal = card.get('universal') or {}
    assert universal.get('last_played_ts') == expected[0]
    assert universal.get('playtime_minutes') == expected[1]
    assert asyncio.run(plugin.get_universal_facts(42)).get('playtime_minutes') == expected[1]
    assert '-12 min' not in json.dumps(card)
    if expected == (None, 0):
        import session_delta
        assert session_delta._load_store(root)['42']['playtime_min'] == 0
        (uid / 'config/localconfig.vdf').write_text(
            '"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "Apps" { '
            '"42" { "Playtime" "10" } } } } } }', encoding='utf-8')
        assert asyncio.run(plugin.get_card(42))['session_recap'] == 'Last session: +10 min'


@pytest.mark.parametrize('note,controls', [({}, None), (None, None), (7, ''), ('keep', []), ('', False)])
def test_invalid_resume_note_rpc_preserves_existing_entry(backend, note, controls):
    main, plugin, root = backend
    plugin._resume_notes = main.ResumeNotes(str(root / 'resume_notes.json'))
    plugin._resume_notes.set_entry('400', 'keep note', 'keep controls')
    path = root / 'resume_notes.json'
    before = path.read_bytes()
    assert asyncio.run(plugin.set_resume_note(400, note, controls)) == {'error': 'invalid_input'}
    assert path.read_bytes() == before


def test_explicit_empty_resume_note_rpc_still_clears(backend):
    main, plugin, root = backend
    async def settings():
        return {}
    plugin.get_settings = settings
    plugin._resume_notes = main.ResumeNotes(str(root / 'resume_notes.json'))
    plugin._resume_notes.set('400', 'keep note')
    assert asyncio.run(plugin.set_resume_note(400, '')) is None
    assert plugin._resume_notes.get('400') is None
    plugin._resume_notes.set_entry('400', 'keep note', 'keep controls')
    assert asyncio.run(plugin.set_resume_note(400, '', ''))['note'] == ''
    assert plugin._resume_notes.get_entry('400')['controls'] == ''


def deck_release(backend, monkeypatch, *, tag='v0.3.1', flags=None, checksum=None, missing=False):
    _, plugin, _ = backend
    assets = []
    for version in ('0.2.0', '0.3.1'):
        name = f'continue-deck-{version}.zip'
        for suffix in ('', '.sha256'):
            if missing and version == '0.3.1' and suffix:
                continue
            assets.append({'name': name + suffix, 'browser_download_url':
                f'https://github.com/{plugin.REPO}/releases/download/v{version}/{name}{suffix}'})
    release = {'tag_name': tag, 'assets': assets, **(flags or {})}
    calls = []
    def fetch(request, limit):
        calls.append(request.full_url)
        if request.full_url.endswith('/latest'):
            return json.dumps(release).encode()
        return checksum if checksum is not None else (('A' * 64) + '  continue-deck-0.3.1.zip\n').encode()
    monkeypatch.setattr(plugin, '_release_bytes', fetch)
    monkeypatch.setattr(plugin, '_current_version', lambda: '0.3.0')
    return plugin, calls


@pytest.mark.parametrize('tag,flags', [
    ('oops999', {}), ('vv0.3.1', {}), ('0.3', {}), ('0.3.1-beta', {}),
    ('0.3.1+build', {}), ('0.03.1', {}), ('v0.3.1', {'draft': True}),
    ('v0.3.1', {'prerelease': True}),
])
def test_deck_rejects_invalid_or_unstable_release(backend, monkeypatch, tag, flags):
    plugin, calls = deck_release(backend, monkeypatch, tag=tag, flags=flags)
    result = asyncio.run(plugin.check_update(force=True))
    assert not result['available'] and result['error']
    assert len(calls) == 1


@pytest.mark.parametrize('tag', ['v0.3.1', '0.3.1'])
def test_deck_selects_exact_version_assets_and_named_checksum(backend, monkeypatch, tag):
    plugin, calls = deck_release(backend, monkeypatch, tag=tag)
    result = asyncio.run(plugin.check_update(force=True))
    assert result['available'] and result['latest'] == '0.3.1'
    assert result['url'].endswith('/continue-deck-0.3.1.zip')
    assert calls[-1].endswith('/continue-deck-0.3.1.zip.sha256')
    assert result['sha256'] == 'a' * 64


@pytest.mark.parametrize('checksum,missing', [
    (None, True), (b'a' * 64 + b'  continue-deck-0.2.0.zip\n', False),
    (b'a' * 64 + b'\n' + b'b' * 64, False),
    (b'a' * 64 + b'  continue-deck-0.3.1.zip \n', False),
    (b'prefix ' + b'a' * 64 + b' suffix', False),
])
def test_deck_rejects_missing_or_mismatched_checksum(backend, monkeypatch, checksum, missing):
    plugin, _ = deck_release(backend, monkeypatch, checksum=checksum, missing=missing)
    result = asyncio.run(plugin.check_update(force=True))
    assert not result['available'] and result['error']


def test_deck_version_comparison_is_numeric_and_cached_metadata_is_bound(backend, monkeypatch):
    _, plugin, data = backend
    assert plugin._version_tuple('0.10.0') > plugin._version_tuple('0.3.1')
    monkeypatch.setattr(plugin, '_current_version', lambda: '0.3.0')
    (data / 'update.json').write_text(json.dumps({'at': time.time(), 'rel': {
        'version': '0.3.1', 'sha256': 'a' * 64,
        'url': f'https://github.com/{plugin.REPO}/releases/download/v0.2.0/continue-deck-0.2.0.zip'}}))
    assert not asyncio.run(plugin.check_update())['available']


def test_qam_status_uses_cached_results_without_scanning(backend):
    main, plugin, _ = backend
    reads = []

    async def run():
        statuses = await asyncio.gather(*(plugin.get_status() for _ in range(5)))
        assert not reads, f'QAM opens triggered {len(reads)} reader calls'
        assert all(s['save_games'] is None and s['save_games_state'] == 'unknown' for s in statuses)
        await plugin._read_card_save(367520)
        status = await plugin.get_status()
        assert status['save_games'] == 1 and status['save_games_state'] == 'partial'
        assert len(reads) == 1

    def read(*args):
        reads.append(args[0])
        return {'save': {'place':'fixture'}}

    with mock.patch.object(main.deck_saves, 'read', side_effect=read):
        asyncio.run(run())


def test_qam_timed_out_reader_stays_unknown_and_reopens_do_not_stack_jobs(backend):
    main, plugin, _ = backend
    release = threading.Event()
    reads = []
    original_wait = asyncio.wait_for

    async def short_deadline(future, timeout):
        return await original_wait(future, 0.015)

    def read(*args):
        reads.append(args[0])
        assert release.wait(2), 'fixture reader was not released'
        return {'save': {'place':'fixture'}}

    async def run():
        try:
            result = await plugin._read_card_save(367520)
            assert result.get('error') == 'reader_unavailable'
            statuses = await asyncio.gather(*(plugin.get_status() for _ in range(5)))
            assert reads == [367520], f'QAM stacked reader work: {reads}'
            assert all(s['save_games'] is None and s['save_games_state'] == 'unknown' for s in statuses)
        finally:
            release.set()
        # The existing card job is consumed rather than submitting a replacement.
        result = await plugin._read_card_save(367520)
        assert result['save']['place'] == 'fixture'
        assert (await plugin.get_status())['save_games'] == 1
        assert reads == [367520]

    with mock.patch.object(main.deck_saves, 'read', side_effect=read), mock.patch.object(main.asyncio, 'wait_for', side_effect=short_deadline):
        asyncio.run(run())


def test_community_reader_without_save_waits_but_invalid_definition_is_unsupported(backend):
    main, plugin, data = backend
    import community_readers
    spec = {'version':1, 'format':'json', 'root':'documents', 'path':'Fixture/save.json',
            'facts':[{'id':'level', 'label':'Level', 'path':'player.level'}]}
    assert community_readers.import_reader_spec(data, 999999, spec)['ok']
    with mock.patch.object(main.steam_local_facts, 'get_facts', return_value={}):
        card = asyncio.run(plugin.get_card(999999, 'Fixture'))
        assert card['progress_state'] == 'no_save', card['progress_state']
        (data / 'community_readers/999999.json').write_bytes(b'{"version":999}')
        card = asyncio.run(plugin.get_card(999999, 'Fixture'))
        assert card['progress_state'] == 'unsupported'


def test_optional_hltb_cache_error_cannot_break_save_card(backend):
    main, plugin, _ = backend
    plugin.hltb = types.SimpleNamespace(cached=mock.Mock(side_effect=AttributeError('malformed cache')))
    local = {'save': {'place': 'Forest', 'progress': {}}, 'facts': [], '_r': {'proven': ['place']}}
    with mock.patch.object(main.deck_saves, 'read', return_value=local), \
         mock.patch.object(main.steam_local_facts, 'get_facts', return_value={}):
        card = asyncio.run(plugin.get_card(999999, 'Fixture'))
    assert card['block']['title'] == 'Forest'
    assert card['progress_state'] == 'ready'
    assert card['hltb'] is None


def test_empty_trophy_watcher_backs_off_without_delaying_active_sources(tmp_path):
    import trophy_watcher
    watcher = trophy_watcher.TrophyWatcher(tmp_path, rpcs3_roots=[], shadps4_roots=[])
    delays = []

    def wait(delay):
        delays.append(delay)
        watcher._stop.set()
        return True

    # Observe the actual loop's wait argument without threads, real time, or user files.
    with mock.patch.object(watcher, '_scan_files', return_value={}), mock.patch('threading.Event.wait', side_effect=wait):
        watcher._loop(watcher._stop)
    assert delays and delays[0] >= 15, f'idle watcher interval={delays}'
    watcher._stop.clear()
    watcher.set_game_running(True)
    delays.clear()
    with mock.patch.object(watcher, '_scan_files', return_value={}), mock.patch('threading.Event.wait', side_effect=wait):
        watcher._loop(watcher._stop)
    assert delays == [0.5], f'in-game watcher interval={delays}'


def test_trophy_game_launch_wakes_idle_scan_and_stop_cleans_thread(tmp_path):
    import trophy_watcher
    watcher = trophy_watcher.TrophyWatcher(tmp_path, rpcs3_roots=[], shadps4_roots=[])
    initial, resumed = threading.Event(), threading.Event()
    scans = []

    def scan():
        scans.append(1)
        (initial if len(scans) == 1 else resumed).set()
        return {}

    with mock.patch.object(watcher, '_scan_files', side_effect=scan):
        watcher.set_game_running(False)
        watcher.start()
        try:
            assert initial.wait(1), 'initial baseline missing'
            watcher.set_game_running(True)
            assert resumed.wait(1), 'launch remained asleep for the idle interval'
        finally:
            watcher.stop()
    assert not watcher.active


def test_trophy_scan_counts_per_virtual_minute(tmp_path):
    import trophy_watcher
    for running, expected in [(False, 4), (True, 120)]:
        watcher = trophy_watcher.TrophyWatcher(tmp_path, rpcs3_roots=[], shadps4_roots=[])
        watcher.set_game_running(running)
        elapsed, scans = [0.0], []

        def wait(delay):
            elapsed[0] += delay
            if elapsed[0] > 60:
                watcher._stop.set()
            return False

        with mock.patch.object(watcher, '_scan_files', side_effect=lambda: scans.append(elapsed[0]) or {}), mock.patch('threading.Event.wait', side_effect=wait):
            watcher._loop(watcher._stop)
        assert len(scans) - 1 == expected  # Separate the startup baseline from periodic work.
        print(f'running={running}: periodic scans/min={len(scans) - 1}; startup scans=1')


@pytest.mark.parametrize('case', ['layout', 'proton', 'protonObserver', 'protonResume', 'homeCache'])
def test_night_game_switch_races(case):
    result = subprocess.run(['node', str(ROOT / 'tests/deck/reliability.cjs'), case],
                            cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('setter,value,key', [
    ('set_game_bg', 'image', 'game_bg'),
    ('set_game_source', 'youtube', 'game_source'),
])
@pytest.mark.parametrize('setting,changed', [('sfw_mode', True), ('home_music', False)])
def test_game_settings_merge_after_metadata_await(backend, monkeypatch, setter, value, key, setting, changed):
    main, plugin, _ = backend
    del plugin._sfw_hidden
    saved = {'sfw_mode': False, 'home_music': True, 'game_bg': {}, 'game_source': {}}
    plugin._settings_reader = lambda _: json.loads(json.dumps(saved))
    plugin._write_settings = lambda settings: saved.update(json.loads(json.dumps(settings)))
    plugin._sync_trophy_watcher = lambda _: None
    cache = {'400:en': {'content_descriptors': {'ids': [3]}}}

    async def exercise():
        async def load():
            # Both the old hidden check and the fixed preload pass this boundary.
            await asyncio.sleep(0)
            return cache

        async def old_hidden(appid, settings):
            return main.is_sfw_hidden_cached(appid, await load(), settings, require_verified=True)

        monkeypatch.setattr(plugin, '_about_cache_async', load)
        monkeypatch.setattr(plugin, '_sfw_hidden_async', old_hidden)

        result, change, _ = await asyncio.gather(
            getattr(plugin, setter)(400, value), plugin.set_setting(setting, changed),
            plugin.set_setting(key, {'401': value}))
        assert change[setting] is changed
        assert saved[setting] is changed
        assert saved[key]['401'] == value
        if setting == 'sfw_mode':
            assert result is None and '400' not in saved[key]
        else:
            assert result == value and saved[key]['400'] == value

    asyncio.run(exercise())


def test_settings_transactions_preserve_pc_normalization(backend):
    main, _, root = backend
    # Use the shipped PC settings overrides without Backend startup/discovery.
    tree = ast.parse((ROOT / 'pc/gamehub_bp.py').read_text(encoding='utf-8'))
    cls = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == 'PCPlugin')
    cls.body = [n for n in cls.body if getattr(n, 'name', '') in
                ('get_settings', '_get_settings', '_settings_reader')]
    saved = {'disk_limit_gb': 64, 'preset': 'maximum', 'media_quality': 2160}
    env = {'main': main, 'config': types.SimpleNamespace(root=root),
           'read_json': lambda *a, **kw: dict(saved)}
    exec(compile(ast.Module(body=[cls], type_ignores=[]), '<PC settings>', 'exec'), env)
    plugin = env['PCPlugin']()
    plugin._is_standalone = lambda: True
    plugin._write_settings = lambda settings: saved.update(settings)
    plugin._sync_trophy_watcher = lambda _: None
    plugin._about_cache = lambda: {}

    async def exercise():
        await plugin.set_game_bg(400, 'image')
        assert saved['disk_limit_gb'] == 64
        await plugin.set_game_source(400, 'youtube')
        assert saved['disk_limit_gb'] == 64
        await plugin.set_setting('home_music', False)
        assert saved['disk_limit_gb'] == 64
        assert saved['media_quality'] == 2160 and saved['preset'] == 'maximum'

    asyncio.run(exercise())


@pytest.mark.parametrize('during_read', [False, True])
def test_about_atomic_replacement_same_mtime_size(backend, monkeypatch, during_read):
    main, plugin, root = backend
    del plugin._about_cache
    del plugin._sfw_hidden
    path = root / 'about.json'
    path.write_text(json.dumps({'400:en': {'content_descriptors': {'ids': [1]}}}), encoding='utf-8')
    st = path.stat()
    replacement = root / 'about.next'
    replacement.write_text(path.read_text(encoding='utf-8').replace('[1]', '[3]'), encoding='utf-8')
    main.os.utime(replacement, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert replacement.stat().st_size == st.st_size
    assert replacement.stat().st_mtime_ns == st.st_mtime_ns

    if during_read:
        original = main._read_json

        def read(p):
            result = original(p)
            replacement.replace(path)
            return result

        with monkeypatch.context() as patch:
            patch.setattr(main, '_read_json', read)
            assert not plugin._about_cache()  # Never publish the replaced read.
            assert plugin._about_snapshot is None
    else:
        assert not plugin._sfw_hidden(400, {'sfw_mode': True})
        replacement.replace(path)
    assert plugin._sfw_hidden(400, {'sfw_mode': True})
    assert asyncio.run(plugin._get_about_raw(400))['content_descriptors']['ids'] == [3]


def test_about_snapshot_reuse_external_change_and_executor(backend, monkeypatch):
    import statistics
    main, plugin, root = backend
    del plugin._about_cache
    del plugin._adult_game
    path = root / 'about.json'
    data = {f'{i}:en': {'short': 'x' * 4800, 'content_descriptors': {'ids': []}} for i in range(1, 2001)}
    path.write_text(json.dumps(data), encoding='utf-8')
    original = main._read_json
    threads = []
    def read(p):
        threads.append(threading.get_ident())
        return original(p)
    monkeypatch.setattr(main, '_read_json', read)
    async def exercise():
        times = []
        for _ in range(9):
            start = time.perf_counter()
            row = await plugin._get_about_raw(1)
            assert not plugin._adult_game(1, {})
            assert len(row['short']) == 4800
            times.append((time.perf_counter() - start) * 1000)
        print(f'ABOUT 2000: parses={len(threads)}, warm_adult_and_get_ms={statistics.median(times[1:]):.3f}')
        assert len(threads) == 1
        assert threads[0] != threading.get_ident()
        snapshot = plugin._about_cache()
        assert snapshot is plugin._about_cache()
        with pytest.raises(TypeError):
            snapshot['1:en'] = {}
        with pytest.raises(TypeError):
            snapshot['1:en']['content_descriptors']['ids'].append(3)
        # Rewrites and writes through the plugin both invalidate the snapshot.
        text = path.read_text(encoding='utf-8').replace('"ids": []', '"ids": [3]', 1)
        path.write_text(text, encoding='utf-8')
        assert await plugin._adult_game_async(1, {})
        assert len(threads) == 2
        # Same-size modification still invalidates by mtime alone.
        st = path.stat()
        path.write_text(text.replace('"ids": [3]', '"ids": [4]', 1), encoding='utf-8')
        main.os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10000000))
        assert await plugin._adult_game_async(1, {})
        assert len(threads) == 3
        # A size change must invalidate even if a writer preserves mtime.
        path.write_text(text + ' ', encoding='utf-8')
        main.os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10000000))
        assert await plugin._adult_game_async(1, {})
        assert len(threads) == 4
        await asyncio.get_running_loop().run_in_executor(None, plugin._save_about, '1:en', {'is_adult': False, 'content_descriptors': {'ids': []}})
        assert not await plugin._adult_game_async(1, {})
        assert len(threads) == 5
        path.write_text('{broken', encoding='utf-8')
        await plugin._about_cache_async()
        assert plugin._sfw_hidden(1, {'sfw_mode': True}) is False  # fixture override
        assert main.Plugin._sfw_hidden(plugin, 1, {'sfw_mode': True}) is True
    asyncio.run(exercise())


@pytest.mark.parametrize('status', [404, 500])
def test_protondb_closes_http_errors(backend, monkeypatch, status):
    import io
    import urllib.error
    main, plugin, _ = backend
    body = io.BytesIO(b'fixture')
    error = urllib.error.HTTPError('https://example.com', status, 'fixture', {}, body)
    monkeypatch.setattr(main.urllib.request, 'urlopen', mock.Mock(side_effect=error))
    if status == 404:
        assert plugin._fetch_protondb(400) == {'tier': None}
    else:
        with pytest.raises(urllib.error.HTTPError):
            plugin._fetch_protondb(400)
    assert body.closed
