"""Celeste XML blueprint. All decoded fields remain unproven and undisplayed."""
import os
from pathlib import Path
from ddsaves import _common
from safe_data import (SaveFormatError, checked_directory, child, empty, integer,
                       snapshot, xml_tree)

APPID = 504230
INT_FIELDS = ('TotalDeaths', 'TotalStrawberries', 'TotalGoldenStrawberries',
              'TotalJumps', 'TotalWallJumps', 'TotalDashes', 'UnlockedAreas')


def decode(raw):
    root = xml_tree(raw, 'SaveData')
    progress = {}
    for field in INT_FIELDS + ('Time',):
        node = child(root, field)
        if node is not None:
            progress[field] = integer(node, maximum=2**63-1 if field == 'Time' else 2**31-1)
    area = child(root, 'LastArea')
    if area is not None:
        for key in ('ID', 'Mode'):
            # The installed AreaKey uses XML attributes (see proof.md).
            if key in area[1]:
                value = area[1][key]
                if key == 'ID':
                    progress['LastArea.ID'] = integer(['ID', {}, [value], []], minimum=-1, maximum=2**31-1)
                elif value in ('Normal', 'BSide', 'CSide'):
                    progress['LastArea.Mode'] = value
                else:
                    raise SaveFormatError('unknown area mode')
    return progress


def candidates():
    # This build's UserIO saves relative to the installation, including Proton.
    for folder in _common.game_dirs('Celeste'):
        try:
            yield from checked_directory(folder / 'Saves').glob('[0-9]*.celeste')
        except (OSError, ValueError):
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
                paths = sorted(checked_directory(path).glob('[0-9]*.celeste'))
                if not paths and (path / 'Saves').is_dir():
                    paths = sorted(checked_directory(path / 'Saves').glob('[0-9]*.celeste'))
                # Do not choose arbitrarily between different playthrough slots.
                if len(paths) != 1:
                    return empty()
                path = paths[0]
        return empty(decode(snapshot(path)))
    except (OSError, ValueError, TypeError, ImportError, OverflowError, RecursionError):
        return empty()
