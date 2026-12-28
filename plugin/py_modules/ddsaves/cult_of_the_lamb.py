"""Cult of the Lamb (1313140): the day, the open quest and the collections of the pause menu.

A save is two files. `meta_N` is what the list of save slots shows: the day, the followers, the percentage. `slot_N` is
the world itself: the quests and everything the player has found. Both are lists without names; the numbers of the fields
and the totals come from the code of the game (games/cult_of_the_lamb: tables.py, proof.md).

The player types the names of the cult, of followers and of animals. They never leave this file, and a quest that cannot
be told without such a name is skipped.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re

from ddsaves import _aes, _lz4
from ddsaves._common import (
    dur, empty, finish, is_unsafe_path, msgpack_unpack, num, percent, proton_user, ranked_saves, read_bytes,
    read_candidates, save_candidates, select, table,
)

from ddsaves._card import Facts

APPID = 1313140
SUB = Path("AppData/LocalLow/Massive Monster/Cult Of The Lamb/saves")
MAX_META = 64 * 1024
MAX_SLOT = 16 * 1024 * 1024
MAX_WORLD = 64 * 1024 * 1024
_META = re.compile(r"meta_([0-9]{1,3})\.(mp|json)\Z")
_BROKEN = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError)
# The place of a value in the list and its name in the JSON files of 2024.
_FIELDS = {
    "followers": (1, "FollowerCount"), "day": (4, "Day"), "play_seconds": (6, "PlayTime"),
    "bishop_1": (7, "Dungeon1Completed"), "bishop_2": (9, "Dungeon2Completed"),
    "bishop_3": (11, "Dungeon3Completed"), "bishop_4": (13, "Dungeon4Completed"),
    "completion": (24, "PercentageCompleted"), "woolhaven": (25, "DLCPercentageCompleted"),
    "woolhaven_on": (30, "ActivatedMajorDLC"),
}


# ---- the two files ---------------------------------------------------------------------------------------------
def decode(raw: bytes, limit: int):
    """E, the key, the first block, AES; inside it MessagePack, mostly packed with LZ4. Versions of 2024 wrote JSON."""
    if raw[:1] == b"E":
        raw = _aes.unpad(_aes.cbc_decrypt(raw[1:17], raw[17:33], raw[33:]))
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    if raw[:1] in (b"{", b"["):
        return json.loads(raw)
    value = msgpack_unpack(raw)
    if isinstance(value, list) and value and isinstance(value[0], bytes):
        # The first item is a row of numbers, the unpacked size of every block after it. The head of the row is missing.
        blocks = value[1:]
        sizes = msgpack_unpack(b"\xdc" + len(blocks).to_bytes(2, "big") + value[0])
        if any(type(size) is not int or size < 0 for size in sizes) or sum(sizes) > limit:
            raise ValueError("the blocks unpack to more than a save can be")
        value = msgpack_unpack(b"".join(_lz4.unpack(block, size) for block, size in zip(blocks, sizes)))
    return value


def _candidates(path_or_dir=None):
    if path_or_dir is not None:
        path = Path(os.path.abspath(path_or_dir))
        if is_unsafe_path(path):
            return None
        if path.is_file():
            if path.name.startswith("slot_"):
                path = path.with_name("meta_" + path.name[5:])
            return path if _META.fullmatch(path.name) else None
        folders = [path, path / "saves"]
    else:
        home = os.environ.get("USERPROFILE")
        folders = [Path(home) / SUB] if home else []
        folders += [user / SUB for user in proton_user(APPID)]
    found = []
    for folder in folders:
        if is_unsafe_path(folder) or not folder.is_dir():
            continue
        for number, path in enumerate(folder.iterdir()):
            if number >= 4096:
                raise ValueError("too many files beside the saves")
            if _META.fullmatch(path.name) and not is_unsafe_path(path) and path.is_file() and path.stat().st_size <= MAX_META:
                found.append(path)
    # The game opens .mp first, even beside a newer .json of an old version.
    packed = {(path.parent, path.stem) for path in found if path.suffix == ".mp"}
    found = [path for path in found if path.suffix == ".mp" or (path.parent, path.stem) not in packed]
    # Slots from 10 on are the copies the game makes before it adds an expansion to a save.
    slots = [path for path in found if int(_META.fullmatch(path.name)[1]) < 10]
    return ranked_saves(slots or (found if path_or_dir is not None else []))


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _head(path: Path) -> dict:
    """What the list of save slots knows."""
    value = decode(read_bytes(path), MAX_META)
    if isinstance(value, dict):
        head = {key: value.get(name) for key, (_, name) in _FIELDS.items()}
    elif isinstance(value, list) and 7 <= len(value) <= 128:
        head = {key: value[at] if at < len(value) else None for key, (at, _) in _FIELDS.items()}
    else:
        raise ValueError("not the metadata of this game")
    if any(type(head[key]) is not int or not 0 <= head[key] <= 1_000_000 for key in ("day", "followers")):
        raise ValueError("the day or the followers are not a number")
    seconds = head["play_seconds"]
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 0 <= seconds <= 1_000_000_000:
        raise ValueError("the play time is not a number")
    return head


def _world(meta: Path, keys: dict) -> dict:
    """The parts of the world the card needs, by name. {} when the file beside the metadata cannot be read."""
    path = meta.with_name("slot_" + meta.name[5:])
    try:
        if is_unsafe_path(path) or not path.is_file() or path.stat().st_size > MAX_SLOT:
            return {}
        value = decode(read_bytes(path), MAX_WORLD)
        if isinstance(value, dict):
            return {name: value.get(name) for name in keys}
        return {name: value[at] for name, at in keys.items() if at < len(value)}
    except _BROKEN:
        return {}


# ---- what has been collected -----------------------------------------------------------------------------------
def _collected(world: dict, names: dict) -> dict:
    """{key: (done, total)}, counted the way the menus of the game count them."""
    lists, dlc = names["lists"], world.get("MAJOR_DLC") is True

    def have(field):
        value = world.get(field)
        return {item for item in value if type(item) in (int, str)} if isinstance(value, list) else None

    def known(key):
        return lists[key] + (lists[key + "_dlc"] if dlc else [])

    counters = {}
    for key, field in (("tarot", "PlayerFoundTrinkets"), ("relics", "PlayerFoundRelics"),
                       ("doctrines", "DoctrineUnlockedUpgrades"), ("robes", "UnlockedClothing")):
        found = have(field)
        if found is None:
            continue
        every = set(lists[key] if key == "relics" else known(key))      # the relics of the DLC count from the start
        if lists.get(key + "_coop_sign") in found:                      # what two players can find, once they have begun
            every.update(lists[key + "_coop"])
        counters[key] = (len(found & every), len(every))
    found = have("FollowerSkinsUnlocked")
    if found is not None:                                               # a hidden form is not counted until it is found
        every = [skin for skin, hidden in known("forms") if skin in found or not hidden]
        counters["forms"] = (sum(skin in found for skin in every), len(every))
    found = have("UnlockedFleeces")
    if found is not None:                                               # some fleeces come in two kinds, one is enough
        every = known("fleeces")
        counters["fleeces"] = (sum(not found.isdisjoint(kinds) for kinds in every), len(every))
    found = have("LoreUnlocked")
    if found is not None:
        total = lists["lore"][world.get("SeasonsActive") is True]
        counters["lore"] = (min(len(found), total), total)
    return counters


# ---- the quest -------------------------------------------------------------------------------------------------
class _Quest:
    """One row of the quest list: [kind, fields]. A field is found by the number the class of this kind gives it."""

    def __init__(self, kind, fields, world, names):
        self.kind, self.fields, self.world, self.names = kind, fields, world, names

    def __getitem__(self, at):
        return self.fields[at] if at < len(self.fields) else None

    def name(self, kind, at):
        return select(self.names[kind].get(str(self[at])))

    def say(self, key, **parts):
        return self._fill(self.names["quest"][key], parts)

    def one_of(self, family, at, **parts):
        return self._fill(self.names["quest"][family].get(str(self[at])), parts)

    @staticmethod
    def _fill(text, parts):
        text = select(text)
        if any(isinstance(value, float) and not math.isfinite(value) for value in parts.values()):
            return None
        for key, value in parts.items() if text else ():
            mark = "{%s}" % key
            if mark in text:
                if value is None:
                    return None
                text = text.replace(mark, value if isinstance(value, str) else num(value))
        return text

    def sentence(self):
        kind, at = self.kind, self
        if kind == 0:
            return self.say("find_relic", place=self.name("place", 16), relic=self.name("relic", 17))
        if kind == 4:
            return self.say("build_many" if at[17] > 1 else "build", structure=self.name("structure", 16),
                            done=at[18], goal=at[17])
        if kind == 5:
            if at[21]:                                                  # a sentence of its own, known only to the code
                return None
            done = at[20] - (0 if at[22] or at[19] == -1 else at[19])
            place = self.name("place", 17)
            return self.say("collect_from" if place else "collect", item=self.name("item", 16), place=place,
                            done=max(0, min(done, at[18])), goal=at[18])
        if kind == 6:
            return self.say("cook", meal=self.name("meal", 16))
        if kind == 7:
            return self.say("robe", robe=self.name("robe", 16))
        if kind == 8:
            renamed = at[16] == self.names["keeper_quest"] and self.world.get("MysticKeeperName")
            return self.one_of("custom", 16) if at[17] == -1 and not renamed else None
        if kind == 9:
            return self.say("knucklebones", npc=self.name("npc", 16))
        if kind == 13:
            return self.one_of("children", 16)
        if kind == 15:
            return self.say("race", goal=at[16])
        if kind == 16:
            return self.say("flower_pots", done=at[16], goal=at[17])
        if kind == 17:
            return self.one_of("animal", 16, level=_roman(at[17]))
        if kind == 18:
            place = self.name("place", 20)
            return self.say("give_in" if place else "give", npc=self.name("npc", 16), item=self.name("item", 19),
                            place=place, done=at[17], goal=at[18])
        if kind == 20:                                                  # its real name is a secret until it is repaired
            weapon = self.names["legendary"][str(at[16])][at[16] in self.world["WeaponPool"]]
            return self.say("legendary", weapon=select(weapon))
        if kind == 22:
            return self.one_of("ritual", 16) if at[17] == at[18] == -1 else None
        if kind == 23:
            return self.say(self.names["decoration"].get(str(at[17])) or "decorations", done=at[18], goal=at[19])
        if kind == 24:
            text = self.one_of("cursed", 16) if at[20] == -1 else None
            return text and f"{text} ({num(at[18])}/{num(at[17])})"
        if kind == 25:
            if at[16] == 1:
                return self.say("recruit")
            return self.say("recruit_many", done=len(self.world["Followers"]), goal=at[16])
        if kind == 26:
            return self.say("clean", structure=self.name("structure", 16), done=at[18], goal=at[17])
        if kind == 27:
            return self.say("shoot", goal=5)
        if kind == 28:
            return self.say("fleece", fleece=self.name("fleece", 16))
        if kind == 31:
            return self.one_of("unlock", 16)
        if kind == 32:
            return self.say("use_relic")
        if kind == 33:
            done, goal = at[18], at[17]
            if any(type(value) not in (int, float) or not 0 <= value <= 2**31 - 1 or value != int(value)
                   for value in (done, goal)):
                return None
            line = self.say("wool_bet", npc=self.name("npc", 16), done=done, goal=goal)
            template = select(self.names["quest"]["wool_bet"])
            if line and "{done}" not in template:
                line += f" ({num(done)}/{num(goal)})"
            return line
        if kind == 39:
            return self.say("winter_decorations", done=at[17], goal=at[16])
        return None


def _roman(number: int) -> str:
    text = ""
    for value, letters in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")) if 0 < number < 40 else ():
        text += letters * (number // value)
        number %= value
    return text or str(number)


def _quest(world: dict, names: dict) -> tuple:
    """(heading, sentence) of the first open quest. The ones pinned to the corner of the screen go first."""
    pinned = world.get("TrackedObjectiveGroupIDs")
    pinned = pinned if isinstance(pinned, list) else []
    rows = world.get("Objectives")
    rows = [row for row in rows if isinstance(row, list) and len(row) == 2 and isinstance(row[1], list) and len(row[1]) > 12
            ] if isinstance(rows, list) else []
    rows.sort(key=lambda row: pinned.index(row[1][12]) if row[1][12] in pinned else len(pinned))
    for kind, fields in rows:
        if fields[2] or fields[3]:                                      # done or failed
            continue
        try:
            text = _Quest(kind, fields, world, names).sentence()
            title = select(names["group"].get(fields[1]))
        except _BROKEN:
            continue
        if text:
            return title, text
    return None, None


# ---- the card --------------------------------------------------------------------------------------------------
def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None or is_unsafe_path(path) or not path.is_file() or path.stat().st_size > MAX_META:
            return empty("cult_of_the_lamb: metadata not found")
        head, names = _head(path), table("cult_of_the_lamb")
        world = _world(path, names["keys"])
        word = {key: select(text) for key, text in names["word"].items()}
        progress = {key: head[key] for key in ("day", "followers", "play_seconds")}
        place = word["day"].replace("{0}", num(progress["day"]))
        chapter, objective = _quest(world, names)

        F = Facts()
        for key, shown in (("completion", True), ("woolhaven", head["woolhaven_on"])):
            if shown and type(head[key]) is int and 0 < head[key] <= 100:
                progress[key] = head[key]
                F.sfact(key, key, word.get(key), percent(head[key]))
        F.sfact("followers", "followers", word["followers"], num(progress["followers"]))
        if dur(progress["play_seconds"]):
            F.sfact("play_seconds", "play_seconds", None, dur(progress["play_seconds"]))
        bishops = [head[f"bishop_{number}"] for number in (1, 2, 3, 4)]
        counters = {"bishops": (sum(bishops), 4)} if all(type(done) is bool for done in bishops) else {}
        counters.update(_collected(world, names))
        for key, (done, total) in counters.items():
            progress[key], progress[key + "_total"] = done, total
        F.counters("collection", word["collection"], [
            (key, word[key], *counters[key])
            for key in ("bishops", "tarot", "relics", "forms", "fleeces", "doctrines", "robes", "lore") if key in counters])
        return finish({
            "place": place, "chapter": chapter, "objective": objective,
            "progress": {**progress, **({"objective_desc": objective} if objective else {})},
            "facts": F.items, "fact_sources": F.sources, "play_seconds": progress["play_seconds"],
            "proven": [key for key in progress if not key.endswith("_total")] + [
                key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value],
            "unproven": [],
            "nonmonotonic": {"followers": "how many live in the cult now: they come, die and leave"},
        }, path)
    except _BROKEN:
        return empty("cult_of_the_lamb: unreadable save")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
