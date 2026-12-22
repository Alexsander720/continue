"""Offline regressions for Deck audit E10/E13/E14/E15/E16 (synthetic data only)."""
import asyncio
import base64
import io
import os
import random
import struct
import subprocess
from unittest.mock import Mock
import zlib

import pytest

import standalone_media as sm
from deck_music_backend import with_music
from deck_music_media import DeckMediaManager
from test_support import main_module, as_release


SETTINGS = {'preset': 'light', 'disk_limit_gb': 1}


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    import socket
    def denied(*args, **kwargs):
        raise AssertionError('network forbidden in Deck audit regression tests')
    monkeypatch.setattr(sm.urllib.request, 'urlopen', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)


@pytest.fixture
def plugin(tmp_path, monkeypatch):
    module = main_module(tmp_path)
    as_release(module, tmp_path)
    running = Mock(return_value=False)
    monkeypatch.setattr(module.Plugin, '_running_game', staticmethod(running))
    p = with_music(module.Plugin, module.DATA)()
    p._power_sync = lambda: {'ac': True, 'battery': 80}
    p._sync_trophy_watcher = lambda *a: None
    return p, running


@pytest.mark.parametrize('failure', [OSError('offline'), TimeoutError('timeout'),
                                   subprocess.TimeoutExpired('fixture', 1)])
def test_transient_video_failure_retries_with_bounded_backoff(tmp_path, failure):
    clock = [100000.0]
    m = DeckMediaManager(tmp_path, now=lambda: clock[0])
    m.build_steam = Mock(side_effect=failure)
    for attempt in range(7):
        result = m.build(42, 'Fixture', SETTINGS)
        assert not result['ok']
        blocked = m.build(42, 'Fixture', SETTINGS)
        delay = blocked['retry_at'] - clock[0]
        print(f'attempt={attempt + 1}; calls={m.build_steam.call_count}; retry_delay={delay}s')
        assert 1 <= delay <= 900, f'transient retry delay is {delay}s'
        assert m.build_steam.call_count == attempt + 1
        clock[0] += delay + 1


def test_confirmed_absent_movie_keeps_long_negative_cache(tmp_path):
    clock = [100000.0]
    m = DeckMediaManager(tmp_path, now=lambda: clock[0])
    m.store_data = Mock(return_value={'name': 'Fixture', 'movies': []})
    m._cache_store_images = Mock()
    assert not m.build(42, 'Fixture', SETTINGS)['ok']
    clock[0] += 3600
    assert m.build(42, 'Fixture', SETTINGS)['retry_at'] == 100000 + 7 * 86400
    assert m.store_data.call_count == 1


def test_unavailable_store_metadata_is_transient(tmp_path):
    m = DeckMediaManager(tmp_path, now=lambda: 100000)
    m.store_data = Mock(return_value={})
    m._cache_store_images = Mock()
    m.build(42, 'Fixture', SETTINGS)
    delay = m.build(42, 'Fixture', SETTINGS)['retry_at'] - 100000
    assert delay <= 900, f'unavailable metadata retry delay is {delay}s'


def test_legacy_failed_state_gets_short_retry_and_force_bypasses_it(tmp_path):
    m = DeckMediaManager(tmp_path, now=lambda: 103600)
    m._save_state({'attempts': {'42:steam': {'ok': False, 'at': 100000, 'error': 'OSError'}}})
    m.build_steam = Mock(side_effect=OSError('offline'))
    m.build(42, 'Fixture', SETTINGS)
    assert m.build_steam.call_count == 1
    m.build(42, 'Fixture', SETTINGS, force=True)
    assert m.build_steam.call_count == 2


def test_pre_cache_enforcement_oserror_is_a_retryable_result(tmp_path):
    m = DeckMediaManager(tmp_path, now=lambda: 100000)
    m.enforce_limit = Mock(side_effect=OSError('fixture cache unavailable'))
    result = m.build(42, 'Fixture', SETTINGS)
    assert not result['ok'] and result['error'] == 'OSError'
    assert 1 <= result['retry_at'] - 100000 <= 900


