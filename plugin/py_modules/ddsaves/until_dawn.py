"""Until Dawn, the 2024 edition (2172010): the hour before dawn, who is alive, clues, totems and butterfly effects.

Source: SaveGame<n>.sav, a GVAS file. The game writes down the title of the episode, one switch "is dead" for every one
of the eight friends, a list of clues and totems with "Locked" for those not found yet, and the butterfly effects that
already happened. Totals, the line of a clue and the kind of a totem come from the game's own tables:
games/until_dawn/tables.py. A friend is alive in this save only: a later chapter may still change it.
"""
from pathlib import Path

from ddsaves import gvas
from ddsaves._common import (
    documents_dirs, is_unsafe_path, labels, num, proton_user, ranked_saves, read_bytes, read_candidates,
    save_candidates, select, table,
)

from ddsaves._card import Facts, empty, finish

APPID = 2172010
FOUND = {"Unseen", "Seen", "UpdatedUnseen", "UpdatedSeen"}
_ONLY = {"GameSaveVersionData": None, "GlobalStateSaveData": frozenset({"StateBools"}),
         "GameSaveData": frozenset({"TotemTracker", "ClueTracker", "ButterflyTracker"})}
_BY_CHOICE = {key: "a choice can cost a life, and a new game starts with everyone alive"
              for key in ("alive_count", "alive_states")}


def default_files():
    homes = documents_dirs() + [user / "Documents" for user in proton_user(APPID)]
    roots = [home / "My Games/Bates/Saved/SaveGames" for home in homes]
    return [file for root in roots if root.is_dir() for file in root.glob("*/SaveGame[0-9]*.sav")]


def _candidates(path_or_dir=None):
    if path_or_dir is None:
        return ranked_saves(default_files())
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    return path if path.is_file() else ranked_saves(path.rglob("SaveGame[0-9]*.sav")) if path.is_dir() else None


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _found(tracker, known):
    """The found entries of a list, or None when the game says something these tables do not know."""
    found = []
    seen = set()
    for key, status in tracker:
        if key in seen:
            return None
        seen.add(key)
        status = str(status).split("::")[-1]
        if status in FOUND and key in known:
            found.append(key)
        elif status != "Locked":
            return None
    return found


def _friends(switches, friends):
    """{key of the switch: alive}, or None unless there is exactly one clear switch for everyone."""
    states = [(key, value.get("bValue")) for key, value in switches if key in friends and isinstance(value, dict)]
    if len(states) != len(friends) or len(dict(states)) != len(friends) or any(type(dead) is not bool for _, dead in states):
        return None
    return {key: not dict(states)[key] for key in friends}


def _kinds(found, groups, names):
    """One cell for each group with something found in it: the others are not named before they turn up."""
    cells = []
    for key, name in names.items():
        done = sum(groups[item] == key for item in found)
        if done:
            cells.append((key, select(name), done, sum(group == key for group in groups.values())))
    return cells


def _card(props, path):
    game = props.get("GameSaveData") or {}
    if not all(key in game for key in ("TotemTracker", "ClueTracker", "ButterflyTracker")):
        return empty("until_dawn: the file holds no story save")
    names, common, facts = table("until_dawn"), labels()["labels"], Facts()
    title = names["titles"].get((props.get("GameSaveVersionData") or {}).get("ChapterNameKey"))
    title = select(title) if title else None
    progress = {}

    alive = _friends((props.get("GlobalStateSaveData") or {}).get("StateBools") or [], names["characters"])
    if alive is not None:
        progress["alive_states"] = {names["characters"][key]["key"]: lives for key, lives in alive.items()}
        progress["alive_count"] = sum(alive.values())
        facts.sfact("alive_count", "heart", None, f"{num(progress['alive_count'])} / {num(len(alive))}")
        # The card draws a portrait of everyone and dims those who are dead.
        facts.items[-1]["people"] = [{"key": names["characters"][key]["key"], "name": select(names["characters"][key]["name"]), "alive": lives}
                                     for key, lives in alive.items()]
        facts.sources.update({key: "alive_states" for key in progress["alive_states"]})
    rows = []
    for field, icon, tracker, groups, row in (("clues", "book", "ClueTracker", "lines", "clue_lines"),
                                              ("totems", "eye", "TotemTracker", "kinds", "totem_kinds")):
        found = _found(game[tracker], names[field])
        if found is None:
            continue
        progress[field] = len(found)
        facts.sfact(field, icon, None, f"{num(len(found))} / {num(len(names[field]))}")
        rows.append((row, select(common[row]), _kinds(found, names[field], names[groups]), field))
    happened = [key for key, _ in game["ButterflyTracker"]]
    if len(set(happened)) == len(happened) and set(happened) <= set(names["butterflies"]):
        progress["butterflies"] = len(happened)
        facts.sfact("butterflies", "leaf", None, f"{num(len(happened))} / {num(len(names['butterflies']))}")
    for row, label, cells, field in rows:
        facts.counters(row, label, cells, source=field)
    return finish({"place": title, "chapter": title, "objective": None, "progress": progress, "facts": facts.items,
                   "fact_sources": facts.sources, "unproven": [], "nonmonotonic": _BY_CHOICE,
                   "proven": [*(["place", "chapter"] if title else []), *progress]}, path, extra=("clue_lines", "totem_kinds"))


def _read_one(path_or_dir=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("until_dawn: no save found")
        return _card(gvas.unwrap(gvas.read(read_bytes(path), only=_ONLY)["props"]), path)
    except Exception as error:
        return empty(f"until_dawn: the save cannot be read ({type(error).__name__})")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
