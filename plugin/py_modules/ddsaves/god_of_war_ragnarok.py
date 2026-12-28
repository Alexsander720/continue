"""God of War Ragnarök (appid 2322010): GOWRSAVE<N> in "Saved Games/God of War Ragnarök/<id>/".

How the save is read, checked on 25 slots of one playthrough:
  - the header holds four numbers of texts: the realm, the area, the quest and what is to be done now. Next to them stand
    the words themselves in the language the game was saved in; the card takes the numbers, so it speaks the language of
    Steam, and falls back to the words when a number is not known;
  - play time and the counter of saves, which tells the newest slot, are in the header too;
  - Table 1 (`counters`): the counters of the quests. Every area of the map has a list of what can be found there, and
    each line of it is a counter with a total (data/god_of_war_ragnarok.json, `regions`). All 262 of them only grow, and
    each reaches its total in the very slot where the game marks the line as done;
  - Table 2 (`stages`): how far every quest is; the story is 17 of them;
  - Hacksilver is an item of the hero's wallet. The number at 0x198 of the header is everything earned in the whole game,
    not the one on the screen.
The words, the totals and the keys come from the files of the game: tools/god_of_war_tables.py.
"""
from __future__ import annotations

import os
import json
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ddsaves._card import Facts
from ddsaves._common import (dur, empty, finish, labels, num, own_saves, proton_user, read_bytes, read_prefix, select,
                             table, ui)

APPID = 2322010
MAGIC_VERSION = 0x00660404
STRING_OFFSET, STRING_END = 0x50, 0x190
HERO_WALLET_HASH = 0x00004895C643225F
HACKSILVER = 0x5AE80674D240529E
TABLE1_OFFSET = 0x08840            # uint32 number of records, then records <QQII>: key, value, two service words
TABLE1_BOOL_TRUE = 0x0000A8CE0F4DDD8B
QUEST_DONE = 4                     # Table 2: 0 not begun, 2 under way, 4 done, in the low byte
MAX_RECORDS = 20000
FOUND = ("nornir_chests", "legendary_chests", "lore", "artifacts", "treasure", "rifts", "remnants")
# What the player meets from the start. Anything else is named only after the first one is found: "Remnants of Asgard"
# on the card of a player who is still on the way there would tell how the story ends.
KNOWN = {"nornir_chests", "legendary_chests", "lore", "artifacts", "odin_ravens", "favor"}
FOLDERS = ("God of War Ragnarök", "God of War Ragnarok")


def _saved_games_dirs() -> List[Path]:
    out: List[Path] = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                out.append(Path(os.path.expandvars(winreg.QueryValueEx(k, "{4C5C32FF-BB9D-43b0-B5B4-2D72E54EAAA4}")[0])))
        except OSError:
            pass
        home = Path(os.environ.get("USERPROFILE") or Path.home())
        out += [home / "Saved Games", home / "OneDrive/Saved Games"]
    out += [u / "Saved Games" for u in proton_user(APPID)]
    return out


def default_dirs() -> List[Path]:
    dirs = []
    for base in _saved_games_dirs():
        for name in FOLDERS:
            root = base / name
            if root.is_dir():
                dirs += [d for d in root.iterdir() if d.is_dir() and any(d.glob("GOWRSAVE*"))]
    return own_saves(dirs)


def header(buf: bytes) -> Optional[Dict[str, Any]]:
    if len(buf) < 0x1C0:
        return None
    if struct.unpack_from("<I", buf, 0x0C)[0] != MAGIC_VERSION or struct.unpack_from("<I", buf, 0x4C)[0] != MAGIC_VERSION:
        return None
    realm, area, quest, goal = struct.unpack_from("<4I", buf, 0x1A8)
    return {"text": buf[STRING_OFFSET:STRING_END].split(b"\x00")[0].decode("utf-8", "replace").strip(),
            "play_seconds": struct.unpack_from("<I", buf, 0x190)[0],
            "realm": realm, "area": area, "quest": quest, "goal": goal,
            "save_counter": struct.unpack_from("<I", buf, 0x1BC)[0]}


def _where(names, h):
    """(place, quest, what to do). A house of its own is its own realm, so its name comes once."""
    def words(kind, number):
        return select(names[kind].get(str(number)))

    realm, area, quest = words("places", h["realm"]), words("places", h["area"]), words("quests", h["quest"])
    if realm and area:
        place = " - ".join(dict.fromkeys((realm, area)))
        written = h["text"].split(" - ")
        return place, quest or (written[-1] if len(written) > 1 else None), words("goals", h["goal"])
    place, _, written = h["text"].rpartition(" - ")
    return place or h["text"], quest or (written if place else None), words("goals", h["goal"])


def wallet(data: bytes) -> Dict[int, int]:
    off = data.find(struct.pack("<Q", HERO_WALLET_HASH))
    if off < 0 or off + 20 > len(data):
        return {}
    wallet, cur = {}, off + 20
    for _ in range(min(struct.unpack_from("<I", data, off + 8)[0], 100000)):
        if cur + 16 > len(data):
            break
        h, q = struct.unpack_from("<QI", data, cur)
        wallet[h] = q
        cur += 16
    return wallet


def counters(data: bytes) -> Optional[Dict[int, int]]:
    """Table 1: {key: value}. A counter that has not begun has no record. None when there is no such table."""
    if len(data) < TABLE1_OFFSET + 4:
        return None
    count = struct.unpack_from("<I", data, TABLE1_OFFSET)[0]
    end = TABLE1_OFFSET + 4 + count * 24
    if not 0 < count < MAX_RECORDS or end > len(data):
        return None
    return {key: value >> 11 for key, value, _a, _b in struct.iter_unpack("<QQII", data[TABLE1_OFFSET + 4:end])
            if value != TABLE1_BOOL_TRUE and value < (1 << 32)}