def test_music_off_does_not_cancel_idle_or_background_manager(plugin):
    p, _ = plugin
    m = p._media()
    m.build_steam = Mock(return_value={'ok': True})
    asyncio.run(p.set_setting('theme_music_consent', False))
    result = p._media().build(42, 'Fixture', SETTINGS)
    assert result['ok'], result
    assert not m._cancelled
    assert p._media() is m


def test_music_off_stops_active_music_but_next_video_can_build(plugin):
    p, _ = plugin
    m = p._media()
    p._music_operation = True
    asyncio.run(p.set_setting('theme_music_consent', False))
    with pytest.raises(RuntimeError, match='cancelled'):
        m._checkpoint()
    p._music_operation = False
    next_manager = p._media()
    next_manager.build_steam = Mock(return_value={'ok': True})
    result = next_manager.build(42, 'Fixture', SETTINGS)
    assert result['ok'], result


def test_music_off_invalidates_queued_loader_job(plugin):
    p, _ = plugin
    async def scenario():
        async with p._media_lock():
            work = Mock()
            job = p._music_job(('loader', False), work)
            await asyncio.sleep(0)
            await p.set_setting('theme_music_consent', False)
        await p._music_jobs[job['job']][1]
        assert not work.called, 'queued music work started after consent was revoked'
    asyncio.run(scenario())


def test_cached_video_enforces_lower_budget_and_keeps_returned_file(tmp_path, monkeypatch):
    m = DeckMediaManager(tmp_path)
    m.media.mkdir()
    old, current = m.media / '1_steam.mp4', m.media / '42_steam.mp4'
    old.write_bytes(b'old fixture')
    current.write_bytes(b'current fixture')
    os.utime(old, (1, 1))
    os.utime(current, (2, 2))
    original_stat = type(current).stat
    def sized(path, *args, **kwargs):
        st = original_stat(path, *args, **kwargs)
        if path in (old, current):
            values = list(st)
            values[6] = 600 * 1024 ** 2
            return os.stat_result(values)
        return st
    monkeypatch.setattr(type(current), 'stat', sized)
    m._asset = lambda appid, source: current if current.exists() else None
    result = m.build(42, 'Fixture', SETTINGS)
    assert not old.exists(), 'cached return skipped eviction after lowering budget to 1 GB'
    assert result['ok'] and result['cached'] and current.exists()
    assert m._cache_bytes() <= 1024 ** 3


def test_download_avoids_cache_walk_per_chunk(tmp_path):
    m = sm.MediaManager(tmp_path, urlopen=lambda *a, **kw: io.BytesIO(b'x' * 1024 ** 2))
    original = m._cache_bytes
    m._cache_bytes = Mock(wraps=original)
    destination = m.media / '42_source.part'
    assert m._stream('https://offline.invalid/fixture', destination) == 1024 ** 2
    print(f'cache_walks_per_1MiB={m._cache_bytes.call_count}')
    assert m._cache_bytes.call_count <= 3, f'cache walks: {m._cache_bytes.call_count}'


def test_running_game_snapshot_expires_and_ui_context_stays_immediate(plugin, monkeypatch):
    import time
    p, running = plugin
    clock = [1000.0]
    monkeypatch.setattr(time, 'monotonic', lambda: clock[0])
    for _ in range(20):
        assert p._deck_work_allowed()
    assert running.call_count == 1, f'/proc snapshots: {running.call_count}'
    running.return_value = True
    clock[0] += 1.1
    assert not p._deck_work_allowed()
    assert running.call_count == 2
    running.return_value = False
    clock[0] += 1.1
    assert p._deck_work_allowed()
    asyncio.run(p.set_media_context(True))
    assert not p._deck_work_allowed()


def test_chunk_accounting_still_enforces_budget_and_immediate_cancellation(tmp_path):
    m = sm.MediaManager(tmp_path, urlopen=lambda *a, **kw: io.BytesIO(b'x' * 1024 ** 2))
    m._limit_bytes = sm.CHUNK_BYTES * 2
    with pytest.raises(RuntimeError, match='budget'):
        m._stream('https://offline.invalid/fixture', m.media / '42_source.part')
    assert (m.media / '42_source.part').stat().st_size <= m._limit_bytes
    m.cancel()
    with pytest.raises(RuntimeError, match='cancelled'):
        m._checkpoint()


