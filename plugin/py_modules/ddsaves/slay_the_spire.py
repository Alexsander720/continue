"""Slay the Spire (646570): the run in the Spire, else how the last one ended, and what the profile has reached.

saves/<slot_>HERO.autosave exists only while a run is on. preferences/<slot_>STS… is the profile, runs/<slot_>HERO/ is the
run history of the game. All of them are JSON; the first two may be mixed with the letters "key" and written as Base64.
What the fields mean and where the totals come from: games/slay_the_spire/proof.md.
"""
from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path
import re

from ddsaves._card import Facts
from ddsaves._common import deck_home, empty, finish, game_dirs, newest, num, percent, proton_user, read_bytes, select, table

APPID = 646570
NATIVE_DIRS = (".config/SlayTheSpire",)
HEROES = {"IRONCLAD": "Vagabond", "THE_SILENT": "TheSilent", "DEFECT": "Defect", "WATCHER": "Watcher"}   # name in STSData…
TOP_ASCENSION = 20
KEYS = ("has_ruby_key", "has_emerald_key", "has_sapphire_key")
# The class of the room in the save and the picture of its symbol on the map.
ROOMS = {"MonsterRoom": "enemy", "MonsterRoomElite": "elite", "EventRoom": "event", "MonsterRoomBoss": "boss",
         "TreasureRoom": "treasure", "TreasureRoomBoss": "treasure", "RestRoom": "rest", "ShopRoom": "merchant"}
_BROKEN = (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError)
_AUTOSAVE = re.compile(r"(?:([12])_)?(IRONCLAD|THE_SILENT|DEFECT|WATCHER)\.autosave(?:\.backUp)?\Z")
_PROFILE = re.compile(r"(?:([12])_)?STSData(?:Vagabond|TheSilent|Defect|Watcher)\Z")
_ONE_RUN = "belongs to one run, the next run starts over"


def decode(path) -> dict:
    raw = read_bytes(Path(path)).strip()
    if not raw.startswith(b"{"):
        raw = base64.b64decode(raw, validate=True)
        raw = bytes(byte ^ b"key"[i % 3] for i, byte in enumerate(raw))
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("not a JSON object")
    return value


def _load(path) -> dict:
    """A file the card can do without: missing or broken means empty."""
    try:
        return decode(path)
    except _BROKEN:
        return {}


def integer(value):
    """The profile keeps numbers as text."""
    try:
        return int(value) if isinstance(value, (int, str)) and not isinstance(value, bool) else None
    except ValueError:
        return None


def _paths(folder):
    folder = Path(folder)
    root = folder.parent if folder.name in ("saves", "preferences") else folder
    return tuple(root / name if (root / name).is_dir() else root for name in ("saves", "preferences"))


def _markers(root):
    """The files that say when and in which slot the game was last played."""
    saves, prefs = _paths(root)
    return [p for p in saves.glob("*.autosave") if _AUTOSAVE.match(p.name)] + [
        p for p in prefs.glob("*STSData*") if _PROFILE.match(p.name)]


def find(path_or_dir=None):
    if path_or_dir is not None:
        path = Path(path_or_dir)
        return path if path.exists() else None
    home = deck_home()
    roots = [Path(os.environ.get("USERPROFILE", str(Path.home()))) / "AppData/LocalLow/MegaCrit/SlayTheSpire",
             *game_dirs("SlayTheSpire"),
             *(home / sub for sub in NATIVE_DIRS),
             home / "Library/Application Support/SlayTheSpire"]
    roots += [p / "AppData/LocalLow/MegaCrit/SlayTheSpire" for p in proton_user(APPID)]
    found = []
    for root in roots:
        try:
            marker = newest(_markers(root)) if root.is_dir() else None
            if marker:
                found.append((marker.stat().st_mtime, root))
        except OSError:
            continue
    return max(found, key=lambda x: x[0])[1] if found else None


