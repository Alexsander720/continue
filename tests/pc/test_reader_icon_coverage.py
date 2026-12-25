"""All working readers: fixture-derived icon contracts must resolve to files.

The inventory is what the readers showed on every real save at hand, written by
tools/refresh_reader_inventory.py: single facts, portraits and rows of counters.
Reader hashes make a stale inventory fail when a reader changes.
"""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import types

import pytest

PC = Path(__file__).resolve().parents[2] / 'pc'
TARGET = Path(os.environ.get('CONTINUE_R14_ROOT', PC.parent))
PLUGIN = TARGET / 'plugin' if (TARGET / 'plugin').is_dir() else TARGET
MODULES = PLUGIN / 'py_modules'
sys.path[:0] = [str(MODULES), str(PC)]
INVENTORY = json.loads(Path(__file__).with_name('r14_reader_icons.json').read_text(encoding='utf-8'))

# These facts use a plain common picture on purpose, shipped as a file of the game
# too; no generic checkmark is permitted.
COMMON_FALLBACKS = {
    ('1659420', 'completion_percent'): 'pie.svg',
    ('1659420', 'treasures_collected'): 'gem.svg',
    ('1659420', 'play_time_minutes'): 'clock.svg',
    ('367520', 'play_time'): 'clock.svg',
    ('2322010', 'silver'): 'coins.svg',
    ('2322010', 'play_time'): 'clock.svg',
    ('2420110', 'play_time_seconds'): 'clock.svg',
}


@pytest.mark.parametrize('appid', sorted(INVENTORY))
def test_all_fixture_reader_icons_and_portraits_have_packaged_files(tmp_path, appid):
    from public_game_assets import seed_game_icons
    row = INVENTORY[appid]
    reader = MODULES / 'ddsaves' / (row['slug'] + '.py')
    assert hashlib.sha256(reader.read_bytes()).hexdigest() == row['reader_sha256'], 'Regenerate inventory from explicit fixtures after reader changes'
    assets = PLUGIN / 'assets/game_icons'
    seed_game_icons(assets, tmp_path)
    manifest = json.loads((tmp_path / 'icons/manifest.json').read_text(encoding='utf-8'))
    tree = ast.parse((PLUGIN / 'main.py').read_text(encoding='utf-8'))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_apply_icons')
    ns = {'os': os, 'DATA': str(tmp_path)}
    exec(compile(ast.Module(body=[method], type_ignores=[]), 'shipped_main._apply_icons', 'exec'), ns)
    plugin = types.SimpleNamespace(_icon_map=lambda: manifest, _plugin_dir=lambda: str(PLUGIN))
    card = {'facts': copy.deepcopy(row['facts'])}
    import deck_saves
    ids = [int(appid), deck_saves.EDITION_OF.get(int(appid))]
    ns['_apply_icons'](plugin, card, ids)
    for fact in card['facts']:
        # The picture of an achievement comes from Steam (ach_key), everything else from the package.
        cells = [p for g in fact.get('groups') or [] for p in g['people'] if not p.get('ach_key')]
        # A row of counters has no picture of its own: every counter in it does.
        values = [] if fact.get('groups') else [(fact['id'], fact.get('icon'))]
        values += [(p['key'], p.get('icon')) for p in (fact.get('people') or []) + cells]
        for key, value in values:
            assert value and value.startswith('img:icons/'), (appid, fact['id'], key, value)
            path = tmp_path / value[4:].split('?')[0]
            assert path.is_file(), (appid, fact['id'], path.name)
            assert path.suffix.lower() in {'.png', '.svg', '.webp', '.jpg', '.jpeg'}
            if path.suffix == '.svg':
                assert COMMON_FALLBACKS.get((appid, fact['id'])) == path.name
                assert 'M2 11l4-3' not in path.read_text(encoding='utf-8'), 'checkmark forbidden'
