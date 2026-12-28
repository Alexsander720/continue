"""Nine Sols (1809540): the zone, what waits there after the last death, and what is found in New Kunlun out of all there is.

saveslot<n>/flags.sav is a deflated msgpack list: a version, the data of the slot as JSON and {id of a flag: its fields}; the
first versions of the game wrote the same two documents as meta.txt and flags.txt. Every number is one the game itself keeps:
the three counters of its map, the database, the skill tree and the collections of its achievements: games/nine_sols/proof.md.
"""
from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path
import re
import zlib

from ddsaves import _aes
from ddsaves._common import (
    dur, empty, finish, is_unsafe_path as _unsafe, lang, listing, msgpack_unpack, num, play_seconds,
    proton_user, ranked_saves, read_bytes, read_candidates, save_candidates, select, table, ui,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError

APPID = 1809540
SUB = "AppData/LocalLow/RedCandleGames/NineSols"
SLOT = re.compile(r"saveslot\d{1,2}")            # saveslot0_BeforeNoReturnPoint is a copy of the game, not a slot
MAX_DECOMPRESSED_BYTES = 64 * 1024 * 1024
LEGACY = b"1234567812345678"                      # key and first block of meta.txt and flags.txt (RCGAESUtility)
COUNTED = ("mini_bosses", "resources", "information")
WORLD, HERO = ("seals", *COUNTED, "database"), ("skills", "jades", "arrows", "poisons")
# The field that means "the player has it". An arrow and a page of the database are unlocked; a better arrow replaces the old
# one in the quiver, so `acquired` would forget the first two levels of it.
LISTS = {"seals": (("seals",), "acquired"), "database": (("characters", "objects"), "unlocked"), "skills": (("skills",), "acquired"),
         "jades": (("jades",), "acquired"), "arrows": (("arrows",), "unlocked"), "poisons": (("poisons",), "acquired")}
_NONMONOTONIC = {"jin": "money: it is found and spent", "free_points": "points wait here until they are spent on a skill",
                 "deaths": "an earlier copy of the game brings back its own count when it is continued"}
_BROKEN = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError, zlib.error)


def _candidates(path_or_dir=None):
    if path_or_dir is not None:
        path = Path(path_or_dir)
        if _unsafe(path):
            return None
        if path.is_file():
            return path
        folders = [path]
    else:
        folders = [Path(os.environ["USERPROFILE"]) / SUB] if os.environ.get("USERPROFILE") else []
        folders += [user / SUB for user in proton_user(APPID)]
    saves = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        slots = [folder]
        for count, path in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if SLOT.fullmatch(path.name) and not _unsafe(path) and path.is_dir():
                slots.append(path)
        for slot in slots:
            files = [slot / name for name in ("flags.sav", "flags.txt")]
            saves += [path for path in files if not _unsafe(path) and path.is_file()][:1]
    return ranked_saves(saves)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _decompress_save(data):
    inflater = zlib.decompressobj(-15)
    payload = inflater.decompress(data, MAX_DECOMPRESSED_BYTES + 1)
    if len(payload) > MAX_DECOMPRESSED_BYTES or inflater.unconsumed_tail:
        raise SaveFormatError("flags.sav is larger than 64 MiB")
    if not inflater.eof:
        raise SaveFormatError("flags.sav is cut off")
    return payload


def _legacy(path):
    return json.loads(_aes.unpad(_aes.cbc_decrypt(LEGACY, LEGACY, base64.b64decode(read_bytes(path), validate=True))))


def unpack(path):
    """(the data of the slot, {id: fields})"""
    path = Path(path)
    if path.suffix == ".txt":
        meta, flags = _legacy(path.with_name("meta.txt")), _legacy(path.with_name("flags.txt"))
    else:
        top = msgpack_unpack(_decompress_save(read_bytes(path)))
        if not isinstance(top, list) or len(top) != 3 or not isinstance(top[1], str):
            raise SaveFormatError("flags.sav has another layout")
        meta, flags = json.loads(top[1]), top[2]
    if not isinstance(meta, dict) or not isinstance(flags, dict):
        raise SaveFormatError("flags.sav has another layout")
    return meta, flags


def _number(record, field):
    value = record.get(field, 0)
    if type(value) not in (int, float) or not 0 <= value < 10 ** 9 or value != int(value):     # NaN fails too
        raise SaveFormatError(field)
    return value


def _has(flags, ident, field):
    record = flags.get(ident)
    return isinstance(record, dict) and record.get(field) is True


