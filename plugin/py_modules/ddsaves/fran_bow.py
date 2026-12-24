"""Fran Bow (362680): the chapter the player is in, what Fran put into her purse last, and the save's own picture.

Source: `FranBow_<slot>.save` (Adventure Creator, BinaryFormatter; the same two streams as in Sally Face). Slot 0 is the
game's autosave, written after every change of room; the newest slot wins. The save names the room, the game's files say
which chapter it belongs to. Fran Bow has no written room names and stores no objective, so neither is invented here:
the picture the game keeps next to the slot shows the spot instead.
Names come from the game's files through games/fran_bow/tables.py; evidence is in games/fran_bow/proof.md.
"""
from __future__ import annotations

import os
import re
import struct
from pathlib import Path

from ddsaves import _sally_face_reader as ac
from ddsaves._common import (deck_home, empty, fact, finish, is_unsafe_path, labels, listing, newest, proton_user, select,
                             table)

APPID = 362680
SUB = Path("AppData/LocalLow/Killmonday Games AB/Fran Bow")
NATIVE_DIRS = (".config/unity3d/Killmonday Games AB/Fran Bow",)
SLOT = re.compile(r"FranBow_\d{1,3}\.save")
MAX_ENTRIES = 1024
MAX_NAMES, MAX_WIDTH = 3, 46   # what one card field can carry without being cut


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


def find(path_or_dir=None):
    if path_or_dir is None:
        return newest(slot for folder in _folders() for slot in _slots(folder))
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    if path.is_dir():
        return newest(_slots(path))
    return path if path.is_file() and SLOT.fullmatch(path.name) else None


def _purse(inventory, names):
    """Newest first: the game appends everything Fran picks up to the end of its list."""
    unique = list(dict.fromkeys(name for name in (select(names.get(str(slot["id"]))) for slot in reversed(inventory))
                                if name))
    shown = unique[:1]
    for name in unique[1:MAX_NAMES]:
        if len(listing([*shown, name])) > MAX_WIDTH:
            break
        shown.append(name)
    text = listing(shown)
    rest = len(unique) - len(shown)
    return text[:1].upper() + text[1:] + (f" +{rest}" if rest else "")


def read(path_or_dir=None):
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
        purse = _purse(state["inventory"], data["items"])
        if purse:
            out["facts"].append(fact("purse", select(labels()["labels"]["purse"]), purse, id="purse"))
            out["fact_sources"]["purse"] = "purse"
        out["progress"] = {"room": state["scene_name"], "purse": [slot["id"] for slot in state["inventory"]]}
        out["proven"] = [key for key in ("place", "chapter") if out[key]] + ["purse"]
        picture = path.with_suffix(".jpg")   # written by the game together with the slot
        if picture.is_file():
            out["save_picture"] = str(picture)
        return finish(out, path)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RecursionError,
            struct.error):
        return _empty("fran_bow: unreadable save")
