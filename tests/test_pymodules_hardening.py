"""Offline regressions for Wave 19; all media, credentials and saves are synthetic."""
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import struct
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin/py_modules'))

import community_readers as cr
import loader_transaction as lt
import local_trophies as trophies
import public_media_policy as policy
from resume_notes import ResumeNotes
import standalone_media as sm
import tester_report


def test_gvas_large_photo_album_uses_bounded_byte_budget(tmp_path):
    from ddsaves import life_is_strange_double_exposure as lis
    from test_gvas_only import _build_ue4_gvas, _fstr, _tag_ue4

    # 33 synthetic photographs exceed the recursive node limit when bytes are
    # charged as individual nodes, like the real 2 MB end-of-game album.
    photo = _tag_ue4('Image', 'ArrayProperty', struct.pack('<i', 64000) + bytes(64000), _fstr('ByteProperty'))
    entries = b''.join(_fstr(f'photo{i}') + photo + _fstr('None') for i in range(33))
    body = _tag_ue4('PhotoData', 'MapProperty', struct.pack('<ii', 0, 33) + entries,
                    _fstr('StrProperty') + _fstr('StructProperty'))
    body += _tag_ue4('PlayerSaveSlotName', 'StrProperty', _fstr('PhotoSave_2'))
    path = tmp_path / 'PhotoSave_2.sav'
    path.write_bytes(_build_ue4_gvas(body))
    before = path.read_bytes()
    assert lis._album(path) == 33
    assert path.read_bytes() == before


def test_gvas_byte_budget_is_shared_across_nested_sibling_arrays(monkeypatch):
    from ddsaves import gvas
    from test_gvas_only import _build_ue4_gvas, _fstr, _struct, _tag_ue4

    monkeypatch.setattr(gvas, 'MAX_BYTE_ARRAY_ITEMS', 8)
    array = _tag_ue4('image', 'ArrayProperty', struct.pack('<i', 5) + bytes(5), _fstr('ByteProperty'))
    assert gvas.read(_build_ue4_gvas(array))['props']['image'] == [0] * 5
    nested = _struct('first', array + _fstr('None')) + _struct('second', array + _fstr('None'))
    with pytest.raises(gvas.BudgetError, match='byte array budget'):
        gvas.read(_build_ue4_gvas(nested))


@pytest.mark.parametrize('inner,payload', [
    ('IntProperty', struct.pack('<i3i', 3, 1, 2, 3)),
    ('StrProperty', struct.pack('<i', 3) + struct.pack('<i', 2) + b'a\0' +
     struct.pack('<i', 2) + b'b\0' + struct.pack('<i', 2) + b'c\0'),
])
def test_gvas_recursive_node_budget_remains_shared(monkeypatch, inner, payload):
    from ddsaves import gvas
    from test_gvas_only import _build_ue4_gvas, _fstr, _tag_ue4

    monkeypatch.setattr(gvas, 'MAX_VALUE_NODES', 8)
    body = b''.join(_tag_ue4(name, 'ArrayProperty', payload, _fstr(inner)) for name in ('a', 'b'))
    with pytest.raises(gvas.BudgetError, match='node budget'):
        gvas.read(_build_ue4_gvas(body))


def _u(n):
    return struct.pack('>I', n)


def _box(kind, data):
    return _u(8 + len(data)) + kind + data


def _track(trackid, progressive=0, offset=0):
    entry = bytearray(86)
    entry[4:8] = b'avc1'
    entry[32:36] = struct.pack('>HH', 640, 480)
    entry += _box(b'avcC', b'\x01' + b'\0' * 6)
    entry[:4] = _u(len(entry))
    tables = _box(b'stsd', _u(0) + _u(1) + entry)
    tables += _box(b'stsz', _u(0) + _u(1 if progressive else 0) + _u(progressive))
    if progressive:
        tables += _box(b'stts', _u(0) + _u(1) + _u(progressive) + _u(1))
        tables += _box(b'stco', _u(0) + _u(1) + _u(offset))
        tables += _box(b'stsc', _u(0) + _u(1) + _u(1) + _u(progressive) + _u(1))
    mdia = _box(b'mdia', _box(b'hdlr', b'\0' * 8 + b'vide') +
                _box(b'mdhd', b'\0' * 12 + _u(1000) + _u(progressive) + b'\0' * 4) +
                _box(b'minf', _box(b'stbl', tables)))
    return _box(b'trak', _box(b'tkhd', b'\0' * 12 + _u(trackid)) + mdia)


