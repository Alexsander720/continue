"""Names and totals of Dead Cells, read from res.pak of the game without running it.

    python games/dead_cells/tables.py "<Steam library>/steamapps/common/Dead Cells"

writes plugin/py_modules/ddsaves/data/dead_cells.json from data.cdb (levels, items, outfits) and lang/main.<language>.mo (six
languages; there is no Ukrainian: names stay English there, common words are ours). Which things belong to a counter is the rule of
the game itself, see proof.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = {"en": "en", "ru": "ru", "de": "de", "es": "es-es", "pt-br": "pt", "zh-cn": "zh"}

# our word -> the French text the game looks it up by, and the same in Ukrainian
WORDS = {
    "progress": ("PROGRESSION", "Прогрес"),
    "biomes": ("Biomes", "Біоми"),
    "weapons": ("Armes", "Зброя"),
    "skills": ("Compétences", "Навички"),
    "mutations": ("Mutations", "Мутації"),
    "outfits": ("Tenues", "Костюми"),
    "run_time": ("{Temps total de la partie@ST}\n::time::", "Тривалість забігу"),
    "active_one": ("::num:: Cellule Souche de Boss activée", "Активовано стовбурові клітини боса: {}"),
    "active": ("::num:: Cellules Souches de Boss activées", "Активовано стовбурові клітини боса: {}"),
}
# The game has these only one by one ("Vine Rune", "Stem Cell IV") or inside the sentence above.
OWN = {
    "runes": {"en": "Runes", "ru": "Руны", "uk": "Руни", "de": "Runen", "es": "Runas", "pt-br": "Runas", "zh-cn": "符文"},
    "boss_cells": {"en": "Boss Stem Cells", "ru": "Стволовые клетки босса", "uk": "Стовбурові клітини боса", "de": "Boss-Stammzellen",
                   "es": "Células troncales de jefe", "pt-br": "Células-tronco de Chefe", "zh-cn": "Boss起源细胞"},
}
GROUPS = {"weapons": (4, 5, 6), "skills": (0, 1, 2, 3), "mutations": (12,)}                 # item.group
ABILITIES = ("RichterUppercutKey", "RichterDashKey")        # moves of the Richter mode that are kept like runes
MAIN_LEVELS, PASSAGES = 0, 1                                # level.group
NO_WORLD_MAP = 4                                            # level.flagsProps.metaFlags


def members(path: Path, names) -> dict:
    """{name: bytes} out of res.pak: "PAK", a version, the sizes of the index and of the data, the index as a tree of folders."""
    found = {}
    with open(path, "rb") as file:
        sign, version, start, _ = struct.unpack("<3sBii", file.read(12))
        if sign != b"PAK" or version > 1:
            raise SystemExit("unknown kind of res.pak")
        index, at = file.read(start - 12), 64 if version else 0

        def take(form):
            nonlocal at
            values = struct.unpack_from("<" + form, index, at)
            at += struct.calcsize("<" + form)
            return values if len(values) > 1 else values[0]

        def entry(folder):
            name = folder + take(f"{take('B')}s").decode("utf-8")
            if take("?"):
                for _ in range(take("i")):
                    entry(name and name + "/")
            else:
                found[name] = take("iiI")
        entry("")
        out = {}
        for name in names:
            offset, size, _ = found[name]
            file.seek(start + offset)
            out[name] = file.read(size)
    return out


def texts(raw: bytes) -> dict:
    """{original: translation} of a gettext file."""
    order = "<" if raw[:4] == b"\xde\x12\x04\x95" else ">"
    count, original, translated = struct.unpack_from(order + "3I", raw, 8)

    def text(table, number):
        size, at = struct.unpack_from(order + "2I", raw, table + 8 * number)
        return raw[at:at + size].decode("utf-8")
    return {text(original, number): text(translated, number) for number in range(count)}


def tags(item) -> set:
    return {tag.get("tag") for tag in item["tags"]}


def build(sheets: dict, words: dict) -> dict:
    """`sheets` are the rows of data.cdb by the name of the sheet, `words` the texts by our code of the language."""
    def word(key, ukrainian=None):
        found = {code: words[code][key].rstrip(".") for code in LANGUAGES}
        return {**found, "uk": ukrainian} if ukrainian else found

    def sentence(key, ukrainian):
        found = {}
        for code, text in word(key, ukrainian).items():
            title = re.match(r"\{(.+?)@ST\}", text)
            text = (title[1] if title else text).replace("::num::", "{}").strip()
            found[code] = text.capitalize() if text.isupper() else text
        return found

    items = {item["id"]: item for item in sheets["item"]}
    lists = {kind: {} for kind in ("runes", "boss_cells", "biomes", *GROUPS, "outfits")}

    def add(kind, id, addon):
        lists[kind].setdefault(addon or "", []).append(id)

    for id, item in items.items():
        if "MetaKey" in tags(item) and id not in ABILITIES:
            add("runes", id, item.get("dlc"))
        if "BossRune" in tags(item):
            add("boss_cells", id, item.get("dlc"))
        for kind, groups in GROUPS.items():
            if item["group"] in groups and item["droppable"]:       # CustomGame.createItemWrapper
                add(kind, id, item.get("dlc"))
    for outfit in sheets["skin"]:
        item = items[outfit["item"]]
        if outfit["group"] == 1 and "NotRealItem" not in tags(item):        # User.countUnlockedSkin
            add("outfits", item["id"], item.get("dlc"))
    twins, seen = {}, {}
    for level in sheets["level"]:
        if level["group"] != MAIN_LEVELS or level["flagsProps"]["metaFlags"] & NO_WORLD_MAP:
            continue
        if level["name"] in seen:                                   # Dracula's Castle has an early and a late version
            twins[level["id"]] = seen[level["name"]]
            continue
        seen[level["name"]] = level["id"]
        add("biomes", level["id"], level.get("dlc"))
    unlockable = {id for kind in (*GROUPS, "outfits") for ids in lists[kind].values() for id in ids}
    every = [id for parts in lists.values() for ids in parts.values() for id in ids]
    if len(every) != len(set(every)):
        raise SystemExit("one id stands for two things")
    return {
        "levels": {level["id"]: word(level["name"]) for level in sheets["level"] if level["group"] in (MAIN_LEVELS, PASSAGES)},
        "word": {**{key: sentence(*source) for key, source in WORDS.items()}, **OWN},
        "lists": lists,
        "twins": twins,
        # ItemMetaManager.hasUnlockedItem: what costs nothing is there from the beginning
        "free": sorted(id for id in unlockable if items[id]["cellCost"] <= 0 and "NeedManualUnlock" not in tags(items[id])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "plugin/py_modules/ddsaves/data/dead_cells.json")
    args = parser.parse_args()
    files = members(args.game / "res.pak", ["data.cdb", *(f"lang/main.{code}.mo" for code in LANGUAGES.values())])
    sheets = {sheet["name"]: sheet["lines"] for sheet in json.loads(files["data.cdb"])["sheets"]}
    table = build(sheets, {code: texts(files[f"lang/main.{name}.mo"]) for code, name in LANGUAGES.items()})
    table["_source"] = {"files": {f"res.pak/{name}": hashlib.sha256(raw).hexdigest() for name, raw in sorted(files.items())},
                        "fallbacks": {"uk": "en"}}
    args.output.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    for kind, parts in table["lists"].items():
        print(kind, sum(map(len, parts.values())), {addon or "the game": len(ids) for addon, ids in parts.items()})


if __name__ == "__main__":
    main()
