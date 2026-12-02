"""Stardew Valley XML blueprint: verified top-level fields only, no visible facts."""
import os
from pathlib import Path
from ddsaves import _common
from safe_data import (SaveFormatError, checked_directory, child, empty, integer,
                       scalar, snapshot, xml_tree)

APPID = 413150
FIELDS = ('year', 'dayOfMonth', 'mine_lowestLevelReached', 'goldenWalnutsFound',
          'miniShippingBinsObtained')


def decode(raw):
    root = xml_tree(raw, 'SaveGame')
    progress = {}
    for key in FIELDS:
        node = child(root, key)
        if node is not None:
            progress[key] = integer(node, maximum=2**31-1)
    season = child(root, 'currentSeason')
    if season is not None:
        value = scalar(season)
        if not value or len(value) > 64 or not value.isascii() or not value.isalpha():
            raise SaveFormatError('invalid season identifier')
        progress['currentSeason'] = value
    return progress


def save_files(folder):
    folder = checked_directory(folder)
    # SaveGame.getSaveEnumerator uses the folder's own name for the main file.
    direct = folder / folder.name
    if direct.is_file():
        return [direct]
    found = []
    for item in sorted(folder.iterdir())[:1000]:
        if item.is_dir():
            item = checked_directory(item)
            candidate = item / item.name
            if candidate.is_file():
                found.append(candidate)
    return found


def candidates():
    roots = []
    if os.environ.get('APPDATA'):
        roots.append(Path(os.environ['APPDATA']) / 'StardewValley/Saves')
    roots.extend(p / 'AppData/Roaming/StardewValley/Saves' for p in _common.proton_user(APPID))
    # Native Linux expansion of .NET ApplicationData, not a native-build observation.
    roots.append(_common.deck_home() / '.config/StardewValley/Saves')
    for folder in roots:
        try:
            yield from save_files(folder)
        except (OSError, ValueError, TypeError):
            continue


def read(path_or_dir=None, *, language=None):
    try:
        if path_or_dir is None:
            path = _common.newest(candidates())
            if path is None:
                return empty()
        else:
            path = Path(path_or_dir)
            if path.is_dir():
                files = save_files(path)
                if len(files) != 1:
                    return empty()
                path = files[0]
        return empty(decode(snapshot(path)))
    except (OSError, ValueError, TypeError, ImportError, OverflowError, RecursionError):
        return empty()