def _fragmented(path, counts, *, tracks=1, progressive=0, per_sample=False):
    """All runs/tracks intentionally reuse the same mdat range."""
    prefix = _box(b'ftyp', b'isom' + _u(0))
    defaults = _box(b'mvex', b''.join(
        _box(b'trex', _u(0) + _u(tid) + _u(1) * 3 + _u(0)) for tid in range(1, tracks + 1)))
    moov = _box(b'moov', b''.join(_track(tid, progressive) for tid in range(1, tracks + 1)) + defaults)
    run_bytes = 20 + (4 if per_sample else 0)
    moof_size = 8 + tracks * (8 + 16 + len(counts) * run_bytes)
    run_offset = moof_size + 8
    trafs = []
    for tid in range(1, tracks + 1):
        runs = b''.join(_box(b'trun', _u(1 | (0x100 if per_sample else 0)) + _u(n) +
                              _u(run_offset) + (_u(1) if per_sample else b'')) for n in counts)
        trafs.append(_box(b'traf', _box(b'tfhd', _u(0) + _u(tid)) + runs))
    moof = _box(b'moof', b''.join(trafs))
    assert len(moof) == moof_size
    offset = len(prefix) + len(moov) + len(moof) + 8
    moov = _box(b'moov', b''.join(_track(tid, progressive, offset)
                                 for tid in range(1, tracks + 1)) + defaults)
    path.write_bytes(prefix + moov + moof + _box(b'mdat', b'\0' * max([progressive, *counts])))
    return path


def test_bmff_default_samples_are_arithmetic(tmp_path, monkeypatch):
    path = _fragmented(tmp_path / 'default.mp4', [1_000_000, 1_000_000])
    def bounded_range(n):
        assert n < 1000, 'constant samples must not be iterated'
        return range(n)
    monkeypatch.setattr(sm, 'range', bounded_range, raising=False)
    assert sm._bmff(path)['duration'] == 2000


@pytest.mark.parametrize('counts,tracks,progressive', [
    ([1_000_001, 1_000_001], 1, 0),
    ([1_000_001], 2, 0),
    ([1_000_001], 1, 1_000_001),
    ([1], 2, 1_000_001),
])
def test_bmff_sample_budget_spans_runs_and_tracks(tmp_path, counts, tracks, progressive):
    path = _fragmented(tmp_path / 'over.mp4', counts, tracks=tracks, progressive=progressive)
    with pytest.raises(ValueError, match='sample budget'):
        sm._bmff(path)


def test_bmff_checks_budget_before_per_sample_loop(tmp_path):
    # The declared run exceeds the budget left by progressive samples. Its
    # deliberately short table would raise struct.error if we entered the loop.
    path = _fragmented(tmp_path / 'table.mp4', [1_000_001], progressive=1_000_001, per_sample=True)
    with pytest.raises(ValueError, match='sample budget'):
        sm._bmff(path)


def test_sqlite_missing_column_is_skipped_and_text_is_preserved(tmp_path):
    path = tmp_path / 'fixture.sqlite'
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE player(level INTEGER, title TEXT)')
        conn.execute('INSERT INTO player VALUES(7, ?)', ('Forest',))
    assert cr._read_sqlite_fields(path.read_bytes(), ['player.level', 'player.title', 'player.Gold']) == {
        'player.level': 7, 'player.title': 'Forest',
    }


@pytest.mark.parametrize('raw', ['[{"400":"recoverable"}]', 'null', '"text"', '5'])
@pytest.mark.parametrize('method', ['set', 'set_entry'])
def test_notes_non_object_roots_fail_closed(tmp_path, raw, method):
    path = tmp_path / 'notes.json'
    path.write_text(raw, encoding='utf-8')
    notes = ResumeNotes(str(path))
    args = ('401', 'new', 'controls') if method == 'set_entry' else ('401', 'new')
    with pytest.raises(ValueError, match='Expected notes object'):
        getattr(notes, method)(*args)
    assert path.read_text(encoding='utf-8') == raw
    assert isinstance(notes._last_load_error, ValueError)


