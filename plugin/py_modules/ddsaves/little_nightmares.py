"""Little Nightmares (424840), the original PC version: the chapter, what is found in it and in the whole game, deaths.

Source: `<account>_SaveSlot<n>_meta.sav`, the few texts the game shows in the list of its saves (AtlasMetaState): CPL the
level, C the names of everything collected, TPT the seconds played, TD how often Six died. Which thing lies in which
chapter, and what the game calls the chapters and the counters, comes from its files: games/little_nightmares/tables.py.
The slots lie in the folder of the game (Steam's own cloud takes them from there). The newest one wins.
"""
import math
import os
from pathlib import Path

from ddsaves._common import (
    dur, game_dirs, is_unsafe_path, labels, num, proton_user, ranked_saves, read_bytes, read_candidates,
    save_candidates, select, table,
)

from ddsaves._card import Facts, empty, finish
from ddsaves._nightmares_binary import atlas_meta

APPID = 424840
SUB = "Atlas/Saved/SaveGames"
SLOTS = "*SaveSlot*_meta.sav"
_NONMONOTONIC = dict.fromkeys(("here_nomes", "here_statues", "here_flotsam"), "belongs to one chapter")


def _candidates(path_or_dir=None):
    if path_or_dir is None:
        roots = game_dirs("Little Nightmares") + [user / "AppData/Local" for user in proton_user(APPID)]
        roots += [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
        return ranked_saves(slot for root in roots for slot in (root / SUB).glob(SLOTS))
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    if path.is_file():
        return path if path.name.endswith("_meta.sav") else path.with_name(path.stem + "_meta.sav")
    return ranked_saves(path.rglob(SLOTS)) if path.is_dir() else None


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _number(meta, key):
    """A number the save writes as text; 0 when it is not there."""
    value = float((meta.get(key) or ["0"])[0])
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{key} is not a number of things")
    return int(value)


def _card(meta, path):
    names, facts = table("little_nightmares"), Facts()
    word, collected = names["words"], set(meta.get("C", ()))
    level = meta["CPL"][0] if "CPL" in meta else ""
    chapter = names["chapters"].get(level)
    lies = {kind: [thing for row in names["chapters"].values() for thing in row["holds"].get(kind, ())]
            for kind in ("nomes", "statues", "flotsam")}
    found = {kind: len(collected.intersection(things)) for kind, things in lies.items()}
    here = {kind: len(collected.intersection(things)) for kind, things in chapter["holds"].items()} if chapter else {}
    progress = {"level": level.rsplit("/", 1)[-1], **found, **{f"here_{kind}": count for kind, count in here.items()},
                "deaths": _number(meta, "TD"), "play_seconds": _number(meta, "TPT")}
    facts.counters("here", select(word["here"]), [(f"here_{kind}", select(word[kind]), count, len(chapter["holds"][kind]))
                                                  for kind, count in here.items()])
    facts.counters("collected", select(labels()["labels"]["collected"]),
                   [(kind, select(word[kind]), count, len(lies[kind])) for kind, count in found.items() if count])
    if progress["deaths"]:
        facts.sfact("deaths", "skull", None, num(progress["deaths"]))
    if progress["play_seconds"] >= 60:
        facts.sfact("save_time", "clock", None, dur(progress["play_seconds"]), source="play_seconds")
    proven = (["place", "chapter"] if chapter else []) + [key for key in progress if key != "level"]
    name = select(chapter["name"]) if chapter else None
    return finish({"place": name, "chapter": name, "objective": None, "progress": progress, "facts": facts.items,
                   "fact_sources": facts.sources, "proven": proven, "unproven": [],
                   "nonmonotonic": {key: why for key, why in _NONMONOTONIC.items() if key in progress}}, path,
                  extra=("save_time",))


def _read_one(path_or_dir=None):
    return read_slot(find(path_or_dir))


def read_slot(path):
    if path is None or not path.is_file():
        return empty("little_nightmares: no save found")
    try:
        return _card(atlas_meta(read_bytes(path)), path)
    except (OSError, ValueError, UnicodeError, IndexError, KeyError, TypeError, OverflowError):
        return empty("little_nightmares: unreadable save")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