def _slot(root, prefs) -> str:
    """The prefix of the profile the game opens with: nothing, "1_" or "2_"."""
    number = integer(_load(prefs / "STSSaveSlots").get("DEFAULT_SLOT"))
    if number not in (0, 1, 2):
        marker = newest(_markers(root))
        number = int(next(iter(re.findall(r"\A([12])_", marker.name)), 0)) if marker else 0
    return f"{number}_" if number else ""


def _current(files):
    """(file, content, hero) of the newest run; the save has its own clock, the date of the file is the download's."""
    best = None
    for file in files:
        match = _AUTOSAVE.match(file.name)
        save = _load(file) if match else {}
        if not isinstance(save.get("level_name"), str):
            continue
        try:
            when = integer(save.get("save_date")) or int(file.stat().st_mtime * 1000)
        except OSError:
            continue
        if best is None or when > best[0]:
            best = when, file, save, match[2]
    return best[1:] if best else None


def _last(root, slot):
    """(file, content, hero) of the last finished run. Its file is named after the second it ended, a daily run after the day."""
    best = None
    for hero in HEROES:
        try:
            files = [p for p in (root / "runs" / (slot + hero)).glob("*.run") if re.fullmatch(r"[0-9]{5,11}", p.stem)]
        except OSError:
            continue
        for file in files:
            when = int(file.stem) * (86400 if len(file.stem) == 5 else 1)
            if best is None or when > best[0]:
                best = when, file, hero
    run = _load(best[1]) if best else {}
    return (best[1], run, best[2]) if run else None


def _run(save, hero, names, progress, F):
    """The run that waits behind "Continue": act, hero, floor, boss; the room and the numbers of the top panel."""
    word = names["word"]
    place = select(names["act"].get(save["level_name"]))
    floor = integer(save.get("floor_num"))
    kind = "daily" if save.get("is_daily") is True else "custom" if save.get("is_trial") is True else None
    chapter = " - ".join([select(names["hero"][hero]), *([select(word[kind])] if kind else []),
                          *([select(word["floor"]).format(floor)] if floor is not None and floor > 0 else [])])
    room = str(save.get("current_room")).rpartition(".")[2]
    beaten = room in ("TreasureRoomBoss", "VictoryRoom", "TrueVictoryRoom") or (
        room == "MonsterRoomBoss" and save.get("post_combat") is True)
    boss = save.get("boss")
    fight = select(names["fight"].get(boss)) if isinstance(boss, str) and not beaten else None
    objective = f"{select(word['boss'])}: {fight}" if fight else None
    progress.update(floor=floor, act=integer(save.get("act_num")), hero=hero, boss=boss if fight else None)

    if room in ROOMS:
        progress["room"] = room
        F.sfact("room", "map", select(word["room"]), select(names["room"][room]), picture=ROOMS[room])
    health, most = integer(save.get("current_health")), integer(save.get("max_health"))
    if health is not None and most:
        progress.update(hit_points=health, hit_points_total=most)
        F.sfact("hit_points", "heart", select(word["hit_points"]), f"{health} / {most}")
    gold = integer(save.get("gold"))
    if gold is not None:
        progress["gold"] = gold
        F.sfact("gold", "coins", None, num(gold))
    level = integer(save.get("ascension_level"))
    if level and save.get("is_ascension_mode", True) is True:
        progress["ascension"] = level
        F.sfact("ascension", "star", None, level)
    if save.get("is_final_act_on") is True:
        progress.update(keys=sum(save.get(key) is True for key in KEYS), keys_total=len(KEYS))
        F.sfact("keys", "key", select(word["keys"]), f"{progress['keys']} / {len(KEYS)}")
    return place, chapter, objective


