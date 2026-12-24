"""Names and totals of Celeste, read from the files of the game without running it.

    python games/celeste/tables.py "<Steam library>/steamapps/common/Celeste"

writes plugin/py_modules/ddsaves/data/celeste.json from three places:
  Content/Dialog/*.txt.export  the texts of six languages. There is no Ukrainian: names stay English, common words are ours.
  Content/Maps/*.bin           every room with what lies in it: berries, cassettes, hearts, checkpoints.
  Celeste.exe                  the order of the checkpoints and the names that go with them, as text literals next to each other.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves._common import calm  # noqa: E402

LANGUAGES = {"en": "English", "ru": "Russian", "de": "German", "es": "Spanish", "pt-br": "Brazilian Portuguese",
             "zh-cn": "Simplified Chinese"}
MODES = {"": "Normal", "H": "BSide", "X": "CSide"}   # 1-ForsakenCity, 1H-ForsakenCity, 1X-ForsakenCity
FAREWELL = "LostLevels"                              # the only map without a number: area 10
WORDS = {"strawberries": "STAT_BERRIES", "golden_berries": "STAT_GOLDBERRIES", "hearts": "JOURNAL_POEM", "totals": "JOURNAL_TOTALS"}
UKRAINIAN = {"strawberries": "Полуниці", "golden_berries": "Золоті полуниці", "hearts": "Кришталеві серця", "totals": "Усього",
             "chapter": "Розділ {x}", "BSide": "Сторона B", "CSide": "Сторона C"}
OWN = {
    "cassettes": {"en": "Cassettes", "ru": "Кассеты", "uk": "Касети", "de": "Kassetten", "es": "Casetes", "pt-br": "Fitas cassete",
                  "zh-cn": "磁带"},
    "chapter_berries": {"en": "Chapter Strawberries", "ru": "Ягоды в главе", "uk": "Полуниці розділу",
                        "de": "Erdbeeren im Kapitel", "es": "Fresas del capítulo", "pt-br": "Morangos do capítulo",
                        "zh-cn": "本章草莓"},
}


class Bytes:
    def __init__(self, raw: bytes):
        self.raw, self.at = raw, 0

    def take(self, size: int) -> bytes:
        if size < 0 or self.at + size > len(self.raw):
            raise ValueError("the file ends too early")
        self.at += size
        return self.raw[self.at - size:self.at]

    def number(self, kind: str):
        return struct.unpack("<" + kind, self.take(struct.calcsize(kind)))[0]

    def text(self) -> str:
        """BinaryWriter.Write(string): the length in groups of seven bits, then UTF-8."""
        size = 0
        for shift in range(0, 35, 7):
            byte = self.take(1)[0]
            size |= (byte & 127) << shift
            if byte < 128:
                return self.take(size).decode("utf-8")
        raise ValueError("a length of more than five bytes")


def dialog(raw: bytes) -> dict:
    """Language.FromExport: {key: (text with its marks, clean text)}."""
    data = Bytes(raw)
    for part in ("text", "text", "text", 4, "text", 4, "text", "text", "text", 8):   # the font, separators, sizes
        data.take(part) if isinstance(part, int) else data.text()
    found = {data.text(): (data.text(), data.text()) for _ in range(data.number("i"))}
    if data.at != len(raw):
        raise ValueError("something is left at the end of the texts")
    return found


def level_map(raw: bytes):
    """BinaryPacker.FromBinary: (name, attributes, children) of the root element."""
    data = Bytes(raw)
    if data.text() != "CELESTE MAP":
        raise ValueError("not a map")
    data.text()
    names = [data.text() for _ in range(data.number("h"))]
    values = {0: lambda: data.number("?"), 1: lambda: data.number("B"), 2: lambda: data.number("h"), 3: lambda: data.number("i"),
              4: lambda: data.number("f"), 5: lambda: names[data.number("h")], 6: data.text, 7: lambda: data.take(data.number("h"))}

    def element():
        name = names[data.number("h")]
        attributes = {names[data.number("h")]: values[data.number("B")]() for _ in range(data.number("B"))}
        return name, attributes, [element() for _ in range(data.number("h"))]
    return element()


def entities(root):
    """(room, name of the entity, its attributes) for everything that lies in the rooms of a map."""
    for levels in root[2]:
        for level in levels[2] if levels[0] == "levels" else ():
            for layer in level[2]:
                for name, attributes, _ in layer[2] if layer[0] == "entities" else ():
                    yield level[1]["name"].removeprefix("lvl_"), name, attributes


def literal_pairs(raw: bytes):
    """Every two text literals the program loads one right after the other: ldstr is 0x72 and a token 0x70xxxxxx,
    the last three bytes of which say where in the #US heap the text begins."""
    root = raw.index(b"BSJB")
    at = root + 16 + struct.unpack_from("<I", raw, root + 12)[0]
    heap = None
    for _ in range(struct.unpack_from("<H", raw, at + 2)[0]):
        offset, size = struct.unpack_from("<II", raw, at + 4)
        name = raw[at + 12:raw.index(b"\0", at + 12)]
        if name == b"#US":
            heap = raw[root + offset:root + offset + size]
        at += 8 + (len(name) // 4 + 1) * 4

    def literal(token):
        start = int.from_bytes(token, "little")
        if start >= len(heap):
            return None
        size, skip = heap[start], 1
        if size & 0x80:
            size, skip = (size & 0x3F) << 8 | heap[start + 1], 2
        try:
            return heap[start + skip:start + skip + size - 1].decode("utf-16-le")
        except UnicodeDecodeError:
            return None
    for match in re.finditer(rb"(?=\x72(...)\x70\x72(...)\x70)", raw, re.S):
        yield literal(match[1]), literal(match[2])


def chapters(areas: dict) -> dict:
    """AreaKey.ChapterIndex: the Prologue and the Epilogue have no number, the areas after them close the gap."""
    numbered = [area for area in sorted(areas, key=int) if area not in ("0", "8")]
    return {area: index for index, area in enumerate(numbered, 1)}


def build(texts: dict, maps: dict, pairs) -> dict:
    """texts: {language: dialog}, maps: {file name without ending: root element}, pairs: neighbouring text literals."""
    def words(key, clean=1, own=None, case=lambda code, text: calm(text)):
        found = {code: case(code, texts[code][key][clean]).strip().strip("«»") for code in LANGUAGES}
        return {**found, "uk": own or found["en"]}

    def sentence(code, text):   # "ХРУСТАЛЬНЫЕ СЕРДЦА": only English writes every word of a heading with a capital
        return calm(text) if code == "en" or not text.isupper() else text.capitalize()

    areas = {str(area): words(f"AREA_{area}") for area in range(11)}
    number = chapters(areas)
    ordered = {}   # (chapter, side): [(room, key of the name)] in the order of the climb
    for room, key in pairs:
        match = re.fullmatch(r"CHECKPOINT_(\d+)(H?)_\d+", (key or "").upper())
        if match:
            ordered.setdefault((int(match[1]), match[2]), []).append((room, match[0]))
    checkpoints, berries, golden, moon, collection = {}, {}, {}, [], set()
    all_golden = 0
    for name, root in maps.items():
        match = re.match(r"(\d+)([HX]?)-", name)
        area, side = match.groups() if match else ("10", "")
        if not match and name != FAREWELL:
            raise ValueError("a map of an unknown area")
        rooms = set()
        for room, entity, attributes in entities(root):
            id = f"{room}:{attributes.get('id')}"
            if entity == "checkpoint":
                rooms.add(room)
            elif entity in ("goldenBerry", "memorialTextController"):   # the second one is the winged golden berry
                all_golden += 1
                if not side:
                    golden.setdefault(area, []).append(id)
            elif entity == "strawberry" and attributes.get("moon"):
                moon.append(id)
            elif entity == "strawberry":
                berries[area] = berries.get(area, 0) + 1
            elif entity == "cassette":
                collection.add(area)   # AreaData.CanFullClear: a cassette and a heart on every side
        if rooms:
            order = ordered[number[area], side]
            if {room for room, _ in order} != rooms:
                raise ValueError(f"the checkpoints of {name} are not the ones of the program")
            checkpoints.setdefault(area, {})[MODES[side]] = [[room, words(key)] for room, key in order]
    if len(ordered) != sum(map(len, checkpoints.values())):
        raise ValueError("the program knows a checkpoint no map has")
    if len(collection) != 8 or sum(berries.values()) != 175:   # the numbers in the achievements of the game
        raise ValueError("this is not the mountain we know")
    return {
        "area": areas,
        "number": number,
        "chapter": words("AREA_CHAPTER", 0, UKRAINIAN["chapter"]),
        "mode": {mode: words(f"JOURNAL_MODE_{mode.upper()}", 1, UKRAINIAN[mode]) for mode in ("BSide", "CSide")},
        "word": {**{key: words(source, 1, UKRAINIAN[key], sentence) for key, source in WORDS.items()}, **OWN},
        "checkpoints": dict(sorted(checkpoints.items(), key=lambda item: int(item[0]))),
        "berries": berries,
        "not_red": {area: sorted(golden[area] + (moon if area == "10" else [])) for area in sorted(golden, key=int)},
        "moon": moon,
        "total": {"strawberries": sum(berries.values()), "golden_berries": all_golden,
                  **dict.fromkeys(("cassettes", "hearts", "hearts_b", "hearts_c"), len(collection))},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "plugin/py_modules/ddsaves/data/celeste.json")
    args = parser.parse_args()
    files = {}

    def read(name):
        raw = (args.game / name).read_bytes()
        files[name] = hashlib.sha256(raw).hexdigest()
        return raw
    texts = {code: dialog(read(f"Content/Dialog/{name}.txt.export")) for code, name in LANGUAGES.items()}
    maps = {path.stem: level_map(read(f"Content/Maps/{path.name}")) for path in sorted((args.game / "Content/Maps").glob("*.bin"))}
    table = build(texts, maps, literal_pairs(read("Celeste.exe")))
    table["_source"] = {"files": files, "fallbacks": {"uk": "en"}}
    args.output.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print({key: len(value) for key, value in table.items()}, table["total"])


if __name__ == "__main__":
    main()