def _loader_recovery(tmp_path):
    m = sm.MediaManager(tmp_path / 'data')
    m.bin.mkdir(parents=True)
    old_bytes, new_bytes = b'a' * (512 * 1024), b'b' * (512 * 1024)
    old = m.bin / 'yt-dlp.transaction.old'
    current = m.bin / 'yt-dlp'
    old.write_bytes(old_bytes)
    current.write_bytes(new_bytes)
    old_meta = {'sha256': m._hash_file(old)}
    new_meta = {'sha256': m._hash_file(current)}
    m._atomic_json(m.state_path, {'yt_dlp': new_meta})
    journal = m.bin / 'yt-dlp.transaction.json'
    m._atomic_json(journal, {'schema': 1, 'had_old': True, 'old': old_meta, 'new': new_meta})
    return m, old, m.bin / 'yt-dlp.previous', journal, old_meta


def test_committed_loader_recovery_retries_after_state_write_failure(tmp_path, monkeypatch):
    m, old, previous, journal, old_meta = _loader_recovery(tmp_path)
    real_put = lt.put_state
    fail = Mock(side_effect=OSError('injected state failure'))
    monkeypatch.setattr(lt, 'put_state', fail)
    with pytest.raises(OSError, match='injected'):
        lt.recover(m)
    assert not old.exists() and previous.exists() and journal.exists()
    monkeypatch.setattr(lt, 'put_state', real_put)
    lt.recover(m)
    assert not journal.exists() and not old.exists()
    assert lt.valid(m, previous, old_meta)
    assert m._state()['yt_dlp_previous'] == old_meta
    lt.recover(m)  # A third replay is a no-op.


def test_loader_recovery_rejects_unverified_previous(tmp_path):
    m, old, previous, journal, _ = _loader_recovery(tmp_path)
    old.replace(previous)
    previous.write_bytes(b'bad' * (512 * 1024))
    with pytest.raises(ValueError, match='invalid old loader'):
        lt.recover(m)
    assert journal.exists()


@pytest.mark.parametrize('requested', ['steam', 'youtube', 'recording', 'invalid'])
@pytest.mark.parametrize('mask', range(8))
@pytest.mark.parametrize('per_game', [True, False])
def test_media_status_matches_active_video(tmp_path, monkeypatch, requested, mask, per_game):
    m = policy.PCMediaManager(tmp_path)
    sources = ('steam', 'youtube', 'recording')
    assets = {s: m.media / f'400_{s}.mp4' if mask & (1 << i) else None for i, s in enumerate(sources)}
    m._asset = lambda appid, source: assets[source]
    m._image = lambda *a: None
    m._state = lambda: {}
    m.music_files = lambda **kw: {}
    m._cache_bytes = lambda: 0
    heights = {m.media / f'400_{s}.mp4': h for s, h in zip(sources, (720, 1080, 2160))}
    monkeypatch.setattr(policy._sm, '_bmff', lambda path: {'height': heights[path]})
    settings = {'game_source': {'400': requested}, 'bg_source': 'youtube'} if per_game else {'bg_source': requested}
    playback = m.media_for(400, settings)
    status = policy.get_game_media_status(m, 400, 'Fixture', settings)['video']
    preferred = requested if requested in sources else 'steam'
    # Independent expectation for preference, then Steam / YouTube / recording fallback.
    expected_source = next((s for s in (preferred, *sources) if assets.get(s)), None)
    expected = assets.get(expected_source)
    assert status['file'] == playback.get('loop') == m._relative(expected)
    assert status['source'] == expected_source
    assert status['effective_quality'] == (heights[expected] if expected else None)


@pytest.mark.parametrize('stream_index', [0, 1])
@pytest.mark.parametrize('physical', [True, False])
def test_run_stops_live_child_when_either_spool_exceeds_cap(tmp_path, monkeypatch, stream_index, physical):
    m = sm.MediaManager(tmp_path / 'data')
    m._check_space = Mock()
    spools = [io.BytesIO(), io.BytesIO()]
    if physical:
        # The Python handle position stays zero: fstat must see child-side writes.
        class Physical(io.BytesIO):
            def fileno(self):
                return 123
        spools = [Physical(), Physical()]
        monkeypatch.setattr(sm.os, 'fstat', lambda fd: SimpleNamespace(st_size=sm.MAX_STDIO_BYTES + 1))
        spools[1 - stream_index] = io.BytesIO()  # Other stream uses the in-memory fallback.
    else:
        spools[stream_index].seek(sm.MAX_STDIO_BYTES + 1)
    child = Mock(returncode=None)
    child.poll.return_value = None  # Never exits on its own.
    monkeypatch.setattr(sm.tempfile, 'TemporaryFile', Mock(side_effect=spools))
    monkeypatch.setattr(sm.subprocess, 'Popen', Mock(return_value=child))
    monkeypatch.setattr(sm.time, 'sleep', Mock(side_effect=AssertionError('must stop immediately')))
    with pytest.raises(RuntimeError, match='output exceeds'):
        m._run(['synthetic-child'], timeout=600)
    child.terminate.assert_called_once()
    child.wait.assert_called_once_with(timeout=3)
    assert all(f.closed for f in spools)


