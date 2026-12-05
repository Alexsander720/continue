"""Standalone Deck music works independently of AC-only video work."""
import asyncio
import json
from pathlib import Path
import sys
import pytest
from test_support import main_module,as_release

MODULES=Path(__file__).resolve().parents[2]/'plugin/py_modules'
sys.path.insert(0,str(MODULES))


def plugin(tmp_path):
    from deck_music_backend import with_music
    module=main_module(tmp_path);as_release(module,tmp_path)
    return with_music(module.Plugin,module.DATA)()


def test_owner_methods_never_construct_optional_deck_runtime(tmp_path):
    from deck_music_backend import with_music
    module=main_module(tmp_path)
    owner_dir=tmp_path/'owner'
    (owner_dir/'py_modules').mkdir(parents=True)
    (owner_dir/'py_modules/deck_saves_private.py').write_text('READERS = {}\n',encoding='utf-8')
    module.__file__=str(owner_dir/'main.py')
    p=with_music(module.Plugin,module.DATA)()
    assert asyncio.run(p.refresh_music(42))=={'ok':False,'standalone':False}
    assert not Path(module.DATA).exists()


def test_music_preparation_on_battery_never_builds_video(tmp_path):
    p=plugin(tmp_path);calls=[]
    p._music_allowed=lambda:True
    p._write_settings({'theme_music_consent':True,'hub_music':True,'home_music':True})
    class Manager:
        def prepare_music(self,*args,**kw):calls.append((args,kw));return {'ok':True}
    p._media=lambda:Manager()
    async def check():
        queued=await p.refresh_music(42,'Fixture');assert queued['pending']
        for _ in range(20):
            state=await p.music_job_status(queued['job'])
            if state['done']:return state
            await asyncio.sleep(.01)
    assert asyncio.run(check())['result']['ok']
    assert len(calls)==1 and calls[0][0][0]==42


def test_music_preferences_validated_and_no_track_blocks_work(tmp_path):
    p=plugin(tmp_path)
    assert asyncio.run(p.set_setting('music_volume',.2))['music_volume']==.2
    assert asyncio.run(p.set_setting('music_volume',float('nan')))['music_volume']==.2
    assert asyncio.run(p.set_music_choice(42,'none'))['ok']
    assert asyncio.run(p.refresh_music(42))['disabled']
    assert not asyncio.run(p.set_music_choice('../42','auto'))['ok']


def test_music_manager_retries_explicitly_and_has_short_auto_cooldown(tmp_path):
    from deck_music_media import DeckMediaManager
    clock=[1000];m=DeckMediaManager(tmp_path,now=lambda:clock[0]);calls=[]
    def broken(*args):calls.append(1);raise OSError('offline fixture')
    m.build_theme=broken
    s={'theme_music_consent':True,'home_music':True}
    m.prepare_music(42,'Fixture',s);m.prepare_music(42,'Fixture',s)
    assert len(calls)==1
    m.prepare_music(42,'Fixture',s,force=True);assert len(calls)==2
    clock[0]+=901;m.prepare_music(42,'Fixture',s);assert len(calls)==3


def test_music_setup_returns_job_without_waiting_for_tools(tmp_path):
    p=plugin(tmp_path);p._music_allowed=lambda:True
    p._media_work_allowed=lambda:True
    p._power_sync=lambda:{'ac':True,'battery':80}
    class Runtime:
        def prepare(self,consent):return {'ok':True}
    class Manager:
        runtime=Runtime()
        def install_ytdlp(self,*args):return {'ok':True}
    p._media=lambda:Manager()
    async def check():
        assert (await p.setup_deck_music(False))['consent_required']
        job=await p.setup_deck_music(True)
        assert job['pending']
        for _ in range(20):
            s=await p.music_job_status(job['job'])
            if s['done']:
                assert s['result']['ok'];break
            await asyncio.sleep(.01)
        settings=await p.get_settings()
        assert settings['theme_music_consent'] and settings['home_music'] and settings['hub_music']
    asyncio.run(check())