def test_free_space_guard_remains_live_with_cached_size(tmp_path, monkeypatch):
    free = [10 ** 12]
    monkeypatch.setattr(sm.shutil, 'disk_usage', lambda _: type('Usage', (), {'free': free[0]})())
    m = sm.MediaManager(tmp_path)
    m._check_space(0)
    free[0] = 0
    with pytest.raises(RuntimeError, match='free disk'):
        m._check_space(0)


def synthetic_png(seed=42):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    rng = random.Random(seed)
    pixels = b''.join(b'\0' + rng.randbytes(1024) for _ in range(1024))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1024, 1024, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b''))


def test_preview_is_small_cached_by_path_mtime_and_size(tmp_path, monkeypatch):
    import steam_local_facts as slf
    ud = tmp_path / 'userdata'
    shots = ud / '42/760/remote/999999/screenshots'
    shots.mkdir(parents=True)
    image = shots / 'fixture.png'
    png = synthetic_png()
    image.write_bytes(png)
    monkeypatch.setattr(slf, '_resolve_userdata_dirs', lambda *a: [ud])
    monkeypatch.setattr(slf, '_uid_dirs', lambda *a: [ud / '42'])
    run = Mock(wraps=subprocess.run)
    monkeypatch.setattr(subprocess, 'run', run)
    read = Mock(wraps=slf.bounded_read_bytes)
    monkeypatch.setattr(slf, 'bounded_read_bytes', read)
    first = slf.read_latest_screenshot_preview(999999)
    second = slf.read_latest_screenshot_preview(999999)
    assert first['ok'] and first == second
    data = base64.b64decode(first['data_url'].split(',')[1])
    print(f'source_bytes={len(png)}; bytes_per_refresh={len(first["data_url"])}; encoder_calls={run.call_count}')
    assert len(first['data_url']) < 16000, f'bytes/refresh={len(first["data_url"])}'
    assert data.startswith(b'\x89PNG\r\n\x1a\n')
    assert struct.unpack('>II', data[16:24]) == (80, 48)
    assert run.call_count == 1
    assert read.call_count == 1
    assert image.read_bytes() == png, 'preview encoding must never modify the screenshot'
    image.write_bytes(synthetic_png(43))
    os.utime(image, ns=(image.stat().st_atime_ns, image.stat().st_mtime_ns + 1_000_000))
    assert slf.read_latest_screenshot_preview(999999)['ok']
    assert run.call_count == 2
    same_time = image.stat().st_mtime_ns
    image.write_bytes(image.read_bytes() + b'\0')
    os.utime(image, ns=(same_time, same_time))
    assert slf.read_latest_screenshot_preview(999999)['ok']
    assert run.call_count == 3


def test_jpeg_preview_uses_supplied_optional_encoder(tmp_path, monkeypatch):
    import shutil
    import steam_local_facts as slf
    tool = shutil.which('ffmpeg')
    if not tool:
        pytest.skip('real thumbnail integration check needs ffmpeg on PATH')
    encoded = subprocess.run([tool, '-v', 'error', '-i', 'pipe:0', '-frames:v', '1',
                              '-f', 'image2pipe', '-vcodec', 'mjpeg', 'pipe:1'],
                             input=synthetic_png(), capture_output=True, timeout=3)
    assert encoded.returncode == 0
    monkeypatch.setattr(shutil, 'which', lambda _: None)
    result = slf._thumbnail_data_url(encoded.stdout, tool)
    assert result and len(result) < 16000
    data = base64.b64decode(result.split(',')[1])
    assert struct.unpack('>II', data[16:24]) == (80, 48)


def test_subprocess_size_growth_is_seen_after_snapshot_expiry(tmp_path, monkeypatch):
    import time
    clock = [1000.0]
    monkeypatch.setattr(time, 'monotonic', lambda: clock[0])
    m = sm.MediaManager(tmp_path)
    m.media.mkdir()
    target = m.media / '42_loop.part'
    m._limit_bytes = 100
    m._check_space(0)
    target.write_bytes(b'x' * 101)
    m._check_space(0)
    clock[0] += 1.1
    with pytest.raises(RuntimeError, match='budget'):
        m._check_space(0)


