"""Fran Bow (362680): the chapter, what lies in Fran's purse, the achievements of the chapter and the save's own picture.

Source: `FranBow_<slot>.save` (Adventure Creator, BinaryFormatter; the same two streams as in Sally Face). Slot 0 is the
game's autosave, written after every change of room; the newest slot wins. The save names the room, the game's files say
which chapter it belongs to. Fran Bow has no written room names and stores no objective, so neither is invented here:
the picture the game keeps next to the slot shows the spot instead.
The save does not say which achievements are unlocked: the page asks Steam by `ach_key` and dims the ones still missing.
Names and pictures come from the game's files (games/fran_bow/tables.py, pictures.py); evidence is in proof.md there.
"""
from __future__ import annotations

import os
import re
import struct
from pathlib import Path

from ddsaves import _sally_face_reader as ac
from ddsaves._common import (
    deck_home, empty, finish, is_unsafe_path, labels, proton_user, ranked_saves, read_candidates,
    save_candidates, select, table,
)


APPID = 362680
SUB = Path("AppData/LocalLow/Killmonday Games AB/Fran Bow")
NATIVE_DIRS = (".config/unity3d/Killmonday Games AB/Fran Bow",)
SLOT = re.compile(r"FranBow_\d{1,3}\.save")
MAX_ENTRIES = 1024
SHOWN = 8   # pictures from the purse; the heading counts all of them


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={})
    return out


def _slots(folder):
    folder = Path(folder)
    if is_unsafe_path(folder) or not folder.is_dir():
        return []
    found = []
    for count, entry in enumerate(folder.iterdir()):
        if count >= MAX_ENTRIES:
            break
        if SLOT.fullmatch(entry.name):
            found.append(entry)
    return found


def _folders():
    if os.environ.get("USERPROFILE"):
        yield Path(os.environ["USERPROFILE"]) / SUB
    yield from (deck_home() / sub for sub in NATIVE_DIRS)
    yield from (user / SUB for user in proton_user(APPID))


def _candidates(path_or_dir=None):
    if path_or_dir is None:
        return ranked_saves(slot for folder in _folders() for slot in _slots(folder))
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    if path.is_dir():
        return ranked_saves(_slots(path))
    return path if path.is_file() and SLOT.fullmatch(path.name) else None


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _purse(inventory, names):
    """Newest first: the game appends everything Fran picks up to the end of its list."""
    counts = {str(slot["id"]): slot["quantity"] for slot in reversed(inventory) if select(names.get(str(slot["id"])))}
    return [{"key": f"item:{number}", "name": select(names[number]) + (f" ×{count}" if count > 1 else ""),
             "icon_rel": f"ddsaves/data/fran_bow_icons/item_{number}.png"} for number, count in counts.items()]


def _row(out, field, kind, people, label, source):
    out["facts"].append({"id": field, "groups": [{"kind": kind, "label": label, "people": people}]})
    out["fact_sources"].update({person["key"]: source for person in people})


def _read_one(path_or_dir=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("fran_bow: no save found")
        state = ac._parse_save(path)
        data = table("fran_bow")
        chapter = data["scenes"].get(state["scene_name"])
        out = _empty("")
        if chapter:
            row = data["chapters"][chapter]
            out["place"], out["chapter"] = select(row["title"]), select(row["number"])
        purse, words = _purse(state["inventory"], data["items"]), labels()["labels"]
        if purse:
            _row(out, "purse", "items", purse[:SHOWN], f"{select(words['purse'])} · {len(purse)}", "purse")
        if goals := data["achievements"].get(chapter):
            _row(out, "chapter_achievements", "ach", [{"key": key, "name": name, "ach_key": key} for key, name in goals],
                 select(words["chapter_achievements"]), "chapter")
        out["progress"] = {"room": state["scene_name"], "purse": [slot["id"] for slot in state["inventory"]]}
        out["proven"] = [key for key in ("place", "chapter") if out[key]] + ["purse"]
        picture = path.with_suffix(".jpg")   # written by the game together with the slot
        if picture.is_file():
            out["save_picture"] = str(picture)
        return finish(out, path)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RecursionError,
            struct.error):
        return _empty("fran_bow: unreadable save")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