RA_DOC = {'Title': 'Fixture', 'Achievements': {
    '1': {'ID': 1, 'Title': 'First', 'DateEarned': '2026-12-01 10:00:00', 'Points': 5},
}}


@pytest.mark.parametrize('age', [0, trophies._RA_CACHE_TTL_SEC + 1])
@pytest.mark.parametrize('identity', ['old_user', None])
@pytest.mark.parametrize('enabled', [False, True])
def test_ra_rejects_other_user_and_legacy_cache(tmp_path, monkeypatch, age, identity, enabled):
    key = 'Z' * 32
    trophies.save_ra_credentials(tmp_path, 'new_user', key)
    path = trophies._ra_cache_path(tmp_path, 99)
    path.parent.mkdir()
    doc = {'username': identity, 'payload': RA_DOC} if identity else RA_DOC
    path.write_text(json.dumps(doc), encoding='utf-8')
    os.utime(path, (trophies.time.time() - age,) * 2)
    monkeypatch.setattr(trophies, '_RA_BACKOFF_UNTIL', {})
    fetch = Mock(side_effect=OSError('offline'))
    assert trophies.read_retroachievements(tmp_path, 99, enabled=enabled, fetcher=fetch) is None
    assert fetch.call_count == int(enabled)
    assert key not in path.name and key not in path.read_text(encoding='utf-8')


def test_ra_cache_normalizes_identity_and_invalidates_on_change_and_clear(tmp_path, monkeypatch):
    key = 'Z' * 32
    monkeypatch.setattr(trophies, '_RA_BACKOFF_UNTIL', {})
    trophies.save_ra_credentials(tmp_path, '  PlayerOne  ', key)
    fetch = Mock(return_value=json.dumps(RA_DOC).encode())
    result = trophies.read_retroachievements(tmp_path, 99, enabled=True, fetcher=fetch)
    assert result['unlocked'] == 1
    path = trophies._ra_cache_path(tmp_path, 99)
    assert json.loads(path.read_text(encoding='utf-8'))['username'] == 'playerone'
    assert key not in json.dumps(result) and key not in path.read_text(encoding='utf-8')
    trophies.save_ra_credentials(tmp_path, 'playerone', 'Y' * 32)
    assert path.exists()  # Case changes and key rotation keep the same identity.
    assert trophies.read_retroachievements(tmp_path, 99, fetcher=fetch)['unlocked'] == 1
    assert fetch.call_count == 1
    os.utime(path, (trophies.time.time() - trophies._RA_CACHE_TTL_SEC - 1,) * 2)
    assert trophies.read_retroachievements(tmp_path, 99, fetcher=fetch)['unlocked'] == 1
    trophies.save_ra_credentials(tmp_path, 'OtherUser', key)
    assert not path.exists()
    assert trophies.read_retroachievements(tmp_path, 99, fetcher=fetch) is None
    trophies.read_retroachievements(tmp_path, 99, enabled=True, fetcher=fetch)
    assert path.exists()
    trophies.save_ra_credentials(tmp_path, '', '')
    assert not path.exists()
    assert trophies.read_retroachievements(tmp_path, 99, fetcher=fetch) is None


def test_ra_changed_credentials_during_fetch_cannot_publish_old_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(trophies, '_RA_BACKOFF_UNTIL', {})
    trophies.save_ra_credentials(tmp_path, 'PlayerOne', 'Z' * 32)
    def fetch(url):
        trophies.save_ra_credentials(tmp_path, 'OtherUser', 'Y' * 32)
        return json.dumps(RA_DOC).encode()
    assert trophies.read_retroachievements(tmp_path, 99, enabled=True, fetcher=fetch) is None
    assert not trophies._ra_cache_path(tmp_path, 99).exists()


