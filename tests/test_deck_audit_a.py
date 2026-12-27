"""Deck audit A regressions. Synthetic inputs only; never connect to Steam."""
import asyncio
import importlib.util
import logging
import subprocess
import sys
import threading
import types
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))


@pytest.mark.parametrize('case', [
    'noteRace', 'hltbIndependent', 'playbackReplacement', 'homePower',
    'cacheFeedback', 'lanExpiry', 'lanPendingExpiry', 'unsupported', 'trophyIdle', 'cardSettings',
])
def test_frontend(case):
    result = subprocess.run(['node', str(ROOT / 'tests/deck/deck_audit_a.cjs'),
                             str(ROOT / 'plugin/dist/index.js'), case],
                            capture_output=True, text=True, encoding='utf8', timeout=15)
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


@pytest.mark.parametrize('case', ['layout', 'proton'])
def test_night_game_switch_races(case):
    result = subprocess.run(['node', str(ROOT / 'tests/deck/reliability.cjs'), case],
                            cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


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
