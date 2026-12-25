"""Builds plugin/py_modules/ddsaves/data/little_nightmares.json from an installed Little Nightmares and its Enhanced Edition.

    python games/little_nightmares/tables.py "<library>/steamapps/common/Little Nightmares" \
        "<library>/steamapps/common/Little Nightmares Enhanced Edition"

tools/unreal_io.py opens the one archive of each; neither their lists nor their files are encrypted. What is taken:
  chapters   every level the game has a name for, with the things that lie in it (LocalizedLevelNames, CollectiblesList)
  words      the names of the three counters, as the page of the chapters writes them, and a general word of our own
The Enhanced Edition has the same levels and the same things under the same names, and Simplified Chinese besides.

The script stops when the game has another number of anything than the lists of its own two tables say. Python standard
library only; the files of the game are read, never changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Bytes, Pak, texts  # noqa: E402

OUTPUT = ROOT / "plugin/py_modules/ddsaves/data/little_nightmares.json"
ARCHIVE = "Atlas/Content/Paks/Atlas-WindowsNoEditor.pak"
MENUS = "Atlas/Content/UI/Menus/MenuHelpers/"
LANGUAGES = {"en": "en", "ru": "ru", "de": "de", "es": "es-ES", "pt-br": "pt-BR"}
CHINESE = "zh-Hans"                                                    # only the Enhanced Edition has it
# The list of things names the chapter by an enumeration of the program, the list of levels by the file of the map.
LEVELS = {"Prison": "PLVL_Tutorial", "Lair": "PLVL_Lair", "Kitchen": "PLVL_Kitchen", "Guest_Area": "PLVL_GuestArea",
          "Ladys_Quarters": "PLVL_TheLady", "Depths": "PLVL_Depths", "Hideaway": "PLVL_Hideaway", "Eyrie": "PLVL_Eyrie"}
KINDS = {"Nome": "nomes", "Statue": "statues", "DLC1": "flotsam", "DLC2": "flotsam", "DLC3": "flotsam"}
EXPECTED = {"nomes": 13, "statues": 10, "flotsam": 15}
COUNTERS = {"nomes": ("Hugged Nomes", {"uk": "Обійняті номи"}),
            "statues": ("Smashed Statues", {"uk": "Розбиті статуї"}),
            "flotsam": ("Recovered Flotsam", {"uk": "Виловлені пляшки"})}
HERE = {"en": "In this chapter", "ru": "В этой главе", "uk": "У цьому розділі", "de": "In diesem Kapitel",
        "es": "En este capítulo", "pt-br": "Neste capítulo", "zh-cn": "本章"}


class Table:
    """The rows of a data table: a .uasset of Unreal Engine 4 that carries its data in the same file."""

    def __init__(self, data):
        file = Bytes(data)
        if file.take("I") != 0x9E2A83C1:
            raise ValueError("not a package")
        file.raw(16)                                                  # versions
        file.raw(20 * file.take("i"))
        file.raw(4)
        file.text()
        file.raw(4)
        count, at = file.take("ii")
        file.raw(8)                                                   # texts gathered for translation
        exports, place = file.take("ii")
        names, self.names = Bytes(data, at), []
        for _ in range(count):
            self.names.append(names.text())
            names.raw(4)                                              # two check sums
        if exports != 1:
            raise ValueError("one table expected")
        body = Bytes(data, Bytes(data, place + 28).take("i"))
        self._fields(body)
        body.raw(4)
        self.rows = {self._name(body): self._fields(body) for _ in range(body.take("i"))}

    def _name(self, file):
        index, number = file.take("ii")
        return self.names[index] + (f"_{number - 1}" if number else "")

    def _tag(self, file):
        """(name, type, length, kind of the inner value) of the next field; None after the last one."""
        name = self._name(file)
        if name == "None":
            return None
        kind = self._name(file)
        length = file.take("ii")[0]
        inner = self._name(file) if kind in ("StructProperty", "ArrayProperty", "ByteProperty") else ""
        if kind == "StructProperty":
            file.raw(16)
        if file.take("B"):
            raise ValueError("a field with an id of its own")
        return name, kind, length, inner

    def _fields(self, file):
        out = {}
        while tag := self._tag(file):
            name, kind, length, inner = tag
            out[name] = self._value(kind, inner, Bytes(file.raw(length)))
        return out

    def _value(self, kind, inner, file):
        if kind == "StructProperty":
            return file.text() if inner == "StringAssetReference" else self._fields(file)
        if kind in ("NameProperty", "ByteProperty"):
            return self._name(file)
        if kind == "TextProperty":
            file.raw(5)
            return [file.text() for _ in range(3)][1]                 # table, key, remark of the authors: the key
        if kind == "ArrayProperty" and inner == "StructProperty":
            count = file.take("i")
            self._tag(file)
            return [self._fields(file) for _ in range(count)]
        return None


def things(rows):
    """{level: {kind: [names of the things in the save]}}"""
    out = {}
    for row in rows.values():
        kind = KINDS[row["CollectibleGroup"].split("::")[1]]
        for thing in row["CollectiblesInGroup"]:
            level = LEVELS[thing["Level"].split("::")[1]]
            out.setdefault(level, {}).setdefault(kind, []).append(thing["UniqueName"])
    return out


def build(levels, listed, words):
    def spoken(key):
        said = {language: " ".join(texts_of[key].split()) for language, texts_of in words.items() if texts_of.get(key)}
        return {language: text for language, text in said.items() if language == "en" or text != said["en"]}

    holds, chapters = things(listed), {}
    for row in levels.values():
        path = row["Level"].split(".")[0]
        level = path.split("/")[-1]
        if level != "PLVL_MainMenu":
            chapters[path] = {"name": spoken(row["LocalizedName"]), "holds": holds.pop(level, {})}
    total = {kind: sum(len(row["holds"].get(kind, ())) for row in chapters.values()) for kind in EXPECTED}
    if holds or total != EXPECTED:
        raise ValueError(f"the game has changed: {total}, left over {sorted(holds)}")
    out = {"here": HERE}
    for kind, (english, own) in COUNTERS.items():
        [key, *_] = [key for key, text in words["en"].items() if text == english]
        out[kind] = {**spoken(key), **own}
    return {"chapters": chapters, "words": out}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("enhanced_dir", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    first, second = {}, {}

    def reading(folder, sums):
        pak = Pak(folder / ARCHIVE)

        def read(name):
            file = MENUS + name if name.endswith(".uasset") else f"Atlas/Content/Localization/Game/{name}/Game.locres"
            data = pak.read(file)
            sums[file] = hashlib.sha256(data).hexdigest()
            return data
        return read

    read, enhanced = reading(args.game_dir, first), reading(args.enhanced_dir, second)
    words = {language: texts(read(folder))[""] for language, folder in LANGUAGES.items()}
    words["zh-cn"] = texts(enhanced(CHINESE))[""]
    lists = ("LocalizedLevelNames.uasset", "CollectiblesList.uasset")
    table = build(*(Table(read(name)).rows for name in lists), words)
    same, chapters = b"".join(map(enhanced, lists)), table["chapters"]
    missing = [name for name in [*chapters, *(thing for row in chapters.values() for kind in row["holds"].values() for thing in kind)]
               if name.encode() + b"\0" not in same]
    if missing:
        raise ValueError(f"the Enhanced Edition calls them something else: {missing}")
    table = {"_source": {"archive": ARCHIVE, "files": first, "enhanced_edition": second}, **table}
    args.output.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{len(table['chapters'])} levels, {EXPECTED}")


if __name__ == "__main__":
    main()