def stages(data: bytes) -> Optional[Dict[int, int]]:
    """Table 2, right after Table 1: {hash of a quest: how far it is}. None when it is not there."""
    start = TABLE1_OFFSET + 4 + struct.unpack_from("<I", data, TABLE1_OFFSET)[0] * 24
    if start + 16 > len(data):
        return None
    _size, version, _room, count = struct.unpack_from("<4I", data, start)
    end = start + 16 + count * 24
    if version != 2 or count > MAX_RECORDS or end > len(data):
        return None
    return {quest: stage & 0xFF for quest, _a, _b, stage, _c in struct.iter_unpack("<QIIII", data[start + 16:end])}


def _lists(names, area, values):
    """What the lists of the map say: ({kind: [found, all]} for the area, the same for all realms together)."""
    here, world = {}, {}
    for number, rows in names["regions"].items():
        for kind, key, total in rows:
            done = min(values.get(key, 0), total)
            if kind == "favor":                # an area asks for each of them once
                done, total = int(done == total), 1
            for found in (world, here) if number == str(area) else (world,):
                row = found.setdefault(kind, [0, 0])
                row[0] += done
                row[1] += total
    return here, world


def find(path_or_dir: Optional[Union[str, Path]] = None) -> Optional[Path]:
    """The newest slot by the game's own counter of saves: the file times of old copies can be mixed up."""
    if path_or_dir is not None and Path(path_or_dir).is_file():
        return Path(path_or_dir)
    dirs = [Path(path_or_dir)] if path_or_dir is not None else default_dirs()
    best, key = None, None
    for d in dirs:
        for p in d.glob("GOWRSAVE*"):
            try:
                h = header(read_prefix(p, 0x1C0))
            except (OSError, ValueError):
                continue
            if h and h["text"]:
                k = (h["save_counter"], p.stat().st_mtime)
                if key is None or k > key:
                    best, key = p, k
    return best


def read(path_or_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    try:
        return _read(path_or_dir)
    except Exception as e:
        return empty(f"God of War Ragnarök save could not be read: {type(e).__name__ if isinstance(e, OSError) else e}")


def _read(path_or_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    path = find(path_or_dir)
    if not path:
        return empty("God of War Ragnarök saves not found")
    data = read_bytes(path)
    h = header(data)
    if not h:
        return empty("Unknown header of the save")
    return _card(data, h, path)


def _card(data: bytes, h: Dict[str, Any], path: Path) -> Dict[str, Any]:
    names, F = table("god_of_war_ragnarok"), Facts()
    word, values = names["word"], counters(data)
    place, quest, goal = _where(names, h)
    progress: Dict[str, Any] = {"save_counter": h["save_counter"], "play_time": h["play_seconds"]}

    def cells(rows):
        return [(kind, select(names["names"][kind]), done, total) for kind, (done, total) in rows.items()]

    if values is not None:
        here, world = _lists(names, h["area"], values)
        left = {kind: row for kind, row in here.items() if row[0] < row[1]}
        local = {kind: row for kind, row in left.items() if kind in KNOWN or world[kind][0]}
        F.counters("here", select(word["here"]), cells(local))
        if local:
            # Keep the existing packaged pictures while giving local counts their own provenance.
            try:
                icon_map = json.loads((Path(__file__).resolve().parents[2] / "assets/game_icons/manifest.json").read_text(encoding="utf-8")).get(str(APPID), {})
            except (OSError, ValueError):
                icon_map = {}
            for cell in F.items[-1]["groups"][0]["people"]:
                kind = cell["key"]
                key = "here_" + kind
                cell["key"] = key
                if kind in icon_map:
                    cell["icon"] = "img:icons/" + icon_map[kind]
                F.sources.pop(kind, None)
                F.sources[key] = key
                progress[key] = local[kind][0]
        if here and not left:
            F.sfact("here", "check", select(word["area"]), select(word["all_found"]))
        if here:
            progress["here"] = sum(done for done, _ in here.values())
        quests = stages(data)
        if quests is not None:
            story, total = sum(quests.get(quest_hash) == QUEST_DONE for quest_hash in names["story"]), len(names["story"])
            progress["story"] = story
            F.sfact("story", "scroll", None, ui("story_over") if story == total else ui("story_stage", n=story + 1, total=total))
        favors = {kind: [min(values.get(key, 0), total), total] for kind, (key, total) in names["favors"].items()}
        found = {kind: world[kind] for kind in FOUND if world[kind][0]}
        F.counters("gow_favors", select(word["favors"]), cells(favors))
        F.counters("found", select(labels()["labels"]["collections"]), cells(found))
        progress.update({kind: done for kind, (done, _) in {**favors, **found}.items()})
    silver = wallet(data).get(HACKSILVER)
    if silver is not None:
        progress["silver"] = silver
        F.sfact("silver", "coins", None, num(silver))
    if dur(h["play_seconds"]):
        F.sfact("play_time", "clock", None, dur(h["play_seconds"]))
    proven = [*progress, *(key for key, value in (("place", place), ("chapter", quest), ("objective", goal)) if value)]
    if goal:
        progress["objective_desc"] = goal
    return finish({"place": place, "chapter": quest, "objective": goal, "progress": progress, "facts": F.items,
                   "play_seconds": h["play_seconds"], "proven": proven, "unproven": [], "fact_sources": F.sources,
                   "nonmonotonic": {"silver": "spent at the forge", **{key: "another area has a list of its own"
                                     for key in progress if key == "here" or key.startswith("here_")}}}, path,
                  extra=("found", "silver"))


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=1, default=str))
