"""Stardew Valley (413150): the day on the farm, the newest quest of the journal, the skills and the collections.

Saves/<farm>_<number>/SaveGameInfo is the class Farmer of the game written as XML; the list of saves in the game is made of
these files. What each part means, what the game itself counts and where the totals come from: games/stardew_valley/proof.md.
The names of the player, the farm and the animals never leave this file.
"""
from __future__ import annotations

import os
from pathlib import Path

from ddsaves._common import (
    empty, finish, is_unsafe_path as _unsafe, native_save_dir, num, play_seconds, proton_user, ranked_saves,
    read_candidates, save_candidates, select, table,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError, bounded_read_bytes
from ddsaves._xml import parse

APPID = 413150
MAX_BYTES = 16 * 1024 * 1024
NATIVE_DIRS = ("$XDG_CONFIG_HOME/StardewValley/Saves",)
FILE = "SaveGameInfo"
SKILLS = ("farming", "mining", "foraging", "fishing", "combat")
SKILL_TOTAL = 10
MINE_TOTAL = 120                    # MineShaft.bottomOfMineLevel; everything below belongs to the Skull Cavern
ROOMS = ("ccPantry", "ccCraftsRoom", "ccFishTank", "ccBoilerRoom", "ccVault", "ccBulletin")
STARDROPS = ("CF_Fair", "CF_Fish", "CF_Mines", "CF_Sewer", "museumComplete", "CF_Spouse", "CF_Statue")
_BROKEN = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError)


def _folders():
    if os.environ.get("APPDATA"):
        yield Path(os.environ["APPDATA"]) / "StardewValley/Saves"
    for home in proton_user(APPID):
        yield home / "AppData/Roaming/StardewValley/Saves"
    yield native_save_dir(NATIVE_DIRS[0])


def _candidates(path_or_dir=None):
    folders = _folders()
    if path_or_dir is not None:
        path = Path(path_or_dir)
        if _unsafe(path):
            return None
        if path.is_file():
            return path
        if (path / FILE).is_file():
            return None if _unsafe(path / FILE) else path / FILE
        folders = (path,)
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, farm in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            path = farm / FILE
            if not _unsafe(farm) and not _unsafe(path) and path.is_file():
                candidates.append(path)
    return ranked_saves(candidates)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _date(farmer, seasons, word):
    """The date in the list of saves, the rule of Utility.getDateStringFor: the day after the last one opens the next season."""
    if not farmer.child("yearForSaveGame").text.strip():
        return None
    day, season, year = (farmer.number(name) for name in ("dayOfMonthForSaveGame", "seasonForSaveGame", "yearForSaveGame"))
    if not day:
        day, season = 28, season - 1
    elif day > 28:
        day, season = day - 28, season + 1
    year, season = year + season // 4, season % 4
    if day > 28 or year < 0:
        raise SaveFormatError("not a date")
    return select(word["date"]).format(day, select(seasons[season]), year) if year else select(word["first_night"])


def _journal(farmer, names):
    """(title, objective) of the newest quest of the story. The journal shows the last one first.

    Jobs from the board by the shop have no number and are left out, as well as quests that only wait for their reward.
    """
    word = names["word"]
    for quest in reversed(farmer.child("questLog").all("Quest")):
        known = names["quests"].get(quest.child("id").text.strip())
        if not known or "true" in (quest.child("completed").text, quest.child("destroy").text):
            continue
        objective = select(known["objective"])
        met, slain, goal = quest.number("total"), quest.number("numberKilled"), quest.number("numberToKill")
        if met:
            objective = select(word["greeted"]).format(met - len(quest.child("whoToGreet").children), met)
        elif 0 < slain < goal:
            monster = names["monsters"][quest.child("monsterName").text]
            objective = select(word["slain"]).format(slain, goal, select(monster))
        elif quest.child("itemFound").text == "true":
            person = names["people"][quest.child("npcName").text]
            objective = select(word["return_to"]).format(select(person))
        return select(known["title"]), objective
    return None, None


def _found(farmer, name):
    """{number of the thing: its element}. Since version 1.6 some numbers have the kind of the thing before them: (O)145."""
    found = {}
    for item in farmer.child(name).all("item"):
        key = "".join(part.text for part in item.child("key").children)
        found[key[3:] if key.startswith("(O)") else key] = item.child("value")
    return found