def test_subprocess_polling_cancels_immediately_with_warm_snapshots(plugin, monkeypatch):
    p, running = plugin
    m = p._media()
    m._checkpoint()
    m._check_space(0)
    stopped = []
    class Process:
        returncode = None
        polls = 0
        def poll(self):
            self.polls += 1
            if self.polls == 2:
                p._media_game_running = True
            return self.returncode
        def terminate(self):
            stopped.append('our fake child only')
            self.returncode = 1
        def wait(self, timeout):
            return self.returncode
    monkeypatch.setattr(sm.subprocess, 'Popen', lambda *a, **kw: Process())
    with pytest.raises(RuntimeError, match='no longer allowed'):
        m.run(['offline-fixture'])
    assert stopped == ['our fake child only']
    assert running.call_count == 1


def test_preview_without_encoder_never_sends_full_image(tmp_path, monkeypatch):
    import steam_local_facts as slf
    ud = tmp_path / 'userdata'
    shots = ud / '42/760/remote/999999/screenshots'
    shots.mkdir(parents=True)
    (shots / 'fixture.png').write_bytes(synthetic_png())
    monkeypatch.setattr(slf, '_resolve_userdata_dirs', lambda *a: [ud])
    monkeypatch.setattr(slf, '_uid_dirs', lambda *a: [ud / '42'])
    import shutil
    monkeypatch.setattr(shutil, 'which', lambda _: None)
    result = slf.read_latest_screenshot_preview(999999)
    assert not result['ok'] and not result.get('data_url'), 'full-size fallback must not be transferred'


def test_preview_prefers_steam_thumbnail_without_encoder(tmp_path, monkeypatch):
    import shutil
    import steam_local_facts as slf
    ud = tmp_path / 'userdata'
    shots = ud / '42/760/remote/999999/screenshots'
    (shots / 'thumbnails').mkdir(parents=True)
    (shots / '20261208_1.png').write_bytes(synthetic_png())
    small = bytes.fromhex('ffd8ffe0') + b'thumb' * 2000
    (shots / 'thumbnails/20261208_1.png').write_bytes(small)
    monkeypatch.setattr(slf, '_resolve_userdata_dirs', lambda *a: [ud])
    monkeypatch.setattr(slf, '_uid_dirs', lambda *a: [ud / '42'])
    monkeypatch.setattr(shutil, 'which', lambda _: None)
    run = Mock(wraps=subprocess.run)
    monkeypatch.setattr(subprocess, 'run', run)
    result = slf.read_latest_screenshot_preview(999999)
    assert result['ok'] and result['mime'] == 'image/jpeg'
    assert base64.b64decode(result['data_url'].split(',')[1]) == small
    assert run.call_count == 0, 'Steam thumbnail must not need the encoder'


def test_preview_sends_tiny_original_without_encoder(tmp_path, monkeypatch):
    import shutil
    import steam_local_facts as slf
    ud = tmp_path / 'userdata'
    shots = ud / '42/760/remote/999999/screenshots'
    shots.mkdir(parents=True)
    tiny = bytes.fromhex('89504e470d0a1a0a') + bytes(4000)
    (shots / 'tiny.png').write_bytes(tiny)
    monkeypatch.setattr(slf, '_resolve_userdata_dirs', lambda *a: [ud])
    monkeypatch.setattr(slf, '_uid_dirs', lambda *a: [ud / '42'])
    monkeypatch.setattr(shutil, 'which', lambda _: None)
    result = slf.read_latest_screenshot_preview(999999)
    assert result['ok'] and base64.b64decode(result['data_url'].split(',')[1]) == tiny


def test_pc_and_deck_media_policies_share_the_steam_build():
    # pc/ and plugin/py_modules/ each ship a copy of public_media_policy.py; a fix in one must reach the other.
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]

    def build_steam(path):
        text = (root / path).read_text(encoding='utf-8')
        start = text.index('    def build_steam')
        return text[start:text.index('\n    def ', start + 10)]
    assert build_steam('pc/public_media_policy.py') == build_steam('plugin/py_modules/public_media_policy.py')


def test_shipped_policy_copies_are_identical():
    # The PC service puts both folders on sys.path, so whichever copy is imported first must behave the same.
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    a, b = (root / p for p in ('pc/public_media_policy.py', 'plugin/py_modules/public_media_policy.py'))
    assert a.read_bytes() == b.read_bytes()
