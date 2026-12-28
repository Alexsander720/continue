"""UNCHARTED LoT: game-written .save descriptor, verified on four LL stages and U4 owner.

The game writes three lines into the save, in the language it is played in: the title of the chapter, "NN%
Complete (H hr M min)" and "Collected N Treasures". A line is accepted by its numbers, never by its words, so a
save made in any language is read; the hours and minutes must equal the time kept as a number in the same file.
Exact millisecond semantics, campaign completion flag and icon index stay unproven.
"""
from __future__ import annotations
import os
from pathlib import Path
import re
import struct
from ddsaves._common import dur, empty, finish, own_saves, proton_user, read_prefix, select, table, fact

APPID = 1659420


def tables():
    return table('uncharted_lot')


def default_dirs():
    home = Path(os.environ['USERPROFILE']) if os.environ.get('USERPROFILE') else Path.home()
    roots = [home / 'Saved Games/Uncharted Legacy of Thieves Collection']
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
                saved = os.path.expandvars(winreg.QueryValueEx(key, '{4C5C32FF-BB9D-43b0-B5B4-2D72E54EAAA4}')[0])
                roots.insert(0, Path(saved) / 'Uncharted Legacy of Thieves Collection')
        except OSError:
            pass
    roots.extend(user / 'Saved Games/Uncharted Legacy of Thieves Collection' for user in proton_user(APPID))
    return own_saves(path for root in roots for path in root.glob('users/*/*/saves') if path.is_dir())


def find(path_or_dir=None):
    if path_or_dir is None:
        candidates = [p for root in default_dirs() for p in root.glob('*.save')]
    else:
        root = Path(path_or_dir)
        candidates = [root] if root.is_file() and root.suffix.lower() == '.save' else list(root.glob('*.save')) if root.is_dir() else []
    return sorted((p for p in candidates if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)


def decode(path, names):
    try:
        raw = read_prefix(path, 0xA20)
        if len(raw) < 0xA20 or raw[:4] != bytes.fromhex('91ea0000'):
            return None
        text = raw[0x108:0x508].split(b'\0', 1)[0].decode('utf-8')
        lines = [line.strip() for line in text.splitlines()]
        if len(lines) != 3 or not lines[0]:
            return None
        percent = re.findall(r'(-?\d+)\s*[%٪]|[%٪]\s*(-?\d+)', lines[1])
        treasures = re.findall(r'-?\d+', lines[2])
        minutes = struct.unpack_from('<I', raw, 0x9F0)[0] // 60000
        if (len(percent) != 1 or len(treasures) != 1 or not 0 <= int(max(percent[0])) <= 100
                or int(treasures[0]) < 0):
            return None
        shown = [int(number) for number in re.findall(r'-?\d+', lines[1])]
        shown.remove(int(max(percent[0])))
        hours, minute = divmod(minutes, 60)
        if shown not in ([hours, minute], [hours or minute] if not hours or not minute else None):
            return None
        keys = {key for key, title in names['chapters'].items() if lines[0] in title.values()}
        return {'chapter_key': keys.pop() if len(keys) == 1 else None, 'chapter_title': lines[0],
                'completion_percent': int(max(percent[0])), 'treasures_collected': int(treasures[0]),
                'play_time_minutes': minutes}
    except (OSError, UnicodeError, ValueError, IndexError, struct.error):
        return None


def read(path_or_dir=None):
    try:
        return _read(path_or_dir)
    except Exception as e:
        return empty(f"UNCHARTED save could not be read: {type(e).__name__ if isinstance(e, OSError) else e}")


def _read(path_or_dir=None):
    names = tables()
    for path in find(path_or_dir):
        progress = decode(path, names)
        if progress is None:
            continue
        known = names['chapters'].get(progress['chapter_key'])
        title = select(known) if known else progress['chapter_title']   # as the game itself wrote it
        facts = [fact('pie', 'Прохождение', str(progress['completion_percent']) + '%', id='completion_percent'),
                 fact('gem', 'Найдено сокровищ', progress['treasures_collected'], id='treasures_collected'),
                 fact('clock', 'В этом сейве', dur(progress['play_time_minutes'] * 60), id='play_time_minutes')]
        return finish({'place': None, 'chapter': title, 'objective': None, 'progress': progress, 'facts': facts,
                       'proven': ['chapter', 'chapter_title', 'completion_percent', 'treasures_collected', 'play_time_minutes'],
                       'unproven': ['place', 'objective', 'game_completed', 'icon_index', 'play_time_ms', 'treasures_total'],
                       'fact_sources': {f['id']: f['id'] for f in facts}}, path)
    return empty('No verified UNCHARTED gameplay descriptor found')
