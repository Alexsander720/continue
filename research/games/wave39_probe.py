"""Offline synthetic corruption sweep; never discovers or opens owner saves.

Run with --suites for all test_reader.py suites, or without it for probes.
Each reader runs in a fresh subprocess to isolate its local imports.
"""
from __future__ import annotations

import argparse
import ast
import gzip
import importlib
import importlib.abc
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
SLUGS = sorted(p.parent.name for p in BASE.glob('*/reader.py'))
ENV = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1',
           PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(ROOT / 'plugin/py_modules'))
NAMES = {'alan_wake_2': 'header.chunk', 'black_myth_wukong': 'ArchiveSaveFile.1.sav',
         'civilization_vi': 'probe.Civ6Save', 'ddlc_plus': 'save_0.sav',
         'hollow_knight_silksong': 'user.dat', 'life_is_strange_reunion': 'SaveSlot_1.sav',
         'oneshot_wme': 'save.dat', 'wolf_among_us': 'probe.save'}
MISSING = ('xml', 'html.parser', 'http.server', 'socketserver')


class DeckImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if any(fullname == bad or fullname.startswith(bad + '.') for bad in MISSING):
            raise ModuleNotFoundError(fullname, name=fullname)
        return None


def check_imports(folder):
    """Inspect reader and local dependencies; block unavailable Deck modules."""
    pending, seen = [folder / 'reader.py'], set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ''] + [(node.module + '.' if node.module else '') + a.name
                                                for a in node.names if a.name != '*']
                     if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                assert not any(name == bad or name.startswith(bad + '.')
                               for bad in MISSING), name
                top = name.split('.')[0]
                local = folder / (top + '.py')
                assert top in sys.stdlib_module_names or top == 'ddsaves' or local.is_file(), name
                if local.is_file():
                    pending.append(local)