def _collections(farmer, lists, letters):
    known, cooked = _found(farmer, "cookingRecipes"), _found(farmer, "recipesCooked")
    made, friends = _found(farmer, "craftingRecipes"), _found(farmer, "friendshipData")
    # Before version 1.3: friendships, a list of numbers that begins with the points.
    points = {name: value.child("Friendship").number("Points") for name, value in friends.items()} or {
        name: int(value.child("ArrayOfInt").children[0].text) for name, value in _found(farmer, "friendships").items()}
    chests = _found(farmer, "chestConsumedLevels")
    fruits = letters | ({"CF_Mines"} if "100" in chests else set())
    return {
        "shipped": len(set(lists["shipped"]) & set(_found(farmer, "basicShipped"))),
        "fish": len(set(lists["fish"]) & set(_found(farmer, "fishCaught"))),
        "artifacts": len(set(lists["artifacts"]) & set(_found(farmer, "archaeologyFound"))),
        "minerals": len(set(lists["minerals"]) & set(_found(farmer, "mineralsFound"))),
        "cooking": sum(name in known and dish in cooked for name, dish in lists["cooking"].items()),
        "crafting": sum(name in made and made[name].number("int") > 0 for name in lists["crafting"]),
        "friends": sum(points.get(name, 0) >= hearts for name, hearts in lists["friends"].items()),
        "stardrops": len(STARDROPS) if "gotMaxStamina" in letters else len(set(STARDROPS) & fruits),
    }


def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("stardew_valley: save not found")
        farmer = parse(bounded_read_bytes(path, max_bytes=MAX_BYTES), "Farmer")
        names, F = table("stardew_valley"), Facts()
        word, lists = names["word"], names["lists"]
        place = _date(farmer, names["seasons"], word)
        chapter, objective = _journal(farmer, names)
        received = {letter.text for letter in farmer.child("mailReceived").children}
        # Farmer.hasOrWillReceiveMail: a letter that comes tomorrow counts, with or without the mark "no letter".
        letters = received | {letter.text.replace("%&NL&%", "") for box in ("mailbox", "mailForTomorrow")
                              for letter in farmer.child(box).children}
        deepest = farmer.number("deepestMineLevel")
        progress = {
            "gold": farmer.number("money", True), "play_seconds": play_seconds(farmer.number("millisecondsPlayed", True) / 1000),
            "mines": min(deepest, MINE_TOTAL), "mines_total": MINE_TOTAL,
            "skull_cavern": max(deepest - MINE_TOTAL, 0),
            "community_center": len(set(ROOMS) & received), "community_center_total": len(ROOMS),
        }
        F.sfact("gold", "coin", None, num(progress["gold"]))
        if progress["mines"]:
            F.sfact("mines", "level", select(word["mines"]), f"{progress['mines']} / {MINE_TOTAL}")
        if progress["skull_cavern"]:
            F.sfact("skull_cavern", "skull", select(word["skull_cavern"]), num(progress["skull_cavern"]))
        if progress["community_center"] and "JojaMember" not in received:   # otherwise the house became a warehouse
            F.sfact("community_center", "leaf", select(word["community_center"]),
                    f"{progress['community_center']} / {len(ROOMS)}")
        skills = {skill: farmer.number(skill + "Level", True) for skill in SKILLS}
        collections = _collections(farmer, lists, letters)
        totals = {**{key: len(value) for key, value in lists.items()}, "stardrops": len(STARDROPS)}
        F.counters("skills", select(word["skills"]), [(key, select(word[key]), done, SKILL_TOTAL) for key, done in skills.items()])
        F.counters("collections", select(word["collections"]),
                   [(key, select(word[key]), done, totals[key]) for key, done in collections.items()])
        progress.update(skills)
        progress.update(collections)
        progress.update({key + "_total": SKILL_TOTAL for key in skills} | {key + "_total": totals[key] for key in collections})
        if progress["play_seconds"] is not None:
            progress["play_seconds"] = int(progress["play_seconds"])
        proven = [key for key in progress if not key.endswith("_total") and progress[key] is not None]
        proven += [key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value]
        return finish({
            "place": place, "chapter": chapter, "objective": objective,
            "progress": {**progress, **({"objective_desc": objective} if objective else {})},
            "play_seconds": progress["play_seconds"], "facts": F.items, "proven": proven, "unproven": [],
            "fact_sources": F.sources,
            "nonmonotonic": {"gold": "money in the pocket now: it is earned and spent"},
        }, path, extra=("collections",))
    except _BROKEN:
        return empty("stardew_valley: the save could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
