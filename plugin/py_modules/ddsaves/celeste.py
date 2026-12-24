"""Celeste (504230): the chapter, its last checkpoint and what has been found on the mountain out of all there is.

Saves/<slot>.celeste is the class SaveData of the game written as XML. Where "Continue" leads, which checkpoint is the last one
and where the totals come from: games/celeste/proof.md. The names of the player and of Theo's sister never leave this file.
"""
from __future__ import annotations

import os
from pathlib import Path
import re

from ddsaves._card import Facts
from ddsaves._common import deck_home, empty, finish, game_dirs, is_unsafe_path as _unsafe, newest, num, select, table
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 504230
MAX_BYTES = 64 * 1024 * 1024
NATIVE_DIRS = [".local/share/Celeste/Saves"]
SIDES = ("Normal", "BSide", "CSide")
HEARTS = ("hearts", "hearts_b", "hearts_c")
_SLOT = re.compile(r"[0-9]+\.celeste\Z")


def find(path_or_dir=None):
    if path_or_dir is not None:
        original = Path(path_or_dir)
        if ".." in original.parts:
            return None
        path = Path(os.path.abspath(original))
        if _unsafe(path):
            return None
        if path.is_file():
            return path if _SLOT.fullmatch(path.name) else None
        folders = (path, path / "Saves")
    else:
        folders = [root / "Saves" for root in game_dirs("Celeste")]
        home = deck_home()
        if home.is_absolute():
            folders.append(home / NATIVE_DIRS[0])
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, path in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if _SLOT.fullmatch(path.name) and not _unsafe(path) and path.is_file():
                candidates.append(path)
    return newest(candidates)


class _Node:
    def __init__(self, tag, attributes):
        self.tag, self.attributes, self.children, self.text = tag, attributes, [], ""

    def all(self, name):
        return [child for child in self.children if child.tag == name]

    def child(self, *names):
        """The only child of that name, or an empty one, so that a missing part reads as "nothing yet"."""
        node = self
        for name in names:
            found = node.all(name)
            if len(found) > 1:
                raise SaveFormatError("duplicate field")
            node = found[0] if found else _Node(name, {})
        return node

    def number(self, name, needed=False):
        node = self.child(name)
        text = node.text.strip()
        if not text and not needed and not node.children:
            return 0
        if node.children or not (text.isascii() and text.isdigit() and len(text) <= 19 and int(text) < 2 ** 63):
            raise SaveFormatError("not a number")
        return int(text)

    def yes(self, name):
        return self.attributes.get(name) == "true"


def _xml(raw):
    """Expat with a limit on depth and size; declarations and entities are refused."""
    import pyexpat
    parser = pyexpat.ParserCreate()
    top = _Node("", {})
    stack, count = [top], 0

    def refuse(*_):
        raise SaveFormatError("XML declaration forbidden")

    def start(tag, attributes):
        nonlocal count
        count += 1
        if count > 100_000 or len(stack) > 64 or len(attributes) > 128:
            raise SaveFormatError("XML complexity bound")
        node = _Node(tag, attributes)
        stack[-1].children.append(node)
        stack.append(node)

    def text(value):
        stack[-1].text += value

    parser.buffer_text = True
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = text
    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = refuse
    try:
        parser.Parse(raw, True)
    except pyexpat.ExpatError as exc:
        raise SaveFormatError("invalid XML") from exc
    if [node.tag for node in top.children] != ["SaveData"]:
        raise SaveFormatError("unexpected XML root")
    return top.children[0]


def _strings(node):
    return {child.text for child in node.all("string")}


def _place(save, areas):
    """(area, side, session): where "Continue" of the file menu leads, the rule of OuiFileSelectSlot.OnContinueSelected."""
    session = save.child("CurrentSession")
    if session.yes("InArea"):
        at = session.child("Area").attributes
        return at.get("ID"), at.get("Mode"), session
    if areas and not areas["0"][0].yes("Completed") and save.child("CheatMode").text != "true":
        return "0", "Normal", None
    last = save.child("LastArea").attributes
    old = session.child("OldStats", "Modes").all("AreaModeStats")
    # Session.ShouldAdvance: the chapter was finished for the first time, the map moves on to the next one.
    if old and session.child("Area").attributes.get("Mode") == "Normal" and not old[0].yes("Completed") \
            and session.child("Area").attributes.get("ID") != "10":
        return str(save.number("UnlockedAreas")), last.get("Mode"), None
    return last.get("ID"), last.get("Mode"), None


