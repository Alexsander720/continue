"""Little Nightmares II (860510): the chapter, the remains found in it and in the whole game, the hats, a few numbers.

Sources, two files of the game's own HeliosSave format side by side:
  ProgressionMetaData_<account>_<slot>.sav  the slot: its level, the seconds played, how often Mono died, the things he
                                            broke, the enemies he beat and how long he held Six by the hand
  MetaData_<account>.sav                    the profile: every hat (MASK_...) and every remain (KID_...) by name
Without an account the names are ProgressionMetaData_<slot>.sav and MetaData.sav. How many there are is what the
achievements of the game ask for: they keep their lists in the same file. The archive of the game is encrypted and was not
opened; the words are our own, with the nouns of the achievements on Steam (games/little_nightmares_2/tables.py).
"""
import math
import os
from pathlib import Path

from ddsaves._common import (
    dur, game_dirs, is_unsafe_path, num, proton_user, ranked_saves, read_bytes, read_candidates,
    save_candidates, select, table,
)

from ddsaves._card import Facts, empty, finish
from ddsaves._nightmares_binary import Cursor, helios

APPID = 860510
SUB = "Helios/Saved/SaveGames"
SLOTS = "ProgressionMetaData_*.sav"
SLOT, FOUND = "/Persistent/MetaGameProgression/", "/Persistent/Collectibles/"
_COUNTS = {"Deaths": "deaths", "BrokenItems": "broken", "EnemiesKilled": "kills_total", "TimeHandHeld": "hand_held",
           "CurrentPlayTime": "play_seconds"}
_NONMONOTONIC = {"here_remains": "belongs to one chapter"}


def _candidates(path_or_dir=None):
    if path_or_dir is None:
        roots = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
        roots += [user / "AppData/Local" for user in proton_user(APPID)]
        roots += [root / edition for root in game_dirs("Little Nightmares II") for edition in ("", "EnhancedEdition")]
        return ranked_saves(slot for root in roots for slot in (root / SUB).glob(SLOTS))
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    if path.is_file() and not path.name.startswith("ProgressionMetaData_"):
        beside = path.with_name("ProgressionMeta" + path.name)              # Data_0.sav is the slot itself
        return beside if beside.is_file() else ranked_saves(path.parent.glob(SLOTS))
    return path if path.is_file() else ranked_saves(path.rglob(SLOTS)) if path.is_dir() else None


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _collected(path):
    """[hats], [remains] of the profile the slot belongs to; nothing before the first one is found."""
    account = path.stem.split("_")[1:-1]
    profile = path.with_name("_".join(["MetaData", *account]) + ".sav")
    if not profile.is_file():
        return [], []
    lists = helios(read_bytes(profile))["managers"].get("__CollectibleProxyManager_<2>", {}).get("chalkboard", {})
    out = []
    for group in "01":
        record = lists.get(FOUND + group)
        cursor = Cursor(bytes.fromhex(record["raw_hex"]) if record else b"\0" * 4)
        out.append(list(dict.fromkeys(cursor.fstr() for _ in range(cursor.count(1000)))))
        if cursor.p != len(cursor.b):
            raise ValueError("the list of finds goes on")
    return out


def _numbers(records):
    out = {}
    for name, field in _COUNTS.items():
        value = records.get(SLOT + name, 0)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} is not a number of things")
        out[field] = int(value)
    return out


def _card(path):
    names, facts = table("little_nightmares_2"), Facts()
    word = names["words"]
    records = helios(read_bytes(path))["managers"]["__Manager_<MetaGameProgression>"]["MetaGameProgressionChalkboard"]
    level = records[SLOT + "SaveSlotName"]["text"]
    chapter, progress = names["chapters"].get(level), {"level": level, **_numbers(records)}
    try:
        hats, remains = _collected(path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        hats = remains = []                                                 # the slot is good without the profile
    lies = [thing for row in names["chapters"].values() for thing in row["remains"]]
    progress.update(hats=sum(hat in names["counted"] for hat in hats), remains=len(set(remains).intersection(lies)))
    if chapter and chapter["remains"] and remains:
        progress["here_remains"] = len(set(remains).intersection(chapter["remains"]))
        facts.sfact("here_remains", "eye", select(word["here_remains"]),
                    f"{num(progress['here_remains'])} / {num(len(chapter['remains']))}")
    if remains:
        facts.sfact("remains", "eye", select(word["remains"]), f"{num(progress['remains'])} / {num(len(lies))}")
    if hats:
        facts.counters("hats", f"{select(word['hats'])} · {num(progress['hats'])}/{num(len(names['counted']))}",
                       [(hat, select(names["hats"].get(hat) or word["hats"]), 1, 1) for hat in hats], source="hats", numbers=False)
    if held := progress["hand_held"]:
        facts.sfact("hand_held", "heart", select(word["hand_held"]), f"{held // 60}:{held % 60:02d}")
    for field, icon in (("deaths", "skull"), ("kills_total", "sword")):
        if progress[field]:
            facts.sfact(field, icon, None, num(progress[field]))
    if progress["broken"]:
        facts.sfact("broken", "puzzle", select(word["broken"]), num(progress["broken"]))
    if progress["play_seconds"] >= 60:
        facts.sfact("save_time", "clock", None, dur(progress["play_seconds"]), source="play_seconds")
    name = select(chapter["name"]) if chapter else None
    return finish({"place": name, "chapter": name, "objective": None, "progress": progress, "facts": facts.items,
                   "fact_sources": facts.sources, "unproven": [],
                   "proven": (["place", "chapter"] if chapter else []) + [key for key in progress if key != "level"],
                   "nonmonotonic": {key: why for key, why in _NONMONOTONIC.items() if key in progress}}, path,
                  extra=("kills_total", "broken", "save_time"))


def _read_one(path_or_dir=None):
    path = find(path_or_dir)
    if path is None or not path.is_file():
        return empty("little_nightmares_2: no save found")
    try:
        return _card(path)
    except (OSError, ValueError, UnicodeError, IndexError, KeyError, TypeError, AttributeError, OverflowError):
        return empty("little_nightmares_2: unreadable save")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
