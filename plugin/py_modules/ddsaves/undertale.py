"""UNDERTALE (391540): the save point, LV, gold, what is worn and carried, kills.

Source: file0, the save the game writes at a save point; file9 is its copy for the last fight and counts only without file0.
Both are 549 lines in the order of the script gml_Script_scr_save. Line 4 is written from maxen, so the save never says how much
HP is left: loading a game sets it to the maximum. English room and item names come from data.win; Russian room names come
from the Russian fan translation (recorded in data/undertale.json). Nothing in the file proves an ending, and no kills yet do not promise one either.
"""
from collections import Counter
import math
import os
from pathlib import Path

from ddsaves._card import Facts, dur, empty, finish
from ddsaves._common import deck_home, is_unsafe_path, listing, localize, newest, num, proton_user, read_text, table, ui

APPID = 391540
NATIVE_DIRS = (
    ".config/UNDERTALE",
    ".config/UNDERTALE_linux",
    ".config/UNDERTALE_linux_steamver",
    ".local/share/UNDERTALE",
)
SAVES = ("file0", "file9")
CARRIED = [f"item{slot}" for slot in range(8)]
LINES = ["name", "lv", "max_hp", "max_en", "attack", "weapon_strength", "defense", "armor_defense", "sp", "exp", "gold", "kills",
         *(field for slot in range(8) for field in (f"item{slot}", f"phone{slot}")), "weapon", "armor",
         *(f"flag{flag}" for flag in range(512)), "plot", "menu0", "menu1", "menu2", "song", "room", "frames"]
FRAMES_PER_SECOND = 30


def default_dirs():
    roots = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
    roots += [user / "AppData/Local" for user in proton_user(APPID)]
    return [root / "UNDERTALE" for root in roots] + [deck_home() / folder for folder in NATIVE_DIRS]


def find(path_or_dir=None):
    if path_or_dir is None:
        found = [[folder / name for folder in default_dirs()] for name in SAVES]
    else:
        path = Path(path_or_dir)
        if is_unsafe_path(path):
            return None
        if path.is_file():
            return path if path.name in SAVES else None
        found = [path.rglob(name) for name in SAVES] if path.is_dir() else []
    return next((save for paths in found if (save := newest(paths))), None)


def _card(lines, path):
    if len(lines) != len(LINES):
        raise ValueError(f"{len(lines)} lines instead of {len(LINES)}")
    save = {field: float(line) for field, line in zip(LINES[1:], lines[1:])}
    if not all(map(math.isfinite, save.values())):
        raise ValueError("a value that is not a number")
    if any(save[field] < minimum for field, minimum in
           (("lv", 1), ("max_hp", 1), ("exp", 0), ("gold", 0), ("kills", 0), ("frames", 0))):
        raise ValueError("a value below its minimum")
    whole = ["lv", "max_hp", "exp", "gold", "kills", "weapon", "armor", "room", *CARRIED]
    if not all(save[field].is_integer() for field in whole):
        raise ValueError("a part of a whole thing")
    save.update({field: int(save[field]) for field in whole})
    names, facts = localize(table("undertale")), Facts()
    place = names["rooms"].get(str(save["room"]))
    carried = [thing for slot in CARRIED if (thing := names["items"].get(str(save[slot])))]
    progress = {**{field: save[field] for field in whole[:8]}, "items": carried, "play_seconds": save["frames"] / FRAMES_PER_SECOND}
    if not 0 <= progress["play_seconds"] <= 0x7fffffff:
        progress.pop("play_seconds")
    facts.sfact("lv", "level", None, num(save["lv"]))
    facts.sfact("max_hp", "heart", None, num(save["max_hp"]))
    facts.sfact("g", "coins", None, num(save["gold"]), source="gold")
    for field, icon, source in (("weapons", "sword", "weapon"), ("armor", "shield", "armor")):
        if worn := names["items"].get(str(save[source])):
            facts.sfact(field, icon, None, worn, source=source)
    if carried:
        facts.sfact("items", "bag", ui("in_pocket", n=len(carried)), listing(name if count == 1 else f"{name} ×{count}" for name, count in Counter(carried).items()))
    if save["kills"]:
        facts.sfact("kills", "skull", None, num(save["kills"]))
    if progress.get("play_seconds", 0) >= 60:
        facts.sfact("save_time", "clock", None, dur(progress["play_seconds"]), source="play_seconds")
    return finish({"place": place, "chapter": None, "objective": None, "progress": progress, "facts": facts.items,
                   "fact_sources": facts.sources, "unproven": [], "proven": (["place"] if place else []) + list(progress)}, path,
                  extra=("max_hp", "items", "save_time"))


def read(path_or_dir=None):
    path = find(path_or_dir)
    if path is None or not path.is_file():
        return empty("undertale: no save found")
    try:
        return _card(read_text(path, encoding="utf-8-sig").splitlines(), path)
    except (OSError, ValueError, OverflowError):
        return empty("undertale: unreadable save")
