"""Hollow Knight (367520): the zone, the Shade that waits there, and what is found in Hallownest out of all there is.

user<slot>.dat is the class SaveGameData of the game as JSON, packed the way the game packs it: one string of .NET with AES and
base64. The categories and totals are the ones PlayerData.CountGameCompletion adds up to 112 %: games/hollow_knight/proof.md.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

from ddsaves import _aes
from ddsaves._common import (
    deck_home, dotnet_b64_string, dur, empty, finish, is_unsafe_path as _unsafe, num, percent, proton_user,
    ranked_saves, read_bytes, read_candidates, save_candidates, select, table,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError

APPID = 367520
WINDOWS_DIR = "AppData/LocalLow/Team Cherry/Hollow Knight"
NATIVE_DIRS = (".config/unity3d/Team Cherry/Hollow Knight",)
KEY = b"UKu52ePUBwetZ9wNX88o54dnfKRu0T1l"
SLOT = re.compile(r"user[1-4]\.dat")
STEEL_SOUL, STEEL_SOUL_LOST = 1, 2      # PlayerData.permadeathMode
FOUND = ("dreamers", "bosses", "warrior_dreams", "charms", "grubs", "journal", "trials", "pantheons")
POWERS = ("abilities", "spells", "nail_arts", "essence")
_BROKEN = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError)


def _candidates(path_or_dir=None):
    if path_or_dir is not None:
        path = Path(path_or_dir)
        if _unsafe(path):
            return None
        if path.is_file():
            return path
        folders = [path]
    else:
        folders = [Path(os.environ["USERPROFILE"]) / WINDOWS_DIR] if os.environ.get("USERPROFILE") else []
        folders += [user / WINDOWS_DIR for user in proton_user(APPID)] + [deck_home() / name for name in NATIVE_DIRS]
    saves = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, path in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if SLOT.fullmatch(path.name) and not _unsafe(path) and path.is_file():
                saves.append(path)
    return ranked_saves(saves)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def decrypt(raw):
    return json.loads(_aes.unpad(_aes.ecb_decrypt(KEY, dotnet_b64_string(raw))))


def _count(player, field, top=10 ** 9):
    value = player.get(field, 0)
    if type(value) is not int or not 0 <= value <= top:
        raise SaveFormatError(field)
    return value


def _number(player, field):
    value = player.get(field, 0)
    if type(value) not in (int, float) or not 0 <= value < 10 ** 9:     # NaN fails too
        raise SaveFormatError(field)
    return value


def _shade(player, names):
    """After a death the Shade stays in its zone with all the Geo until it is beaten. That is a goal the game itself sets:
    SceneManager puts the Shade into `shadeScene` for as long as `soulLimited` is on."""
    if player.get("soulLimited") is not True or player.get("shadeScene") in (None, "", "None"):
        return None
    zone = select(names["zones"].get(player.get("shadeMapZone")))
    if not zone:
        return None
    geo = _count(player, "geoPool")
    return select(names["word"]["shade" if geo else "shade_without_geo"]).format(zone=zone, geo=num(geo))


def _found(player, names):
    """{category: (found, all there is)}, as the game counts them."""
    total = names["total"]
    counts = {kind: (sum(player.get(flag) is True for flag in flags), len(flags)) for kind, flags in names["flags"].items()
              if kind != "pantheons"}
    doors = [player.get(door) for door in names["flags"]["pantheons"]]
    counts["pantheons"] = (sum(isinstance(door, dict) and door.get("completed") is True for door in doors), len(doors))
    counts["charms"] = (_count(player, "charmsOwned", total["charms"]), total["charms"])
    counts["grubs"] = (_count(player, "grubsCollected", total["grubs"]), total["grubs"])
    counts["spells"] = (sum(_count(player, spell, 2) for spell in names["spells"]), total["spells"])
    essence = _count(player, "dreamOrbs") if player.get("hasDreamNail") is True else 0
    counts["essence"] = (min(essence, total["essence"]), total["essence"])      # more than the Seer asks for is of no use
    pages, all_pages = (_count(player, field, 1000) for field in ("journalEntriesCompleted", "journalEntriesTotal"))
    counts["journal"] = (min(pages, all_pages) if player.get("hasJournal") is True else 0, all_pages)
    return counts


def _card(player, path):
    names = table("hollow_knight")
    word, total = names["word"], names["total"]
    order, zone = names["zone_order"], _count(player, "mapZone")
    place = select(names["zones"].get(order[zone])) if zone < len(order) else None
    godseeker = player.get("bossRushMode") is True      # everything is given there from the start: only the Pantheons count
    mode = 0 if godseeker else _count(player, "permadeathMode", 2)
    chapter = select(word[{STEEL_SOUL: "steel_soul", STEEL_SOUL_LOST: "fallen"}[mode]]) if mode else None
    objective = None if mode == STEEL_SOUL_LOST or godseeker else _shade(player, names)
    play = round(_number(player, "playTime"), 1)
    facts, progress = Facts(), {}

    def show(field, icon, label, value, text, shown=True):
        progress[field] = value
        if shown:
            facts.sfact(field, icon, label, text)
    if not godseeker:
        done = _number(player, "completionPercentage")
        masks, vessels = _count(player, "maxHealthBase", total["masks"]), _count(player, "MPReserveMax", 33 * total["soul_vessels"]) // 33
        nail, geo = select(names["nails"][_count(player, "nailSmithUpgrades", total["nail"])]), _count(player, "geo")
        show("completion", "pie", None, done, percent(done), done > 0)
        show("masks", "mask", None, masks, f"{masks}/{total['masks']}", masks > 0)
        show("soul_vessels", "orb", select(word["soul_vessels"]), vessels, f"{vessels}/{total['soul_vessels']}", vessels > 0)
        show("nail", "sword", None, nail, nail)
        show("geo", "gem", None, geo, num(geo))
    show("play_time", "clock", None, play, dur(play), play >= 60)
    counts = _found(player, names)
    for id, kinds in (("hallownest", ("pantheons",) if godseeker else FOUND), ("powers", () if godseeker else POWERS)):
        progress.update({kind: counts[kind][0] for kind in kinds})
        facts.counters(id, select(word[id]), [(kind, select(word[kind]), *counts[kind]) for kind in kinds if counts[kind][0]])
    proven = [key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value] + list(progress)
    progress.update({f"{kind}_total": total for kind, (_, total) in counts.items() if kind in progress})
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": place, "chapter": chapter, "objective": objective, "play_seconds": play, "progress": progress,
                   "facts": facts.items, "fact_sources": facts.sources, "proven": proven, "unproven": []}, path,
                  extra=("masks", "soul_vessels", "powers"))


def _read_one(path_or_dir=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("Hollow Knight save (user*.dat) not found")
        return _card(decrypt(read_bytes(path))["playerData"], path)
    except _BROKEN:
        return empty("user*.dat could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
