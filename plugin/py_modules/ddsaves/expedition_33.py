"""Clair Obscur: Expedition 33: the last rest point, the act and the task of the story, what is found on the Continent.

A slot is EXPEDITION_<number>.sav, a plain GVAS file. The story is the quest Main_GoldenPath: its steps go one after another,
and an act begins when the step before it is done. The words and the totals: games/expedition_33/tables.py.
"""
import os
import re
from pathlib import Path

from ddsaves import gvas
from ddsaves._common import (
    dur, empty, finish, is_unsafe_path, labels, num, proton_user, ranked_saves, read_candidates,
    save_candidates, select, table, ui,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 1903340
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 4096
FOLDER = "Sandfall/Saved/SaveGames"
SLOT = re.compile(r"EXPEDITION_\d{1,3}(?:_\d{1,4}){0,6}\.sav", re.I)     # the copies the game makes have the date in the name
FIELDS = {"MapToLoad", "LastUsedSavePoint", "QuestStatuses", "CharactersCollection", "CurrentParty", "InventoryItems",
          "Relationship_Level", "ExplorationProgression", "Gold", "TimePlayed", "FinishedGameCount"}
STORY, EPILOGUE = "Main_GoldenPath", "MainPath_Epîlogue"
COUNTERS = ("journals", "records", "gestrals", "nevrons", "beach", "feet")
SPAWN = "Level.SpawnPoint."


def _folders():
    roots = [os.environ["LOCALAPPDATA"]] if os.environ.get("LOCALAPPDATA") else []
    for root in (*roots, *(user / "AppData/Local" for user in proton_user(APPID))):
        folder = Path(root) / FOLDER
        if not is_unsafe_path(folder) and folder.is_dir():
            yield folder
            yield from (item for item in folder.iterdir() if item.is_dir())     # one folder for every player


def _candidates(path_or_dir=None):
    folders = _folders()
    if path_or_dir is not None:
        path = Path(os.path.abspath(path_or_dir))
        if ".." in Path(path_or_dir).parts or is_unsafe_path(path):
            return None
        if path.is_file():
            return path if SLOT.fullmatch(path.name) else None
        folders = (path,)
    found = []
    for folder in folders:
        if is_unsafe_path(folder) or not folder.is_dir():
            continue
        for count, item in enumerate(folder.iterdir()):
            if count > MAX_FILES:
                raise SaveFormatError("too many files")
            if SLOT.fullmatch(item.name) and not is_unsafe_path(item) and item.is_file():
                found.append(item)
    return ranked_saves(found)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _amount(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 2_000_000_000:
        raise SaveFormatError("not an amount")
    return value


def _place(names, save):
    """The map with the rest point where the journey goes on; the last one used may still be on the map before."""
    level, points = names["levels"].get(save.get("MapToLoad"), (None, {}))
    last = save.get("LastUsedSavePoint") or {}
    point = None
    if level and last.get("LevelAssetName") == save["MapToLoad"]:
        point = points.get(last["SpawnPointTag"]["TagName"].removeprefix(SPAWN))
    return " - ".join(dict.fromkeys(select(name) for name in (level, point) if name)) or None     # a station may bear one name twice


def _story(names, quests):
    """(steps done, the title of the act, the task). An older step may stay started for ever: only one after the last done counts."""
    status, steps = names["status"], dict(quests.get(STORY, {}).get("ObjectivesStatus") or ())
    if set(steps) != {step for step, _, _ in names["objectives"]}:
        raise SaveFormatError("other steps of the story")
    done, act, task = 0, 0, None
    for number, (step, text, next_act) in enumerate(names["objectives"], 1):
        if steps[step] == status["Completed"]:
            done, act, task = number, next_act, None
        elif steps[step] == status["Started"]:
            task = text
    if act < len(names["acts"]):
        begun = done or status["Started"] in steps.values()
        return done, select(names["acts"][act]) if begun else None, select(task)
    ends = dict(quests.get(EPILOGUE, {}).get("ObjectivesStatus") or ())
    ending = next((select(title) for end, title in names["endings"].items() if ends.get(end) == status["Completed"]), None)
    return done, ": ".join(filter(None, (select(names["epilogue"]), ending))), select(task)


def _party(names, save):
    """[(who, name, level)], those who walk with the player first. The one who has left the party for good is left out."""
    rows = {}
    for key, person in save.get("CharactersCollection") or ():
        who = person.get("CharacterHardcodedName") or key
        if who in names["characters"] and not person.get("IsExcluded"):
            rows[who] = _amount(person["CurrentLevel"])
    now = [row["CharacterHardcodedName"] for row in save.get("CurrentParty") or ()]
    order = [who for who in now if who in rows] + [who for who in rows if who not in now]
    return [(who.lower(), select(names["characters"][who]), rows[who]) for who in order]


def _done(names, save, quests, bag):
    """{counter: (done, all there are)}, counted the way the game's own achievements do it."""
    counters = names["counters"]
    skills = next((person.get("UnlockedSkills") or () for key, person in save.get("CharactersCollection") or () if key == "Monoco"), ())
    found = {key: sum(bag.get(item, 0) > 0 for item in counters[key]["items"]) for key in ("journals", "records")}
    found["gestrals"] = bag.get(counters["gestrals"]["item"], 0)
    over, tasks = counters["nevrons"]["over"], counters["nevrons"]["quests"]
    found["nevrons"] = sum(quests.get(quest, {}).get("QuestStatus") in over for quest in tasks)
    found["beach"] = sum(any(bag.get(prize, 0) > 0 for prize in ways) for ways in counters["beach"]["prizes"])
    found["feet"] = len(set(skills))
    return {key: (min(found[key], counters[key]["total"]), counters[key]["total"]) for key in COUNTERS}


def _card(save, path):
    names, F = table("expedition_33"), Facts()
    word, quests = names["word"], dict(save.get("QuestStatuses") or ())
    bag = {item: _amount(amount) for item, amount in save.get("InventoryItems") or ()}
    place, (steps, chapter, objective) = _place(names, save), _story(names, quests)
    party, done = _party(names, save), _done(names, save, quests, bag)
    closeness = dict(save.get("Relationship_Level") or ())
    friends = [(who, _amount(closeness.get(key, 0)), total) for key, (who, total) in names["friends"].items()]
    abilities, esquie = names["esquie"], next(level for who, level, _ in friends if who == "Esquie")
    learnt = set((save.get("ExplorationProgression") or {}).get("WorldMapCapacities") or ())
    skills = [(key, select(word[key]), int(esquie >= rule if isinstance(rule, int) else rule in learnt), 1)
              for key, rule in abilities.items()]
    progress = {"story": steps, "levels": sum(level for *_, level in party), "friends": sum(level for _, level, _ in friends),
                "esquie": sum(row[2] for row in skills), "chroma": _amount(save.get("Gold", 0)),
                **{key: sum(bag.get(item, 0) > 0 for item in items) for key, items in names["owned"].items()}}

    if party:
        F.counters("levels", select(word["level"]), party, source="levels")
    total = len(names["objectives"])
    F.sfact("story", "scroll", None, ui("story_over") if steps == total else ui("story_stage", n=min(steps + 1, total), total=total))
    F.counters("collections", select(labels()["labels"]["collections"]), [(key, select(word[key]), *done[key]) for key in COUNTERS if done[key][0]])
    F.counters("friends", select(word["friends"]), [(f"{who.lower()}_friend", select(names["characters"].get(who) or word["esquie"]), level, most)
                                                    for who, level, most in friends if level], source="friends")
    if progress["esquie"]:
        F.counters("esquie", select(word["esquie"]), skills, source="esquie", numbers=False)
    F.sfact("chroma", "gem", select(word["chroma"]), num(progress["chroma"]))
    for key, icon in (("pictos", "puzzle"), ("weapons", "sword")):
        F.sfact(key, icon, select(word[key]), num(progress[key]))
    if save.get("FinishedGameCount"):
        progress["new_game"] = _amount(save["FinishedGameCount"])
        F.sfact("new_game", "trend", select(word["new_game"]), num(progress["new_game"]))
    seconds = save.get("TimePlayed")
    if isinstance(seconds, (int, float)) and 60 <= seconds < 1e8:
        progress["play_time"] = seconds
        F.sfact("play_time", "clock", None, dur(seconds))
    progress.update({key: count for key, (count, _) in done.items()})
    proven = [*progress, *(key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value)]
    progress.update({key + "_total": total for key, (_, total) in done.items()})
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": place, "chapter": chapter, "objective": objective, "progress": progress, "facts": F.items,
                   "proven": proven, "unproven": [], "fact_sources": F.sources,
                   "nonmonotonic": {"chroma": "spent on weapons and Lumina", "levels": "one of the party leaves the story"}}, path,
                  extra=("chroma", "pictos", "weapons", "friends", "esquie"))


def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("expedition_33: save not found")
        save = gvas.unwrap(gvas.read(bounded_read_bytes(path, max_bytes=MAX_BYTES), only=FIELDS)["props"])
        return _card(save, path)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, SaveFormatError):
        return empty("expedition_33: the save could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