def _ra_cached_progress(tmp_path, monkeypatch, *, fresh=False):
    monkeypatch.setattr(trophies, '_RA_BACKOFF_UNTIL', {})
    trophies.save_ra_credentials(tmp_path, 'PlayerOne', 'Z' * 32)
    path = trophies._ra_cache_path(tmp_path, 99)
    path.parent.mkdir()
    path.write_text(json.dumps({'username': 'playerone', 'payload': RA_DOC}), encoding='utf-8')
    age = 0 if fresh else trophies._RA_CACHE_TTL_SEC + 1
    os.utime(path, (trophies.time.time() - age,) * 2)
    return path


def _ra_change_credentials(tmp_path, change):
    if change == 'switch':
        trophies.save_ra_credentials(tmp_path, 'OtherUser', 'Y' * 32)
    elif change == 'clear':
        trophies.save_ra_credentials(tmp_path, '', '')
    elif change == 'invalid':
        trophies._ra_secret_path(tmp_path).write_text(
            json.dumps({'username': 'PlayerOne', 'api_key': ''}), encoding='utf-8')
    else:
        # Case changes and key rotation must still allow the same user's cache.
        trophies.save_ra_credentials(tmp_path, 'playerone', 'Y' * 32)


@pytest.mark.parametrize('change', ['switch', 'clear', 'invalid', 'same_user'])
@pytest.mark.parametrize('response', ['error', 'invalid_json', 'empty_bytes', 'empty_payload'])
def test_ra_fetch_fallback_revalidates_cached_identity(tmp_path, monkeypatch, change, response):
    _ra_cached_progress(tmp_path, monkeypatch)
    parse = Mock(wraps=trophies._parse_ra_payload)
    monkeypatch.setattr(trophies, '_parse_ra_payload', parse)

    def fetch(url):
        _ra_change_credentials(tmp_path, change)
        if response == 'error':
            raise OSError('offline')
        return {'invalid_json': b'{', 'empty_bytes': b'',
                'empty_payload': b'{"Achievements": {}}'}[response]

    result = trophies.read_retroachievements(tmp_path, 99, enabled=True, fetcher=fetch)
    if change == 'same_user':
        assert result['unlocked'] == 1
        assert parse.call_args.args[0] == RA_DOC
    else:
        assert result is None
        assert all(call.args[0] != RA_DOC for call in parse.call_args_list)


@pytest.mark.parametrize('change', ['switch', 'clear', 'invalid', 'same_user'])
@pytest.mark.parametrize('mode', ['fresh', 'offline', 'backoff'])
def test_ra_concurrent_cache_read_revalidates_identity(tmp_path, monkeypatch, change, mode):
    path = _ra_cached_progress(tmp_path, monkeypatch, fresh=mode == 'fresh')
    if mode == 'backoff':
        trophies._RA_BACKOFF_UNTIL[99] = trophies.time.time() + 60
    read = trophies.bounded_read_bytes
    cache_read = threading.Event()
    resume = threading.Event()

    def paused_read(candidate, **kwargs):
        raw = read(candidate, **kwargs)
        if candidate == path:
            cache_read.set()
            assert resume.wait(5), 'cache reader was not resumed'
        return raw

    monkeypatch.setattr(trophies, 'bounded_read_bytes', paused_read)
    parse = Mock(wraps=trophies._parse_ra_payload)
    monkeypatch.setattr(trophies, '_parse_ra_payload', parse)
    fetch = Mock(side_effect=AssertionError('cache path must not fetch'))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(trophies.read_retroachievements, tmp_path, 99,
                             enabled=mode != 'offline', fetcher=fetch)
        try:
            assert cache_read.wait(5), 'reader did not reach the cache'
            _ra_change_credentials(tmp_path, change)
        finally:
            resume.set()
        result = future.result(timeout=5)
    fetch.assert_not_called()
    if change == 'same_user':
        assert result['unlocked'] == 1
        parse.assert_called_once()
    else:
        assert result is None
        parse.assert_not_called()


@pytest.mark.parametrize('length', [20, 82, 255])
def test_fine_grained_github_tokens_are_redacted_in_encoded_reports(length):
    token = 'github_pat_' + ('A' * (length - 1)) + '_'
    raw = {'log_tail': 'request failed ' + token + '; retry', 'exception': [token]}
    encoded = tester_report.encode(tester_report.sanitize(raw, []))
    assert token not in encoded
    assert encoded.count('<secret>') == 2
