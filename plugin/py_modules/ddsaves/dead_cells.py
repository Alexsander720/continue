"""Dead Cells (588650): the biome of the run, the boss cells switched on, and everything unlocked out of all there is.

save/user_<slot>.dat is a header, then several packed parts; two of them are read: the player, whose counters and unlocked things
stay between runs, and the run in progress. What each field means and where the totals come from: games/dead_cells/proof.md.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import struct
import zlib

from ddsaves._common import (
    dur, empty, finish, game_dirs, is_unsafe_path as _unsafe, num, ranked_saves, read_candidates,
    save_candidates, select, steam_userdata, table,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError, bounded_read_bytes
from ddsaves._hxbit import Reader

APPID = 588650
MAX_BYTES = 16 * 1024 * 1024
MAX_UNPACKED = 48 * 1024 * 1024
SLOT = re.compile(r"user_[0-9]+\.dat")
SIGN = b"\xde\xad\xce\x11\x01"
# tool.SaveContent: bit N of the mask in the header says that part N is there. The three without a name are only marks.
PARTS = ("player", "game", "run", "date", "", "", "", "version", "addons")
ADDONS = ("RiseOfTheGiant", "TheBadSeed", "FatalFalls", "TheQueenAndTheSea", "Purple")      # tool.DLCId, bit by bit
KINDS = ("runes", "boss_cells", "biomes", "weapons", "skills", "mutations", "outfits")
_BROKEN = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError, struct.error,
           zlib.error)


def _candidates(path_or_dir=None):
    if path_or_dir is None:
        folders = [root / "save" for root in game_dirs("Dead Cells")] + steam_userdata(APPID, "remote")
    else:
        path = Path(path_or_dir)
        if _unsafe(path):
            return None
        if path.is_file():
            return path if SLOT.fullmatch(path.name) else None
        folders = [path, path / "save"]
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, path in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if SLOT.fullmatch(path.name) and not _unsafe(path) and path.is_file():
                candidates.append(path)
    return ranked_saves(candidates)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _parts(raw):
    """{name of the part: its bytes}. The game refuses a file whose checksum is wrong, so does the card."""
    if raw[:5] != SIGN or hashlib.sha1(raw[:5] + bytes(20) + raw[25:]).digest() != raw[5:25]:
        raise SaveFormatError("not a save of Dead Cells")
    mask = struct.unpack_from("<I", raw, 55)[0]
    unpacker = zlib.decompressobj()
    data = unpacker.decompress(raw[59:], MAX_UNPACKED)
    if not unpacker.eof:
        raise SaveFormatError("a part of the save is missing")
    parts, at = {}, 0
    for bit, name in enumerate(PARTS):
        if name and mask >> bit & 1:
            size = struct.unpack_from("<I", data, at)[0]
            parts[name] = data[at + 4:at + 4 + size]
            at += 4 + size
    if at > len(data) or at < len(data) and not mask >> len(PARTS):     # a newer game may add parts behind the known ones
        raise SaveFormatError("the parts do not fit the mask")
    return parts


def _player(part):
    reader = Reader(part)
    user = reader.object("User")
    reader.end()
    return user


def _run(parts):
    """The run in progress: as it was when the game was closed, else as it was at the entrance to the level."""
    fields = ("mainLevel", "gameTimeS", "money", "cgData")
    if "game" in parts:
        return Reader(parts["game"]).part("pr.Game", "tool.GameData", *fields)
    if "run" in parts:
        reader = Reader(parts["run"])
        reader.object("User")
        return reader.part("tool.GameData", "tool.GameData", *fields)
    return None


def _addons(parts):
    """The add-ons the game had when it saved, or None: the saves of 2018 do not say it."""
    if "addons" not in parts:
        return None
    mask = struct.unpack("<I", parts["addons"])[0]
    return {name for bit, name in enumerate(ADDONS) if mask >> bit & 1}


def _collections(user, addons, names):
    """{kind: (found, all there is)}. Things of an add-on count for those who have it."""
    lists, items = names["lists"], user["itemMeta"]
    found = set(items["permanentItems"]) | {item["itemId"] for item in items["itemProgress"] if item["unlocked"]}
    found |= {names["twins"].get(biome["id"], biome["id"]) for biome in user["userStats"]["biomes"] if biome["reached"] > 0}
    if addons is None:      # then those of which something is found
        addons = {addon for parts in lists.values() for addon, ids in parts.items() if found & set(ids)}
    found |= set(names["free"])
    totals = {kind: {id for addon, ids in lists[kind].items() if not addon or addon in addons for id in ids} for kind in KINDS}
    return {kind: (len(found & all), len(all)) for kind, all in totals.items()}


def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("dead_cells: save not found")
        parts = _parts(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        user, names, F = _player(parts["player"]), table("dead_cells"), Facts()
        word, stats = names["word"], user["userStats"]
        try:
            run = _run(parts)
        except _BROKEN:     # a run of another version of the game: what the player has is still true
            run = None
        collections = _collections(user, _addons(parts), names)
        place = chapter = None
        progress = {"runs": stats["runs"], "wins": stats["runsCompleted"], "cells_earned": stats["cellsEarned"],
                    "kills_total": sum(monster["killed"] for monster in stats["monsters"])}
        F.sfact("runs", "signpost", None, num(progress["runs"]))
        F.sfact("wins", "trophy", None, num(progress["wins"]))
        if run:
            place = select(names["levels"].get(run["mainLevel"]))
            # User.br_numActivated: the custom mode has a number of its own
            custom = (run.get("cgData") or {}).get("numBossCells", -1)
            active = custom if custom >= 0 else user["bossRuneActivated"]
            if active:
                chapter = select(word["active_one" if active == 1 else "active"]).format(num(active))
            progress.update(run_time=int(run["gameTimeS"]), gold=run["money"])
            if dur(progress["run_time"]):
                F.sfact("run_time", "clock", select(word["run_time"]), dur(progress["run_time"]))
            F.sfact("gold", "coin", None, num(progress["gold"]))
        F.sfact("kills_total", "skull", None, num(progress["kills_total"]))
        F.sfact("cells_earned", "orb", None, num(progress["cells_earned"]))
        if min(progress.values()) < 0:
            raise SaveFormatError("a counter below zero")
        F.counters("collections", select(word["progress"]),
                   [(kind, select(word[kind]), done, total) for kind, (done, total) in collections.items()])
        progress.update({kind: done for kind, (done, _) in collections.items()})
        proven = [*progress, *(key for key, value in (("place", place), ("chapter", chapter)) if value)]
        progress.update({kind + "_total": total for kind, (_, total) in collections.items()})
        return finish({
            "place": place, "chapter": chapter, "objective": None, "progress": progress, "facts": F.items,
            "proven": proven, "unproven": [], "fact_sources": F.sources,
            "nonmonotonic": {"gold": "money of the run: it is found and spent", "run_time": "every run begins from zero"},
        }, path, extra=("kills_total", "cells_earned"))
    except _BROKEN:
        return empty("dead_cells: the save could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