def worker(slug):
    folder = BASE / slug
    sys.path[:0] = [str(folder), str(ROOT / 'plugin/py_modules')]
    check_imports(folder)
    for name in list(sys.modules):
        if any(name == bad or name.startswith(bad + '.') for bad in MISSING):
            del sys.modules[name]
    sys.meta_path.insert(0, DeckImports())
    reader = importlib.import_module('reader')
    fixture = importlib.import_module('test_reader')
    raw = b'GVAS' + struct.pack('<II', 3, 522) + bytes(180)
    persistent = None
    if slug == 'alan_wake_2':
        raw, persistent = fixture._make_synthetic_slot()
    elif slug == 'black_myth_wukong':
        raw = fixture.archive()
    elif slug == 'ddlc_plus':
        raw = fixture.ENVELOPE
    elif slug == 'oneshot_wme':
        raw = b'{"tileMapSaveData":{"currentMap":67},"inventoryData":[true,false],"flagData":[0,0,0,0,0,0,0,0]}'
    rng = random.Random(39)
    corpus = [('empty', b'')]
    corpus += [(f'prefix-{n}', raw[:n]) for n in (1, 8, 32, 128)]
    corpus += [('invalid-utf8', b'\xff\xfe\x80' * 128),
               ('forged-count', b'GVAS' + b'\xff' * 252),
               ('protobuf-length-bomb', b'\x0a' + b'\xff' * 9 + b'\x01'),
               ('deep-json', b'[' * 4000 + b'0' + b']' * 4000),
               ('deep-object', b'{"a":' * 2000 + b'0' + b'}' * 2000),
               ('huge-integer', b'{"n":' + b'9' * 5000 + b'}')]
    for val in ('NaN', 'Infinity', '-Infinity', '1e999', '-1', '18446744073709551616', 'true'):
        for key in ('currentMap', 'flagData', 'inventoryData', 'timestamp'):
            obj = json.loads(raw) if slug == 'oneshot_wme' else {}
            if key == 'currentMap':
                obj['tileMapSaveData'] = {'currentMap': 'VALUE'}
            else:
                obj[key] = ['VALUE'] if key in ('flagData', 'inventoryData') else 'VALUE'
            corpus.append((key + '-' + val, json.dumps(obj).replace('"VALUE"', val).encode()))
    corpus += [(f'noise-{n}', rng.randbytes(n)) for n in (1, 8, 32, 128, 1024, 8192, 200000)]
    for n in range(40):
        mutated = bytearray(raw)
        offset = rng.randrange(len(mutated))
        mutated[offset:offset + 4] = b'\xff' * min(4, len(mutated) - offset)
        corpus.append((f'forged-native-{n}', bytes(mutated)))
    if slug == 'ddlc_plus':
        corpus += [('truncated-gzip', gzip.compress(raw)[:-4]),
                   ('gzip-members', gzip.compress(b'') * 129)]
    if slug == 'alan_wake_2':
        for value in (float('nan'), float('inf'), -float('inf'), -1., 1e308):
            corpus.append(('play-seconds-' + str(value), fixture._make_synthetic_slot(play_sec=value)[0]))
        for value in (0, 2**64 - 1):
            corpus.append(('timestamp-' + str(value), fixture._make_synthetic_slot(ts=value)[0]))
    failures, calls, maximum = [], 0, 0.

    def call(label, source):
        nonlocal calls, maximum
        start = time.perf_counter()
        try:
            card = reader.read(source)
            elapsed = time.perf_counter() - start
            maximum = max(maximum, elapsed)
            calls += 1
            assert elapsed < .5, f'took {elapsed:.6f}s'
            json.dumps(card, allow_nan=False)
            assert card['facts'] == [] and card['proven'] == []
            assert all(card.get(k) is None for k in ('place', 'chapter', 'objective'))
            if label.startswith('valid-fixture'):
                if slug in ('alan_wake_2', 'black_myth_wukong', 'life_is_strange_reunion', 'oneshot_wme'):
                    assert card['progress'], 'positive control failed'
                elif slug != 'hollow_knight_silksong':
                    assert card.get('diagnostics'), 'positive control failed'
            return card
        except Exception as exc:
            failures.append((label, type(exc).__name__ + ': ' + str(exc)))
            return {}

    with tempfile.TemporaryDirectory(prefix='continue-wave39-') as temp:
        root = Path(temp)
        call('empty-directory', root)
        call('missing', root / 'missing')
        call('nul-path', '\0')
        call('invalid-path-type', 42)
        target = root / NAMES.get(slug, 'probe.sav')
        if persistent is not None:
            (root / 'persistent.chunk').write_bytes(persistent)
        for label, data in [('valid-fixture', raw)] + corpus:
            target.write_bytes(data)
            before = target.stat().st_mtime_ns
            call(label + '-file', target)
            call(label + '-directory', root)
            assert target.read_bytes() == data and target.stat().st_mtime_ns == before
        if persistent is not None:
            target.write_bytes(raw)
            for label, data in corpus:
                (root / 'persistent.chunk').write_bytes(data)
                call('persistent-' + label, root)
            for child, ts, data in [('aw2-savegame-slot-00', 1, persistent),
                                    ('aw2-savegame-slot-01', 2, b'corrupt')]:
                slot = root / child
                slot.mkdir()
                (slot / 'header.chunk').write_bytes(fixture._make_synthetic_slot(ts=ts)[0])
                (slot / 'persistent.chunk').write_bytes(data)
            target.unlink()
            card = call('corrupt-newest-sibling', root)
            if not card.get('progress'):
                failures.append(('corrupt-newest-sibling', 'valid older slot was shadowed'))
        elif slug in ('life_is_strange_reunion', 'ddlc_plus', 'black_myth_wukong'):
            target.write_bytes(raw)
            os.utime(target, (10, 10))
            name = {'life_is_strange_reunion': 'SaveSlot_2.sav', 'ddlc_plus': 'save_1.sav',
                    'black_myth_wukong': 'ArchiveSaveFile.2.sav'}[slug]
            sibling = root / name
            sibling.write_bytes(b'corrupt')
            os.utime(sibling, (20, 20))
            card = call('corrupt-newest-sibling', root)
            if not (card.get('progress') or card.get('diagnostics')):
                failures.append(('corrupt-newest-sibling', 'valid older envelope was shadowed'))
        elif slug == 'oneshot_wme':
            target.write_bytes(raw)
            for label, data in corpus:
                (root / 'p-settings.dat').write_bytes(data)
                card = call('optional-sidecar-' + label, root)
                if not card.get('progress'):
                    failures.append(('optional-sidecar-' + label, 'valid main save was shadowed'))
        elif slug != 'hollow_knight_silksong':
            # Opaque inspectors cannot distinguish valid payloads from corruption.
            # Verify that a newer opaque sibling still yields only diagnostics.
            target.write_bytes(raw)
            sibling = root / ('newer' + target.suffix)
            sibling.write_bytes(b'corrupt')
            os.utime(sibling, (2000000000, 2000000000))
            call('opaque-newest-sibling-no-semantic-claims', root)
        if slug in ('darwins_paradox', 'dead_as_disco', 'onimusha_way_of_the_sword'):
            children = ('LocalOnly', 'win64_save') if slug == 'onimusha_way_of_the_sword' else ('LocalOnly',)
            for name in children:
                (root / name).write_bytes(b'not a directory')
                card = call('non-directory-' + name, root)
                if not card.get('diagnostics'):
                    failures.append(('non-directory-' + name, 'unrelated file hid inspectable saves'))
    return {'slug': slug, 'calls': calls, 'max_seconds': round(maximum, 6), 'failures': failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', choices=SLUGS)
    parser.add_argument('--suites', action='store_true')
    args = parser.parse_args()
    if args.worker:
        result = worker(args.worker)
        print(json.dumps(result))
        return bool(result['failures'])
    failed = False
    for slug in SLUGS:
        command = ([sys.executable, '-B', str(BASE / slug / 'test_reader.py')] if args.suites
                   else [sys.executable, '-B', str(Path(__file__).resolve()), '--worker', slug])
        result = subprocess.run(command, env=ENV, capture_output=True, text=True, timeout=120)
        print(slug, 'exit=' + str(result.returncode), (result.stdout + result.stderr).strip(), flush=True)
        failed |= result.returncode != 0
    return failed


if __name__ == '__main__':
    raise SystemExit(main())
