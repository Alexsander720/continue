"""Stardew Valley: fast Farmer metadata, or explicitly selected full SaveGame.

No farmer/farm names, favorite things or other arbitrary text leave the parser.
"""
import os
from pathlib import Path
import pyexpat

from ddsaves._common import LANGUAGES, deck_home, empty, finish, labels, lang, newest, proton_user, table
from ddsaves._engines import bounded_read_bytes

APPID = 413150
NATIVE_DIRS = (".config/StardewValley/Saves",)
MAX_BYTES = 2 * 1024 * 1024
_FIELDS = ("day", "gold", "play_seconds")
_SEASONS = {"spring": 0, "summer": 1, "fall": 2, "winter": 3}


def _unsafe(path):
    p = Path(os.path.abspath(path))
    for part in (p, *p.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _folders():
    if os.environ.get("APPDATA"):
        yield Path(os.environ["APPDATA"]) / "StardewValley/Saves"
    for home in proton_user(APPID):
        yield home / "AppData/Roaming/StardewValley/Saves"
    yield deck_home() / ".config/StardewValley/Saves"


def find(path_or_dir=None):
    if path_or_dir is not None:
        p = Path(path_or_dir)
        if _unsafe(p):
            return None
        if p.is_file():
            return p
        if (p / "SaveGameInfo").is_file() and not _unsafe(p / "SaveGameInfo"):
            return p / "SaveGameInfo"
        folders = (p,)
    else:
        folders = _folders()
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, entry in enumerate(folder.iterdir()):
            if count >= 4096:
                raise ValueError("directory entry bound")
            if _unsafe(entry) or not entry.is_dir():
                continue
            path = entry / "SaveGameInfo"
            if not _unsafe(path) and path.is_file() and path.stat().st_size <= MAX_BYTES:
                candidates.append(path)
    return newest(candidates)


def _xml(raw):
    parser = pyexpat.ParserCreate()
    stack, roots = [], []
    count = 0

    def reject(*args):
        raise ValueError("XML declarations forbidden")

    def start(tag, attrs):
        nonlocal count
        count += 1
        if count > 100_000 or len(stack) >= 64 or len(attrs) > 128:
            raise ValueError("XML complexity bound")
        node = [tag, [], []]
        (stack[-1][2] if stack else roots).append(node)
        stack.append(node)

    def text(value):
        if stack:
            stack[-1][1].append(value)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = text
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.Parse(raw, True)
    if len(roots) != 1 or roots[0][0] not in ("Farmer", "SaveGame"):
        raise ValueError("unexpected XML root")
    return roots[0]


def _child(node, key):
    if node is None:
        raise ValueError("missing parent")
    found = [child for child in node[2] if child[0] == key]
    if len(found) != 1:
        raise ValueError("missing or duplicate field")
    return found[0]


def _text(node, key):
    child = _child(node, key)
    if child[2]:
        raise ValueError("nested scalar")
    return "".join(child[1]).strip()


def _integer(node, key, low=0, high=2**63-1):
    text = _text(node, key)
    if not text or len(text) > 19 or not text.isascii() or not text.isdigit():
        raise ValueError("invalid integer")
    value = int(text)
    if not low <= value <= high:
        raise ValueError("integer range")
    return value


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("stardew_valley: save not found")
        root = _xml(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        if root[0] == "Farmer":
            year = _integer(root, "yearForSaveGame", 1)
            season = _integer(root, "seasonForSaveGame", 0, 3)
            day = _integer(root, "dayOfMonthForSaveGame", 1, 28)
            player = root
            paths = {"place": "/".join(('Farmer', 'seasonForSaveGame')), "day": "Farmer/dayOfMonthForSaveGame",
                     "gold": "Farmer/money", "play_seconds": "Farmer/millisecondsPlayed"}
        else:
            year = _integer(root, "year", 1)
            season = _SEASONS[_text(root, "currentSeason")]
            day = _integer(root, "dayOfMonth", 1, 28)
            player = _child(root, "player")
            paths = {"place": "/".join(('SaveGame', 'currentSeason')), "day": "SaveGame/dayOfMonth",
                     "gold": "SaveGame/player/money", "play_seconds": "SaveGame/player/millisecondsPlayed"}
        progress = {"day": day, "gold": _integer(player, "money"),
                    "play_seconds": _integer(player, "millisecondsPlayed") // 1000, "year": year}
        source = table("stardew_valley")
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        season_name = source["seasons"].get(str(season), {}).get(code)
        place = f"{season_name} {day}" if season_name else None
        h, rest = divmod(progress["play_seconds"], 3600)
        m, s = divmod(rest, 60)
        names = {**labels()["labels"], **source["labels"]}
        values = (str(day), str(progress["gold"]), f"{h}:{m:02}:{s:02}")
        facts = [{"id": key, "icon": key, "label": names[key][code], "value": value}
                 for key, value in zip(_FIELDS, values)]
        out = _empty("")
        out.update(place=place, progress=progress, facts=facts,
                   proven=(["place"] if place else []) + list(_FIELDS),
                   unproven=["year", "deepestMineLevel"], fact_sources={key: key for key in _FIELDS},
                   field_sources=paths, play_seconds=progress["play_seconds"],
                   nonmonotonic={"gold": "current wallet balance; spending and income change it",
                                 "day": "day of month resets at the season boundary"})
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, pyexpat.ExpatError):
        return _empty("stardew_valley: unreadable XML")
