"""Builds plugin/py_modules/ddsaves/data/god_of_war_ragnarok.json from an installed God of War Ragnarök.

    pip install lz4
    python tools/god_of_war_tables.py "<library>/steamapps/common/God of War Ragnarok"

Every file read here is a plain LZ4 frame:
  exec/wad/pc_le/r_lang_<language>.wad  the texts: "*<number>*", a line break, the text
  exec/dc/pc_le/quests_main.dcb         the tree of quests: the text of each and the counters it waits for
  exec/dc/pc_le/mapmaster.dcb           the areas of the map with the list of what can be found in each

A save names things by the number of their text, by the hash of a quest and by the key of a counter, so the table holds:
  places, quests, goals  {number of the text: words}
  regions                {number of the area: [[what is found there, key of the counter, how much there is], ...]}
  favors                 {row of the card: [key of the counter, total]}, the favors that reach over all realms
  story                  the hashes of the 17 quests of the story, in order
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import lz4.frame

OUT = Path(__file__).resolve().parents[1] / "plugin/py_modules/ddsaves/data/god_of_war_ragnarok.json"
LANGUAGES = {"en": "en", "ru": "ru", "de": "de", "es": "es", "pt-br": "bp", "zh-cn": "chs"}
QUESTS, MAP = "exec/dc/pc_le/quests_main.dcb", "exec/dc/pc_le/mapmaster.dcb"
START, SIZE = 0x3A0, 0xD4            # where the records of a .dcb begin and the number that says how long they are
STORY = re.compile(r"MQ\d+_[A-Za-z]\w*")
TOLD = re.compile(r"V?MQ\d+_\w+")     # the story and Valhalla: only these stand in the header of a save
# What the lists of the areas call a thing -> (its name on the card, the number of its text).
KINDS = {"RunicChests": ("nornir_chests", 4958), "LegendaryChests": ("legendary_chests", 4957), "LoreMarkers": ("lore", 4939),
         "Artifacts": ("artifacts", 4917), "TreasureMaps": ("treasure", 16741), "PocketRifts": ("rifts", 72145),
         "AsgardChunks": ("remnants", 38745), "Ravens": ("odin_ravens", 4920), "DraugrHoles": ("draugr_holes", 16739),
         "HelTears": ("hel_tears", 64165), "FreyasFlowers": ("flowers", 43062), "SeasonalStag": ("stags", 16740),
         "WarriorSouls": ("gravestones", 4918)}
FAVORS = {"odin_ravens": ("Labor_Ravens_Gold_Objective", 4920), "draugr_holes": ("XPL_Draugr_Holes_Objective", 16739),
          "hel_tears": ("XPL_Hel_Tears_Objective", 64165), "lindwyrms_caught": ("XPL_Lindworm_Tears_Objective_01", 8692),
          "stags": ("XPL_Stags_Objective_01", 16740), "berserkers": ("XPL_Warrior_Souls_Objective_01", 22394),
          "flowers": ("Artifact_Freya_Flower_Counter", 43062)}
# "Berserker Souls defeated: %d of %d" gives only its noun; the script stops if the game says it in other words.
NOUNS = {22394: {"en": "Berserker Souls", "ru": "души берсерков", "de": "Berserkerseelen", "es": "Almas berserker",
                 "pt-br": "Almas dos Berserkers", "zh-cn": "狂战士之魂"}}
SHORTENED = {(4957, "ru"): ("Легенд. сундуки", "Легендарные сундуки")}     # cut to fit the map of the game
REALMS = range(490, 499)
FAVOR = 422                          # "Favors": whatever else an area asks for
# The game has no Ukrainian text: the plain words are ours, the names of places and quests stay English.
UKRAINIAN = {"nornir_chests": "Скрині норн", "legendary_chests": "Легендарні скрині", "lore": "Легенди", "artifacts": "Артефакти",
             "treasure": "Закопані скарби", "rifts": "Розломи Іґґдрасіля", "remnants": "Уламки Асґарда", "favor": "Прохання",
             "gravestones": "Могили берсерків", "odin_ravens": "Ворони Одіна", "draugr_holes": "Ями драугрів", "hel_tears": "Розриви Гель",
             "lindwyrms_caught": "Заблукалі ліндвурми", "stags": "Олені пір року", "berserkers": "Душі берсерків",
             "flowers": "Квіти Дев'яти світів"}
# "Favors of the Nine Realms" is made of the game's own "Favors" (422) and "The Nine Realms" (61139).
OURS = {
    "favors": {"en": "Favors of the Nine Realms", "ru": "Просьбы Девяти миров", "uk": "Прохання Дев'яти світів",
               "de": "Gefallen der neun Welten", "es": "Favores de los Nueve Reinos", "pt-br": "Favores dos Nove Reinos",
               "zh-cn": "九界协助任务"},
    "here": {"en": "Left here", "ru": "Осталось здесь", "uk": "Лишилося тут", "de": "Hier noch offen", "es": "Queda aquí",
             "pt-br": "Falta aqui", "zh-cn": "此地剩余"},
    "area": {"en": "This area", "ru": "Это место", "uk": "Це місце", "de": "Dieses Gebiet", "es": "Esta zona",
             "pt-br": "Esta área", "zh-cn": "此区域"},
    "all_found": {"en": "everything found", "ru": "найдено всё", "uk": "знайдено все", "de": "alles gefunden", "es": "todo encontrado",
                  "pt-br": "tudo encontrado", "zh-cn": "已全部找到"},
}


def name_hash(text):
    """The hash the game gives a name, in capitals."""
    value = 0
    for byte in text.upper().encode("ascii"):
        value = (value + byte) * 1025 & 0xFFFFFFFFFFFFFFFF
        value ^= value >> 6
    return value


class Game:
    def __init__(self, folder):
        self.root, self.sums = Path(folder), {}
        self.texts = {}
        for code, name in LANGUAGES.items():
            text = self.read(f"exec/wad/pc_le/r_lang_{name}.wad").decode("utf-8", errors="ignore")
            self.texts[code] = {int(number): " ".join(body.split())
                                for number, body in re.findall(r"\*(\d+)\*\r?\n(.*?)(?=\*\d+\*|\Z)", text, re.S)}

    def read(self, name):
        data = (self.root / name).read_bytes()
        self.sums[name] = hashlib.sha256(data).hexdigest()
        return lz4.frame.decompress(data)

    def words(self, number):
        """A text in the languages of the plugin without the marks of its style; None when it needs a number or a button in it."""
        out = {}
        for code, texts in self.texts.items():
            line = re.sub(r"\[/?(?:i|b|style)(?:=\w+)?\]", "", texts.get(number, "")).strip()
            if re.search(r"[%\[\]{}]", line):
                return None
            if line and (code == "en" or line != out.get("en")):
                out[code] = line
        return {"_i18n": 1, **out} if "en" in out else None

    def named(self, key, number):
        leaf = self.words(number)
        if number in NOUNS:
            assert all(noun in self.texts[code][number] for code, noun in NOUNS[number].items()), number
            leaf = {"_i18n": 1, **{code: noun[0].upper() + noun[1:] for code, noun in NOUNS[number].items()}}
        for code in LANGUAGES:
            short, full = SHORTENED.get((number, code), (None, None))
            assert short in (None, leaf.get(code)), number
            leaf[code] = full or leaf.get(code, leaf["en"])
        return {**leaf, "uk": UKRAINIAN[key]}


class Records:
    """A .dcb file: records that point at each other with offsets counted from the pointer itself."""

    def __init__(self, data):
        self.data = data
        self.end = START + self.u32(SIZE)

    def u32(self, at):
        return struct.unpack_from("<I", self.data, at)[0]

    def u64(self, at):
        return struct.unpack_from("<Q", self.data, at)[0]

    def follow(self, at):
        return at + struct.unpack_from("<q", self.data, at)[0]

    def array(self, at):
        """The records of a list: the pointer to it, then how many there are."""
        count = self.u32(at + 8)
        first = self.follow(at) if count else 0
        return [self.follow(first + number * 8) for number in range(count)]

    def text(self, at):
        return self.data[at:self.data.index(b"\0", at)].decode("utf-8")


def quests(records):
    """Every quest of the tree: [(name, number of its title, number of its text, [(key of a counter, how much), ...], is it a root)]."""
    out = []

    def walk(at, root):
        counters = [struct.unpack_from("<Qf", records.data, condition + 8) for condition in records.array(at + 64)]
        out.append((records.text(records.follow(at + 80)), records.u32(at + 12), records.u32(at + 28), counters, root))
        for step in records.array(at + 32):
            walk(step, False)

    for at in records.array(START):
        walk(at, True)
    return out


def areas(records, known):
    """The areas of the map: (number of the name, hash of the area, [(hash of a kind, number of its name), ...])."""
    for at in range(START, records.end - 0x40, 4):
        number, area, mark = struct.unpack_from("<IQI", records.data, at)
        if mark == 0xFFFFFFFF and number in known and area >> 32 and area & 0xFFFFFFFF:
            count = records.u32(at + 0x3C)
            yield number, area, [(records.u64(entry), records.u32(entry + 8)) for entry in records.array(at + 0x34)] if count < 40 else []


def main(folder):
    game = Game(folder)
    tree = quests(Records(game.read(QUESTS)))
    lists = {}
    for name, _, _, counters, _ in tree:
        if "_RegionSummary_" in name:
            area, kind = name.split("_RegionSummary_")
            assert len(counters) == 1, name
            lists.setdefault(name_hash(area), {})[kind] = counters[0]
    places, regions = {number: game.words(number) for number in REALMS}, {}
    for number, area, entries in areas(Records(game.read(MAP)), game.texts["en"]):
        places[number] = game.words(number)
        if not entries:
            continue
        found = lists.pop(area)
        assert len(found) == len(entries) and number not in regions, number
        titles = {title for _, title in entries}
        assert all(KINDS[kind][1] in titles for kind in found if kind in KINDS), number
        regions[number] = [[KINDS[kind][0] if kind in KINDS else "favor", key, int(total)] for kind, (key, total) in
                           sorted(found.items(), key=lambda row: list(KINDS).index(row[0]) if row[0] in KINDS else 99)]
    assert not lists, lists
    told = [row for row in tree if TOLD.fullmatch(row[0])]
    story = [name for name, *_, root in tree if root and STORY.fullmatch(name)]
    assert len(story) == 17 and story == sorted(story), story
    by_name = {name: counters for name, _, _, counters, _ in tree}
    names = {key: game.named(key, number) for key, number in
             (*KINDS.values(), ("favor", FAVOR), *((key, number) for key, (_, number) in FAVORS.items()))}
    table = {
        "_source": {"game": "God of War Ragnarök", "appid": 2322010, "files": dict(sorted(game.sums.items())), "fallbacks": {"uk": "en"}},
        "word": {key: {"_i18n": 1, **words} for key, words in OURS.items()},
        "names": names,
        "places": {str(number): words for number, words in sorted(places.items()) if words},
        "quests": {str(title): game.words(title) for _, title, _, _, root in told if root and game.words(title)},
        "goals": {str(text): game.words(text) for _, _, text, _, _ in told if game.words(text)},
        "regions": {str(number): rows for number, rows in sorted(regions.items())},
        "favors": {key: [by_name[quest][0][0], int(by_name[quest][0][1])] for key, (quest, _) in FAVORS.items()},
        "story": [name_hash(name) for name in story],
    }
    OUT.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":"))).encode("utf-8"))
    print(f"{len(places)} places, {len(regions)} with a list, {len(table['quests'])} quests, {len(table['goals'])} goals, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main(sys.argv[1])
