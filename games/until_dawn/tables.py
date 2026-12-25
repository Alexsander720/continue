"""Builds plugin/py_modules/ddsaves/data/until_dawn.json from an installed Until Dawn (the remake of 2024).

    python games/until_dawn/tables.py "<library>/steamapps/common/Until Dawn"

tools/unreal_io.py opens the archive of the game; neither its lists nor its files are encrypted. What is taken:
  titles       the names of the episodes and the ten "hours until dawn", by the key the save holds
  characters   the eight friends, by the mark their death sets
  lines, clues     the three lines of clues and which clue belongs to which (DT_ClueLineData, DT_ClueData)
  kinds, totems    the six kinds of totems and which totem is of which kind (DT_TotemCollections, DT_TotemData)
  butterflies  the events of the Butterfly Effect (DT_ButterflyEvents)

The game writes its titles in capitals, the card in normal letters. The script stops when a list has another length than the
save has. Python standard library and pyooz; the files of the game are read, never changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Files, Pak, texts  # noqa: E402

OUTPUT = ROOT / "plugin/py_modules/ddsaves/data/until_dawn.json"
ARCHIVE = "Windows/Bates/Content/Paks/Bates-Windows"
DATA = "Bates/Content/UI/Data/"
WORDS = "Bates/Content/Localization/Game/{}/Game.locres"
LANGUAGES = {"en": "en", "ru": "ru", "de": "de", "es": "es", "pt-br": "pt-BR", "zh-cn": "zh-Hans"}
TITLES = [f"SMG013_{number}" for number in (*range(65128, 65148), *range(65157, 65167))]
FRIENDS = {"Chris": "SMG013_66598", "Ashley": "SMG013_66601", "Emily": "SMG013_66594", "Matt": "SMG013_66590",
           "Mike": "SMG013_66608", "Jessica": "SMG013_66587", "Sam": "SMG013_66606", "Josh": "SMG013_66604"}
LINES = {"HannahAndBeth": "SMG013_65576", "Miners": "SMG013_65577", "Psycho": "SMG013_65578"}
EXPECTED = {"clues": 79, "totems": 36, "butterflies": 22, "titles": 30, "characters": 8}
TEXT = "Str"                                                  # the texts of these tables are keys, written out
CLUE = [("id", TEXT), ("picture", "SoftObject"), *((name, TEXT) for name in (
    "title", "place", "written", "about", "update", "update_mark", "mark", "short"))]
LINE = [("id", TEXT), ("title", TEXT), ("trophy", TEXT), ("tag", TEXT), ("clues", ("Array", TEXT))]
KIND = [("id", TEXT), ("short", TEXT), ("title", TEXT), ("totems", ("Array", TEXT))]
TOTEM = [("mark", TEXT), ("title", TEXT), ("vision", TEXT), ("vision_of", ("Map", TEXT, TEXT)), ("film", TEXT),
         ("other_films", ("Array", ("Struct", [("mark", TEXT), ("film", TEXT)])))]
EVENT = [("name", TEXT), ("title", TEXT), ("about", TEXT), ("mark", TEXT), ("causes", ("Array", TEXT))]


def calm(text, language):
    """"TEN HOURS UNTIL DAWN" -> "Ten Hours Until Dawn"; other languages begin only the sentence with a capital."""
    if text != text.upper() or text == text.lower():
        return text
    if language in ("en", "de"):
        small = {"BIS", "ZUM"} if language == "de" else ()
        return " ".join(word.lower() if word in small else word[:1] + word[1:].lower() for word in text.split(" "))
    return re.sub(r"[^\W\d]", lambda letter: letter[0].upper(), text.lower(), count=1)


def build(words, clues, lines, kinds, totems, events):
    def spoken(key):
        english = calm(words["en"][key], "en")
        said = {language: calm(table[key], language) for language, table in words.items() if key in table}
        return {language: text for language, text in said.items() if language == "en" or text != english}

    line_of = {clue: line["id"] for line in lines.values() for clue in line["clues"]}
    kind_of = {totem: kind["id"] for kind in kinds.values() for totem in kind["totems"]}
    out = {"titles": {key: spoken(key) for key in TITLES},
           "characters": {f"Callforward{name}Dead": {"key": name, "name": spoken(key)} for name, key in FRIENDS.items()},
           "lines": {line: spoken(LINES[line]) for line in LINES}, "clues": {clue["mark"]: line_of[row] for row, clue in clues.items()},
           "kinds": {kind["id"]: spoken(kind["title"]) for kind in kinds.values()},
           "totems": {totem["mark"]: kind_of[row] for row, totem in totems.items()}, "butterflies": list(events)}
    sizes = {name: len(out[name]) for name in EXPECTED}
    if sizes != EXPECTED or set(line_of) != set(clues) or set(kind_of) != set(totems) or set(out["lines"]) != set(line_of.values()):
        raise ValueError(f"the game has changed: {sizes}")
    for key, name in FRIENDS.items():
        if words["en"][name] != key:
            raise ValueError(f"{key} is called {words['en'][name]}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    archive = args.game_dir / ARCHIVE
    files, pak, sums = Files(archive.with_suffix(".utoc")), Pak(archive.with_suffix(".pak")), {}

    def seen(name, data):
        sums[name.rsplit("Content/", 1)[1]] = hashlib.sha256(data).hexdigest()
        return data

    def table(name, row):
        path = f"{DATA}{name}.uasset"
        seen(path, files.read(path))
        return files.table(path, row)

    words = {}
    for language, code in LANGUAGES.items():
        name = WORDS.format(code)
        words[language] = {key: " ".join(text.split()) for part in texts(seen(name, pak.read(name))).values() for key, text in part.items()}
    result = {"_source": sums, **build(words, table("Clues/DT_ClueData", CLUE), table("Clues/DT_ClueLineData", LINE),
                                       table("Totems/DT_TotemCollections", KIND), table("Totems/DT_TotemData", TOTEM),
                                       table("Butterfly/DT_ButterflyEvents", EVENT))}
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"{args.output.name}: {len(result['clues'])} clues, {len(result['totems'])} totems")


if __name__ == "__main__":
    main()
