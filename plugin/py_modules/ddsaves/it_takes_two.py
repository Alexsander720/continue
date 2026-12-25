"""It Takes Two (1426210): the chapter, the minigames found in it and in the whole game, who won more of them.

Source: SaveData.Nuts, one JSON object of names and texts. LastSaveChapter is the row of the game's own list of chapters
where the last checkpoint was reached, Minigame.<id> says that a minigame is unlocked, MinigameCounter.<id>_MayWinsData and
_CodyWinsData count the wins of the two players. Which minigame belongs to which chapter, and what the game calls them,
comes from its files: games/it_takes_two/tables.py. A profile without a checkpoint holds only settings and shows nothing.
"""
import json
import os
from pathlib import Path

from ddsaves._card import Facts, empty, finish
from ddsaves._common import is_unsafe_path, labels, listing, newest, num, proton_user, read_text, select, table

APPID = 1426210
SAVE = "SaveData.Nuts"
PLAYERS = ("may", "cody")
_ONE_CHAPTER = {"here_minigames": "belongs to one chapter", "here_left": "belongs to one chapter"}


def find(path_or_dir=None):
    if path_or_dir is None:
        roots = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
        roots += [user / "AppData/Local" for user in proton_user(APPID)]
        return newest(root / "ItTakesTwo" / SAVE for root in roots)
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    return path if path.is_file() else newest(path.rglob(SAVE)) if path.is_dir() else None


def _wins(save, player):
    """All minigames together; the save writes every number as text."""
    end = f"_{player.capitalize()}WinsData"
    return sum(int(value) for key, value in save.items() if key.startswith("MinigameCounter.") and key.endswith(end))


def _card(save, path):
    names = table("it_takes_two")
    where = names["places"].get(str(save.get("LastSaveChapter")))
    if where is None:
        return empty("it_takes_two: no checkpoint yet")
    words, common, facts = names["words"], labels()["labels"], Facts()
    found = [key for key in names["minigames"] if str(save.get(f"Minigame.{key}")).lower() == "true"]
    here = [key for key, game in names["minigames"].items() if game["chapter"] == where["chapter"]]
    left = [key for key in here if key not in found]
    progress = {"chapter_num": where["chapter"], "here_minigames": len(here) - len(left), "minigames": len(found), "here_left": left,
                **{f"{player}_wins": _wins(save, player) for player in PLAYERS}}
    facts.sfact("chapter", "flag", None, f"{num(where['chapter'])} / {num(len(names['chapters']))}", source="chapter_num")
    if here:
        facts.sfact("here_minigames", "gamepad", select(words["here"]), f"{num(progress['here_minigames'])} / {num(len(here))}")
    facts.sfact("minigames", "gamepad", select(common["minigames"]), f"{num(len(found))} / {num(len(names['minigames']))}")
    if any(progress[f"{player}_wins"] for player in PLAYERS):
        facts.counters("wins", select(words["wins"]),
                       [(f"{player}_wins", select(words[player]), progress[f"{player}_wins"]) for player in PLAYERS])
    if left:
        facts.sfact("here_left", "gamepad", select(words["left"]), listing(select(names["minigames"][key]["name"]) for key in left))
    return finish({"place": select(where["name"]), "chapter": select(names["chapters"][where["chapter"] - 1]), "objective": None,
                   "progress": progress, "facts": facts.items, "fact_sources": facts.sources, "unproven": [],
                   "proven": ["place", "chapter", *progress], "nonmonotonic": _ONE_CHAPTER}, path, extra=("here_left",))


def read(path_or_dir=None):
    path = find(path_or_dir)
    if path is None or not path.is_file():
        return empty("it_takes_two: no save found")
    try:
        save = json.loads(read_text(path, encoding="utf-8-sig"))
        return _card(save, path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return empty("it_takes_two: unreadable save")
