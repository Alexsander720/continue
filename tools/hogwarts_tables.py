"""Builds plugin/py_modules/ddsaves/data/hogwarts_legacy.json from an installed Hogwarts Legacy.

    python tools/hogwarts_tables.py "<library>/steamapps/common/Hogwarts Legacy"

The archive pakchunk0-WindowsNoEditor.pak is not encrypted. Two kinds of files are read from it: MAIN-<language>.bin, the
dictionary of the interface, and PhoenixShipData.sqlite, the database of the rules. What is taken:
  words, houses    the names of the sections of the Field Guide and of the four houses
  places           the places a save can name as the current one
  missions, steps  the titles of the quests and, for every step of a quest, the line the game shows as its task
  collections      the things of every page of Collections; what only an edition or one house can have is left out
  map              how many Merlin Trials, hotspots, platforms, balloons and astronomy tables there are

A step with several tasks has no line here: the save does not say which of them is still open. Python standard library and
pyooz; the files of the game are read, never changed.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Pak  # noqa: E402

OUTPUT = ROOT / "plugin/py_modules/ddsaves/data/hogwarts_legacy.json"
ARCHIVE = "Phoenix/Content/Paks/pakchunk0-WindowsNoEditor.pak"
WORDS = "Phoenix/Content/Localization/WIN64/MAIN-{}.bin"
RULES = "Phoenix/Content/SQLiteDB/PhoenixShipData.sqlite"
LANGUAGES = {"en": "enUS", "ru": "ruRU", "de": "deDE", "es": "esES", "pt-br": "ptBR", "zh-cn": "zhCN"}
HOUSES = ("Gryffindor", "Hufflepuff", "Ravenclaw", "Slytherin", "Unaffiliated")
SECTIONS = {"exploration": "Menu_WorldExploration", "collections": "collections_title", "merlin_trials": "Map_SphinxPuzzle",
            "ancient_magic": "Map_AncientMagicHotspots", "platforms": "Map_BroomPlatforms", "balloons": "Balloons",
            "astronomy": "Map_Astronomy", "Exploration": "Category_Explorations", "Enemies": "Category_Enemies",
            "Beasts": "Category_Beasts", "Conjurations": "Category_Conjurations", "Traits": "Category_Traits",
            "WandStyle": "Category_Wandstyle", "Brooms": "Category_Brooms", "Seeds": "Category_Seeds"}
CATEGORIES = [key for key in SECTIONS if key[0].isupper()]
EXPECTED = {"merlin_trials": 95, "ancient_magic": 20, "platforms": 20, "balloons": 32, "astronomy": 15}


def dictionary(data):
    """AVAFDICT 2.0: a count, then an offset and a length for every key and every text, one after the other."""
    if data[:24].decode("utf-16-le") != "AVAFDICT 2.0":
        raise ValueError("this is not a dictionary of the game")
    count, rows, _, start, _ = struct.unpack_from("<5Q", data, 32)
    cells = [struct.unpack_from("<QI", data, rows + 12 * number) for number in range(2 * count)]
    texts = [data[start + place:start + place + length].decode("utf-8") for place, length in cells]
    return dict(zip(texts[::2], texts[1::2]))


def plain(text):
    """The task without the picture of the map and without its counter "({0}/{1})"; {Protego} is the name of a spell."""
    text = re.sub(r"<[^>]*>|\s*[(（]\{0\}\s*/\s*\{1\}[)）]|:?\s*\{0\}\s*/\s*\{1\}", "", text)
    return " ".join(re.sub(r"\{([A-Z][a-z]+)\}", r"\1", text).split()).rstrip(" :：")


def build(words, rules):
    def spoken(key):
        said = {language: plain(table[key]) for language, table in words.items() if table.get(key, "").strip()}
        return {language: text for language, text in said.items() if language == "en" or text != said["en"]}

    def rows(query):
        return rules.execute(query).fetchall()

    english = words["en"]
    named = {row[0] for query in ("SELECT LocationID FROM Locations", "SELECT ParentLocationID FROM Locations",
                                  "SELECT WorldName FROM FastTravelLocations", "SELECT Name FROM HamletLocations",
                                  "SELECT Name FROM MapHogwartsLocations", "SELECT Region FROM MapHogwartsLocations",
                                  "SELECT LocationID FROM HogsmeadeMapLocations") for row in rows(query)}
    # The shop that only consoles have is named in a whole sentence, and "None" is no place.
    named = {key for key in named & set(english) if len(english[key]) < 45 and key != "None"}
    objectives, numbers, steps = [], {}, {}
    for mission, step, key in rows("SELECT MissionID, StepNickname, StepObjectiveTextKey FROM MissionSteps "
                                   "WHERE StepObjectiveTextKey IS NOT NULL ORDER BY MissionID, Step"):
        if key not in english or not step:
            continue
        said = spoken(key)
        if any("{" in text for text in said.values()):        # a number that only the running game knows
            continue
        known = json.dumps(said, sort_keys=True)
        if known not in numbers:
            numbers[known] = len(objectives)
            objectives.append(said)
        steps.setdefault(mission.casefold(), {}).setdefault(step, set()).add(numbers[known])
    missions = {}
    for mission, key in rows("SELECT MissionID, MissionTitleTextKey FROM MissionDefinition ORDER BY MissionID"):
        if key in english:
            missions[mission.casefold()] = spoken(key)
    collections = {key: sorted(row[0].casefold() for row in rows(
        f"SELECT ItemID FROM CollectionItems WHERE CategoryID = '{key}' AND AOCLock IS NULL AND HouseExclusive IS NULL")) for key in CATEGORIES}
    on_map = {"merlin_trials": len(rows("SELECT Name FROM SphinxPuzzleLocations")),
              "ancient_magic": len(rows("SELECT Name FROM AncientMagicLocations")),
              "platforms": len(rows("SELECT Name FROM MiscLocations WHERE Name LIKE 'FlyingBroom_Platform_%'")),
              "balloons": len(rows("SELECT Name FROM MiscLocations WHERE Name LIKE 'FlyingBroom_Balloon_%'")),
              "astronomy": len(rows("SELECT Name FROM KnowledgeLocations WHERE Name LIKE 'KO_Astronomy_%'"))}
    if on_map != EXPECTED:
        raise ValueError(f"the game has changed: {on_map}")
    one = {mission: {step: min(tasks) for step, tasks in groups.items() if len(tasks) == 1} for mission, groups in steps.items()}
    return {"words": {key: spoken(text) for key, text in SECTIONS.items()}, "houses": {key.casefold(): spoken(key) for key in HOUSES},
            "places": {key.casefold(): spoken(key) for key in sorted(named)}, "missions": missions,
            "steps": {mission: groups for mission, groups in one.items() if groups}, "objectives": objectives,
            "collections": collections, "map": on_map}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    sums = {}
    with Pak(args.game_dir / ARCHIVE) as pak:

        def seen(name):
            data = pak.read(name)
            sums[name.rsplit("/", 1)[1]] = hashlib.sha256(data).hexdigest()
            return data

        words = {language: dictionary(seen(WORDS.format(code))) for language, code in LANGUAGES.items()}
        with closing(sqlite3.connect(":memory:")) as rules:
            rules.deserialize(seen(RULES))
            result = {"_source": sums, **build(words, rules)}
        args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
        print(f"{args.output.name}: {len(result['missions'])} quests, {len(result['objectives'])} tasks, {len(result['places'])} places")

if __name__ == "__main__":
    main()