def read(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("celeste: save not found")
        save = _xml(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        names, F = table("celeste"), Facts()
        word, total = names["word"], names["total"]
        areas = {}   # {area: the statistics of its three sides}
        for area in save.child("Areas").all("AreaStats"):
            sides = area.child("Modes").all("AreaModeStats")
            areas[area.attributes.get("ID")] = sides + [_Node("AreaModeStats", {})] * (3 - len(sides))
        if areas:
            areas.setdefault("0", [_Node("AreaModeStats", {})] * 3)

        def berries(area):
            return {berry.attributes.get("Key") for berry in areas[area][0].child("Strawberries").all("EntityID")}

        area, side, session = _place(save, areas)
        place, chapter = select(names["area"].get(area)), None
        number = names["number"].get(area)
        if place and number:
            parts = [select(names["chapter"]).format(x=number)]
            if side in names["mode"]:
                parts.append(select(names["mode"][side]))
            if session and side in SIDES and area in areas:
                # ReturnMapHint: the last one of the list that was visited in this climb and is open in the statistics.
                seen = _strings(session.child("LevelFlags")) & _strings(areas[area][SIDES.index(side)].child("Checkpoints"))
                reached = [name for room, name in names["checkpoints"].get(area, {}).get(side, ()) if room in seen]
                parts += [select(name) for name in reached[-1:]]
            chapter = " - ".join(parts)

        progress = {"deaths": save.number("TotalDeaths", True), "play_seconds": save.number("Time", True) // 10_000_000}
        if side == "Normal" and area in areas and names["berries"].get(area):
            here, every = len(berries(area) - set(names["not_red"][area])), names["berries"][area]
            finished = areas[area][0].yes("Completed")   # the game tells how many there are once the chapter is behind
            progress["chapter_berries"] = here
            if finished:
                progress["chapter_berries_total"] = every
            if here or finished:
                F.sfact("chapter_berries", "leaf", select(word["chapter_berries"]), f"{here} / {every}" if finished else num(here))
        F.sfact("deaths", "skull", None, num(progress["deaths"]))

        golden = save.number("TotalGoldenStrawberries")
        moon = "10" in areas and not berries("10").isdisjoint(names["moon"])
        red = max(0, save.number("TotalStrawberries", True) - golden - moon)
        found = {"strawberries": red, "golden_berries": golden}
        if areas:
            found["cassettes"] = sum(area.yes("Cassette") for area in save.child("Areas").all("AreaStats"))
            for key, index in zip(HEARTS, range(3)):
                found[key] = sum(sides[index].yes("HeartGem") for sides in areas.values())
        # SaveData.UnlockedModes: the first cassette opens the B-sides, sixteen hearts open the C-sides.
        shown = {"strawberries": True, "hearts_b": found.get("cassettes"), "hearts_c": sum(found.get(key, 0) for key in HEARTS) >= 16}
        label = {**word, "hearts_b": word["hearts"], "hearts_c": word["hearts"]}
        cells = []
        for key, count in found.items():
            progress.update({key: count, key + "_total": total[key]})
            if count or shown.get(key):
                name = select(label[key])
                if key in ("hearts_b", "hearts_c"):
                    name += " - " + select(names["mode"]["BSide" if key == "hearts_b" else "CSide"])
                cells.append((key, name, count, total[key]))
        F.counters("totals", select(word["totals"]), cells)

        proven = [key for key in progress if not key.endswith("_total")]
        proven += [key for key, value in (("place", place), ("chapter", chapter)) if value]
        return finish({
            "place": place, "chapter": chapter, "objective": None, "progress": progress, "play_seconds": progress["play_seconds"],
            "facts": F.items, "fact_sources": F.sources, "proven": proven, "unproven": [],
            "nonmonotonic": {"chapter_berries": "every chapter has berries of its own"} if "chapter_berries" in progress else {},
        }, path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError, ImportError):
        return empty("celeste: unreadable save")
