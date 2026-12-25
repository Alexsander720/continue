"""Builds plugin/py_modules/ddsaves/data/it_takes_two.json from an installed It Takes Two.

    python games/it_takes_two/tables.py "<library>/steamapps/common/ItTakesTwo"

tools/unreal_io.py opens the archives of the game; neither their lists nor their files are encrypted. What is taken:
  chapters, places, minigames   the lists of the page "Chapter Select" (DefaultChapterSelect.ini). A row belongs to the
                                chapter whose first checkpoint was named last before it, which is how the page groups them
  words                         "May", "Cody" and "Total Wins" as the scoreboard of a minigame has them, and two words of ours

The script stops when a chapter or a minigame is missing or the game says a word in two ways. Python standard library only;
the files of the game are read, never changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Pak, texts  # noqa: E402

OUTPUT = ROOT / "plugin/py_modules/ddsaves/data/it_takes_two.json"
ARCHIVES = "Nuts/Content/Paks"
OFFICIAL = re.compile(r"pakchunk\d+-WindowsNoEditor(_\d+_P)?\.pak")      # a mod with other texts stands in the same folder
LIST = "Config/DefaultChapterSelect.ini"
WORDS = "Content/Localization/Nuts/{}/Nuts.locres"
LANGUAGES = {"en": "en", "ru": "ru-RU", "de": "de", "es": "es", "pt-br": "pt-BR", "zh-cn": "zh-Hans"}
SPOKEN = {"may": "May", "cody": "Cody", "wins": "Total Wins"}
OWN = {"may": {"uk": "Мей"}, "cody": {"uk": "Коді"}, "wins": {"uk": "Усього перемог"},
       "here": {"en": "Minigames of this chapter", "ru": "Мини-игры главы", "uk": "Мініігри розділу", "de": "Minispiele dieses Kapitels",
                "es": "Minijuegos del capítulo", "pt-br": "Minijogos do capítulo", "zh-cn": "本章小游戏"},
       "left": {"en": "Left in this chapter", "ru": "Осталось в главе", "uk": "Залишилося в розділі", "de": "Übrig in diesem Kapitel",
                "es": "Quedan en el capítulo", "pt-br": "Faltam no capítulo", "zh-cn": "本章剩余"}}
ROW = re.compile(r'^\+(ChapterGroups|Chapters)=\((?:Group)?Name=NSLOCTEXT\("[^"]*", "(\w+)", "((?:[^"\\]|\\.)*)"\),'
                 r'ProgressPoint=\(InLevel="([^"]+)",Name="([^"]+)"\)(?:,bIsMinigame=(True|False),MinigameId="([^"]*)")?', re.M)


def build(listing, words):
    def spoken(key, english):
        said = {language: " ".join(found.split()) for language, table in words.items() if (found := table.get(key))}
        said.setdefault("en", english)
        return {language: text for language, text in said.items() if language == "en" or text != said["en"]}

    def word(english):
        keys = [key for key, text in words["en"].items() if text == english]
        found = [spoken(key, english) for key in keys]
        if not found or any(row != found[0] for row in found):
            raise ValueError(f"{english}: the game has {found}")
        return found[0]

    rows = [(kind, key, english.replace("\\'", "'"), f"{level}##{point}", is_minigame == "True", minigame)
            for kind, key, english, level, point, is_minigame, minigame in ROW.findall(listing)]
    first = {place: spoken(key, english) for kind, key, english, place, *_ in rows if kind == "ChapterGroups"}
    chapters, places, minigames = [], {}, {}
    for kind, key, english, place, is_minigame, minigame in rows:
        if kind == "ChapterGroups":
            continue
        if place in first:
            chapters.append(first.pop(place))
        row = {"name": spoken(key, english), "chapter": len(chapters)}
        places[place] = row
        if is_minigame:
            minigames[minigame] = row
    left = [name["en"] for name in first.values()]
    if left != ["Basement"] or len(chapters) != 7 or len(minigames) != 25 or len(places) != 62:    # the Basement was cut from the game
        raise ValueError(f"the game has changed: {len(chapters)}, {len(minigames)}, {len(places)}, without a start {left}")
    return {"chapters": chapters, "places": places, "minigames": minigames,
            "words": {**OWN, **{key: {**word(english), **OWN[key]} for key, english in SPOKEN.items()}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    archives = sorted((path for path in (args.game_dir / ARCHIVES).iterdir() if OFFICIAL.fullmatch(path.name)), reverse=True)
    paks, sums = [Pak(path) for path in archives], {}

    def read(name):
        """The newest archive that has the file: a patch stands before the archive it mends."""
        for pak in paks:
            if full := next((path for path in pak.names if path.removeprefix("Nuts/") == name), None):
                data = pak.read(full)
                sums[name] = hashlib.sha256(data).hexdigest()
                return data
        raise ValueError(f"{name} is not in the archives")

    listing = read(LIST)
    words = {language: {key: text for table in texts(read(WORDS.format(code))).values() for key, text in table.items()}
             for language, code in LANGUAGES.items()}
    result = {"_source": sums, **build(listing.decode("utf-16" if listing[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"), words)}
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"{args.output.name}: {len(result['places'])} places, {len(result['minigames'])} minigames")


if __name__ == "__main__":
    main()
