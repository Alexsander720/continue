"""PC media manager keeps the Deck's retry and cache rules (docs-truth audit, 08.12)."""
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "pc"
sys.path.insert(0, str(SOURCE))
from public_media_policy import PCMediaManager  # noqa: E402
import standalone_media as sm  # noqa: E402


def manager(tmp_path, clock):
    m = PCMediaManager(tmp_path, run=lambda *a, **k: None, urlopen=lambda *a, **k: None)
    m.now = lambda: clock[0]
    return m


def test_pc_transient_failure_retries_within_minutes(tmp_path, monkeypatch):
    clock = [100000.0]
    m = manager(tmp_path, clock)
    calls = []
    monkeypatch.setattr(m, 'build_steam', lambda *a: calls.append(1) or (_ for _ in ()).throw(OSError('offline')))
    first = m.build(42, 'Fixture', {})
    assert not first['ok'] and first['retry_at'] - 100000 <= 900
    clock[0] += 61
    m.build(42, 'Fixture', {})
    assert len(calls) == 2, 'an offline failure must not block the next attempt for a week'
    assert m._state()['attempts']['42:steam']['failures'] == 2


def test_pc_missing_trailer_keeps_week_long_pause(tmp_path, monkeypatch):
    clock = [100000.0]
    m = manager(tmp_path, clock)
    calls = []
    monkeypatch.setattr(m, 'build_steam', lambda *a: calls.append(1) or (_ for _ in ()).throw(
        sm.MediaContentMissingError('Steam Store has no suitable movie')))
    m.build(42, 'Fixture', {})
    clock[0] += 3600
    again = m.build(42, 'Fixture', {})
    assert len(calls) == 1 and again['retry_at'] == 100000 + sm.RETRY_SECONDS


def test_pc_lower_cache_limit_is_enforced_before_a_cached_return(tmp_path, monkeypatch):
    clock = [100000.0]
    m = manager(tmp_path, clock)
    limits = []
    monkeypatch.setattr(m, 'enforce_limit', lambda gb: limits.append(gb) or {'removed_games': 0, 'bytes': 0})
    cached = tmp_path / 'cached.mp4'
    cached.write_bytes(b'0')
    monkeypatch.setattr(m, '_asset', lambda appid, source: cached)
    monkeypatch.setattr(m, '_relative', lambda path: 'media/cached.mp4')
    result = m.build(42, 'Fixture', {'disk_limit_gb': 2})
    assert result.get('cached') and limits == [2]