def test_heavy_setup_waits_for_charging(tmp_path):
    p=plugin(tmp_path);p._music_allowed=lambda:True;p._media_work_allowed=lambda:False
    p._power_sync=lambda:{'ac':False,'battery':25}
    p._media=lambda:pytest.fail('runtime must not be constructed below the setup battery threshold')
    async def check():
        job=await p.setup_deck_music(True)
        await asyncio.sleep(0)
        return await p.music_job_status(job['job'])
    assert asyncio.run(check())['result']['deferred']=='charging_required'


def test_set_setting_rollback_and_deck_music_never_wipe_on_read_or_write_errors(tmp_path, monkeypatch):
    """Regression (VERIFY-R15 #1 & #2): failed writes roll back s[key] without syncing watcher; Deck music/ytdlp never wipe settings.json."""
    p = plugin(tmp_path)
    p._music_allowed = lambda: True
    p._media_work_allowed = lambda: True
    p._power_sync = lambda: {'ac': True, 'battery': 100}
    sp = Path(p._settings_path())
    sp.parent.mkdir(parents=True, exist_ok=True)
    initial = {'sfw_mode': True, 'sfw_hidden_appids': [777010], 'music_volume': 0.6}
    sp.write_text(json.dumps(initial), encoding='utf-8')
    saved_before = sp.read_bytes()

    # 1. Bug #1: _write_settings PermissionError rolls back s['sfw_mode'] to True and does NOT call _sync_trophy_watcher
    synced = []
    p._sync_trophy_watcher = lambda s: synced.append(dict(s))
    orig_write = p._write_settings
    p._write_settings = lambda _s: (_ for _ in ()).throw(PermissionError('disk locked'))
    res = asyncio.run(p.set_setting('sfw_mode', False))
    assert res.get('write_error')
    assert res['sfw_mode'] is True, f"Unsaved False leaked in set_setting result: {res}"
    assert synced == [], f"TrophyWatcher must not sync on failed write: {synced}"
    assert sp.read_bytes() == saved_before

    # DeckMusicPlugin.set_setting('music_volume') and set_music_choice return clean errors instead of raw PermissionError
    vol_res = asyncio.run(p.set_setting('music_volume', 0.2))
    assert vol_res.get('write_error') and vol_res['music_volume'] == 0.6
    ch_res = asyncio.run(p.set_music_choice(42, 'none'))
    assert ch_res.get('ok') is False and ch_res.get('error')
    assert sp.read_bytes() == saved_before

    # 2. Bug #2: corrupt settings.json must NOT be wiped by music_volume, set_music_choice, setup_deck_music, or install_ytdlp
    p._write_settings = orig_write
    corrupt = b'{"sfw_mode": true, "sfw_hidden_appids": [777010'
    sp.write_bytes(corrupt)
    vol_c = asyncio.run(p.set_setting('music_volume', 0.2))
    assert vol_c.get('write_error')
    assert sp.read_bytes() == corrupt
    ch_c = asyncio.run(p.set_music_choice(42, 'none'))
    assert ch_c.get('ok') is False
    assert sp.read_bytes() == corrupt
    yt_c = asyncio.run(p.install_ytdlp(True, False, 'youtube'))
    assert yt_c.get('ok') is False
    assert sp.read_bytes() == corrupt

    class _Rt:
        def prepare(self, consent):
            return {'ok': True}

    class _Mgr:
        runtime = _Rt()
        def install_ytdlp(self, *args):
            return {'ok': True}

    p._media = lambda: _Mgr()
    async def _run_setup():
        job = await p.setup_deck_music(True)
        for _ in range(30):
            st = await p.music_job_status(job['job'])
            if st['done']:
                return st['result']
            await asyncio.sleep(0.01)
        return {}
    setup_res = asyncio.run(_run_setup())
    assert setup_res.get('ok') is False
    assert sp.read_bytes() == corrupt