def _ending(run, hero, names, progress):
    """The line of the run history: "Slain on Floor 23 by Slavers"."""
    floor, killer = integer(run.get("floor_reached")), run.get("killed_by")
    killer = select(names["fight"].get(killer)) if isinstance(killer, str) else None
    if run.get("victory") is True:
        text = select(names["result"]["victory"])
    elif floor and killer:
        text = select(names["result"]["slain"]).format(floor, killer)
    elif floor and run.get("killed_by") is None:
        text = select(names["result"]["abandoned"]).format(floor)
    else:
        text = None
    progress.update(last_hero=hero, last_floor=floor)
    return select(names["hero"][hero]), text


def read(path_or_dir=None) -> dict:
    path = find(path_or_dir)
    if path is None:
        return empty("slay_the_spire: save not found")
    try:
        names = table("slay_the_spire")
        single = path if path.is_file() else None
        folder = path.parent if single else path
        root = folder.parent if folder.name in ("saves", "preferences") else folder
        saves, prefs = _paths(root)
        if single and _AUTOSAVE.match(single.name):
            slot = f"{_AUTOSAVE.match(single.name)[1] or ''}_".lstrip("_")
        else:
            slot = _slot(root, prefs)
        running = _current([single] if single else [saves / f"{slot}{hero}.autosave" for hero in HEROES])
        F, progress = Facts(), {}
        place = chapter = objective = source = None
        if running:
            source, save, hero = running
            place, chapter, objective = _run(save, hero, names, progress, F)
        elif single is None:
            last = _last(root, slot)
            if last:
                source, run, hero = last
                place, chapter = _ending(run, hero, names, progress)

        # The profile: victories and the highest open level of every hero, the percentage of the slot, what was seen.
        wins, cells = None, []
        for hero, name in HEROES.items():
            data = _load(prefs / f"{slot}STSData{name}")
            if data:
                source = source or prefs / f"{slot}STSData{name}"
                won, level = integer(data.get("WIN_COUNT")) or 0, integer(data.get("ASCENSION_LEVEL")) or 0
                wins = (wins or 0) + won
                if won and level:   # the level is open from the first victory on
                    key = hero.lower()
                    progress.update({key: min(level, TOP_ASCENSION), key + "_total": TOP_ASCENSION})
                    cells.append((key, select(names["hero"][hero]), progress[key], TOP_ASCENSION))
        if source is None:
            return empty("slay_the_spire: no run and no statistics")
        if wins is not None:
            progress["wins"] = wins
            F.sfact("wins", "trophy", None, num(wins))
        done = _load(prefs / "STSSaveSlots").get(slot + "COMPLETION")
        try:
            done = float(done)
            if not math.isfinite(done):
                raise ValueError("nonfinite completion")
            done = min(max(done, 0.0), 100.0)
        except (TypeError, ValueError, OverflowError):
            done = 0.0
        if done >= 1:
            progress["completion"] = done
            F.sfact("completion", "percent", None, percent(done))
        F.counters("unlocked_ascension", select(names["word"]["unlocked_ascension"]), cells)
        seen = []
        for key, file in (("cards", "STSSeenCards"), ("relics", "STSSeenRelics")):
            found = _load(prefs / (slot + file))
            if found:
                known = names[key]
                progress.update({key: sum(integer(found.get(id)) == 1 for id in known), key + "_total": len(known)})
                seen.append((key, select(names["word"][key]), progress[key], len(known)))
        F.counters("compendium", select(names["word"]["compendium"]), seen)

        progress = {key: value for key, value in progress.items() if value is not None}
        proven = [key for key in progress if not key.endswith("_total")] + [
            key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value]
        return finish({
            "place": place, "chapter": chapter, "objective": objective,
            "progress": {**progress, **({"objective_desc": objective} if objective else {})},
            "facts": F.items, "fact_sources": F.sources, "proven": proven, "unproven": [],
            "nonmonotonic": {key: _ONE_RUN for key in ("floor", "act", "hit_points", "gold", "ascension", "keys", "last_floor")
                             if key in progress}}, source, extra=("wins", "unlocked_ascension", "compendium"))
    except _BROKEN:
        return empty("slay_the_spire: unreadable save")