def _place(meta, names):
    """The title of the scene and its record; the root node of the last rest when the scene has no map data, as on the slot."""
    scene, node = meta.get("atSceneGuid"), meta.get("lastTeleportPointPath")
    zone = names["zones"].get(scene) if isinstance(scene, str) else None
    title = zone["name"] if zone else names["nodes"].get(node) if isinstance(node, str) else None
    return None if title is None else select(names["names"][title]), zone


def _goal(flags, zone, names):
    """What the map of the game marks: the drops of the last death, else what is left in the zone whose chip the player has."""
    word, record = names["word"], flags.get(names["dropped"])
    if isinstance(record, dict) and record.get("HasDeadRecord") is True:
        scene, jin = record.get("DeadScene"), int(_number(record, "ContainMoney"))
        title = next((select(names["names"][row["name"]]) for row in names["zones"].values() if row["scene"] == scene), None)
        if title:
            return select(word["dropped"]).format(place=title) + (f" ({select(word['jin'])}: {num(jin)})" if jin else "")
    here = names["maps"].get(zone.get("map")) if zone else None
    if not here or not _has(flags, here["chip"], "acquired"):
        return None
    left = []
    for kind in ("resources", "information", "mini_bosses"):
        rest = sum(not _has(flags, ident, "field") for ident in here.get(kind, ()))
        name = select(word[kind])
        if rest:
            left.append(f"{name if lang() == 'de' else name.lower()} {rest}")
    return select(word["left_here"]).format(what=listing(left)) if left else None


def _found(flags, names):
    """{category: (found, all there is)}"""
    counts = {}
    for kind in COUNTED:
        idents = [ident for row in names["maps"].values() for ident in row.get(kind, ())]
        counts[kind] = (sum(_has(flags, ident, "field") for ident in idents), len(idents))
    for kind, (lists, field) in LISTS.items():
        idents = [ident for name in lists for ident in names["lists"][name]]
        counts[kind] = (sum(_has(flags, ident, field) for ident in idents), len(idents))
    return counts


def _card(meta, flags, path):
    names = table("nine_sols")
    word = names["word"]
    place, zone = _place(meta, names)
    memories = meta.get("memoryMode") is True           # a set of boss fights with everything unlocked: nothing to count
    ended = any(meta.get(flag) is True for flag in ("finishedCreditRoll", "secondTimePlay", "trueEndTriggered", "badEndTriggered"))
    chapter = select(word["battle_memories"]) if memories else ui("story_completed") if ended else None
    objective = None if memories else _goal(flags, zone, names)
    raw_play = meta.get("playTime", 0)
    if type(raw_play) not in (int, float) or raw_play < 0 or (isinstance(raw_play, float) and not math.isfinite(raw_play)):
        raise SaveFormatError("playTime")
    play = play_seconds(raw_play)
    play = round(play, 1) if play is not None else None
    facts, progress = Facts(), {}

    def show(field, icon, label, value, text, shown=True):
        progress[field] = value
        if shown:
            facts.sfact(field, icon, label, text)
    if not memories:
        level, points, jin, deaths = (int(_number(meta, field)) for field in ("level", "skillPointLeft", "gold", "deathCount"))
        show("yi_level", "level", select(word["level"]), level, num(level), level > 0)
        show("free_points", "star", select(word["skill_points"]), points, num(points), points > 0)
        show("jin", "coins", select(word["jin"]), jin, num(jin), jin > 0)
        show("deaths", "skull", None, deaths, num(deaths), deaths > 0)
    if play is not None:
        show("play_time", "clock", None, play, dur(play), play >= 60)
    counts = _found(flags, names)
    for id, kinds in (("new_kunlun", () if memories else WORLD), ("status", () if memories else HERO)):
        progress.update({kind: counts[kind][0] for kind in kinds})
        facts.counters(id, select(word[id]), [(kind, select(word[kind]), *counts[kind]) for kind in kinds if counts[kind][0]])
    proven = [key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value] + list(progress)
    progress.update({f"{kind}_total": total for kind, (_, total) in counts.items() if kind in progress})
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": place, "chapter": chapter, "objective": objective, "play_seconds": play, "progress": progress,
                   "facts": facts.items, "fact_sources": facts.sources, "proven": proven, "unproven": [],
                   "nonmonotonic": {} if memories else dict(_NONMONOTONIC)}, path, extra=("deaths", "status"))


def _read_one(path_or_dir=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("Nine Sols save (flags.sav) not found")
        return _card(*unpack(path), path)
    except _BROKEN:
        return empty("flags.sav could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
