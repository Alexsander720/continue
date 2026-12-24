"""Names and lists of Slay the Spire, read from desktop-1.0.jar (a ZIP) without running the game.

    python games/slay_the_spire/tables.py "<Steam library>/steamapps/common/SlayTheSpire"

writes plugin/py_modules/ddsaves/data/slay_the_spire.json. The texts of the game are JSON files. Which cards and relics
its library counts, and which name belongs to a fight, is written only in the code, so three classes are read as bytes.
"Room", "Keys" and "Unlocked Ascension" are words of ours; the Spanish file has no sentence for an abandoned run, that one is ours too.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = {"en": "eng", "ru": "rus", "uk": "ukr", "de": "deu", "es": "spa", "pt-br": "ptb", "zh-cn": "zhs"}
CODE = "com/megacrit/cardcrawl/"
HEROES = {"IRONCLAD": "Ironclad", "THE_SILENT": "Silent", "DEFECT": "Defect", "WATCHER": "Watcher"}
ACTS = ("Exordium", "TheCity", "TheBeyond", "TheEnding")
ROOMS = {"MonsterRoom": 1, "MonsterRoomElite": 2, "EventRoom": 3, "MonsterRoomBoss": 4, "TreasureRoom": 5,
         "TreasureRoomBoss": 6, "RestRoom": 7, "ShopRoom": 8}   # RunHistoryPathNodes
OWN = {
    "room": {"en": "Room", "ru": "Комната", "uk": "Кімната", "de": "Raum", "es": "Sala", "pt-br": "Sala", "zh-cn": "房间"},
    "unlocked_ascension": {"en": "Unlocked Ascension", "ru": "Открытое Возвышение", "uk": "Відкрите Вознесіння",
                           "de": "Freigeschalteter Aufstieg", "es": "Ascensión desbloqueada", "pt-br": "Ascensão desbloqueada",
                           "zh-cn": "已解锁进阶"},
    "keys": {"en": "Keys", "ru": "Ключи", "uk": "Ключі", "de": "Schlüssel", "es": "Llaves", "pt-br": "Chaves", "zh-cn": "钥匙"},
}
# Bytes after an opcode of the Java machine; every opcode missing here has none.
OPERANDS = {**dict.fromkeys((0x10, 0x12, *range(0x15, 0x1A), *range(0x36, 0x3B), 0xA9, 0xBC), 1),
            **dict.fromkeys((0x11, 0x13, 0x14, 0x84, *range(0x99, 0xA9), *range(0xB2, 0xB9), 0xBB, 0xBD, 0xC0, 0xC1, 0xC6, 0xC7), 2),
            0xC5: 3, 0xB9: 4, 0xBA: 4, 0xC8: 4, 0xC9: 4}


class JavaClass:
    """Constants, methods and fields of a .class file, as much of the format as this script needs."""

    def __init__(self, raw: bytes):
        if raw[:4] != b"\xca\xfe\xba\xbe":
            raise ValueError("not a class file")
        self.raw, count, at, index = raw, struct.unpack_from(">H", raw, 8)[0], 10, 1
        self.pool = [None] * count
        while index < count:
            tag = raw[at]
            if tag == 1:
                size = struct.unpack_from(">H", raw, at + 1)[0]
                self.pool[index] = raw[at + 3:at + 3 + size].decode("utf-8", "replace")
                at += 3 + size
            elif tag in (7, 8, 16):
                self.pool[index] = (tag, struct.unpack_from(">H", raw, at + 1)[0])
                at += 3
            elif tag in (9, 10, 11, 12, 18):
                self.pool[index] = (tag, *struct.unpack_from(">HH", raw, at + 1))
                at += 5
            else:
                at += {3: 5, 4: 5, 5: 9, 6: 9, 15: 4}[tag]
                index += tag in (5, 6)   # a long takes two places
            index += 1
        at += 6
        at += 2 + 2 * struct.unpack_from(">H", raw, at)[0]
        self.fields, at = self._members(at)
        self.methods, at = self._members(at)

    def _members(self, at):
        """{"NAME:Ljava/lang/String;" or "add(I)V": {attribute: bytes}}"""
        found = {}
        for _ in range(struct.unpack_from(">H", self.raw, at)[0]):
            name, kind, attributes = struct.unpack_from(">HHH", self.raw, at + 4)
            member = found[self.pool[name] + ("" if self.pool[kind][0] == "(" else ":") + self.pool[kind]] = {}
            at += 8
            for _ in range(attributes):
                key, size = struct.unpack_from(">HI", self.raw, at + 2)
                member[self.pool[key]] = self.raw[at + 8:at + 8 + size]
                at += 6 + size
        return found, at + 2

    def text(self, index):
        """A string constant, the name of a class, or (class, name) of a field or a method."""
        value = self.pool[index]
        if value[0] in (7, 8):
            return self.pool[value[1]]
        return self.text(value[1]), self.pool[self.pool[value[2]][1]]

    def code(self, method):
        """[(position, opcode, operand)]; the operand of a switch is {number: position}."""
        data = next(member["Code"] for name, member in self.methods.items() if name.startswith(method))
        data, at, out = data[8:8 + struct.unpack_from(">I", data, 4)[0]], 0, []
        while at < len(data):
            opcode, start = data[at], at
            if opcode in (0xAA, 0xAB):
                at = (at + 4) & ~3
                if opcode == 0xAA:
                    _, low, high = struct.unpack_from(">iii", data, at)
                    out.append((start, opcode, {low + i: start + struct.unpack_from(">i", data, at + 12 + 4 * i)[0]
                                                for i in range(high - low + 1)}))
                    at += 12 + 4 * (high - low + 1)
                else:
                    pairs = struct.unpack_from(">i", data, at + 4)[0]
                    out.append((start, opcode, {key: start + jump for key, jump in struct.iter_unpack(
                        ">ii", data[at + 8:at + 8 + 8 * pairs])}))
                    at += 8 + 8 * pairs
                continue
            size = OPERANDS.get(opcode, 0)
            out.append((start, opcode, int.from_bytes(data[at + 1:at + 1 + size], "big")))
            at += 1 + size
        return out

    def made(self, method, package):
        """Classes of the package a method makes with `new`, in order."""
        names = [self.text(operand) for _, opcode, operand in self.code(method) if opcode == 0xBB]
        return [name for name in names if name.startswith(package)]


def number(opcode, operand):
    return opcode - 3 if 3 <= opcode <= 8 else operand if opcode == 0x10 else None


def fights(helper: JavaClass):
    """{key in the save: class of the monster | place in the list of names for mixed fights}, from getEncounterName()."""
    code, found, keys = helper.code("getEncounterName("), {}, {}
    place = {position: i for i, (position, _, _) in enumerate(code)}
    text = None
    for i, (_, opcode, operand) in enumerate(code):
        if opcode in (0x12, 0x13):
            text = helper.text(operand)
        elif opcode == 0x3D and text and number(*code[i - 1][1:]) is not None and code[i - 2][1] == 0x99:   # equals → istore_2
            keys[number(*code[i - 1][1:])], text = text, None
        elif opcode in (0xAA, 0xAB) and keys:
            for case, target in operand.items():
                at = place[target]
                owner, field = helper.text(code[at][2])
                found[keys[case]] = owner if field == "NAME" else number(*code[at + 1][1:])
            keys = {}
    return found


def build(game: Path) -> dict:
    raw = (Path(game) / "desktop-1.0.jar").read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as jar:
        java = lambda name: JavaClass(jar.read(name + ".class"))  # noqa: E731
        texts = {code: {part: json.loads(jar.read(f"localization/{folder}/{part}.json").decode("utf-8-sig"))
                        for part in ("ui", "characters", "monsters", "events")} for code, folder in LANGUAGES.items()}

        def identity(name):   # "public static final String ID", kept in the class as a constant
            owner = java(name)
            return owner.text(int.from_bytes(owner.fields["ID:Ljava/lang/String;"]["ConstantValue"], "big"))

        library, relics = java(CODE + "helpers/CardLibrary"), java(CODE + "helpers/RelicLibrary")
        cards = [identity(name) for colour in ("Red", "Green", "Blue", "Purple", "Colorless", "Curse")
                 for name in library.made(f"add{colour}Cards()", CODE + "cards/")]
        relics = [identity(name) for name in relics.made("initialize()", CODE + "relics/")]
        monsters = fights(java(CODE + "helpers/MonsterHelper"))
        monsters = {key: value if isinstance(value, int) else identity(value) for key, value in monsters.items()}

    every = lambda pick: {code: pick(text) for code, text in texts.items()}  # noqa: E731
    screen = lambda name, index: every(lambda text: text["ui"][name]["TEXT"][index])  # noqa: E731
    places = lambda text: re.sub(r"%(?:(\d)\$)?[ds]", lambda m: "{%d}" % (int(m[1] or 1) - 1), text)  # noqa: E731

    def act(index):
        """"Act 2 - The City", the two lines the game shows on the way there; "Acto ?" hides a name the player already knows."""
        def one(text):
            title, name = text["ui"]["DungeonTransitionScreen"]["TEXT"][2 + 2 * index:4 + 2 * index]
            own = text["ui"][ACTS[index]]["TEXT"][0]
            english = texts["en"]["ui"][ACTS[index]]["TEXT"][0]
            name = name if own == english and "?" not in name else own
            return name if "?" in title else f"{title} - {name}"
        return every(one)

    result = {"slain": every(lambda text: places(text["ui"]["RunHistoryScreen"]["TEXT"][6])),
              "abandoned": every(lambda text: places(text["ui"]["RunHistoryScreen"]["TEXT"][7])),
              "victory": screen("RunHistoryScreen", 8)}
    result["slain"]["es"] += "{0}" + texts["es"]["ui"]["RunHistoryScreen"]["TEXT"][7] + "{1}"   # kept in two pieces there
    result["abandoned"]["es"] = "Partida abandonada en el Piso {0}"
    if not all("{0}" in text and "{1}" in text for text in result["slain"].values()):
        raise ValueError("the sentences of the run history have changed")
    return {
        "_source": {"game": "Slay the Spire", "file": "desktop-1.0.jar", "sha256": hashlib.sha256(raw).hexdigest()},
        "word": {
            "hit_points": every(lambda text: text["ui"]["CharacterOption"]["TEXT"][4].strip(" :：")),
            "boss": screen("RunHistoryPathNodes", 4),
            "floor": every(lambda text: places(text["ui"]["RunHistoryPathNodes"]["TEXT"][13])),
            "daily": screen("MenuPanels", 3), "custom": screen("MenuPanels", 39),
            "compendium": screen("MenuButton", 14), "cards": screen("RunHistoryScreen", 9),
            "relics": screen("RunHistoryScreen", 10), **OWN,
        },
        "hero": {key: every(lambda text: text["characters"][name]["NAMES"][0]) for key, name in HEROES.items()},
        "act": {name: act(index) for index, name in enumerate(ACTS)},
        "room": {name: screen("RunHistoryPathNodes", index) for name, index in ROOMS.items()},
        "fight": {key: every(lambda text: text["ui"]["RunHistoryMonsterNames"]["TEXT"][value] if isinstance(value, int)
                             else (text["monsters"].get(value) or text["events"][value])["NAME"])   # a fight inside an event
                  for key, value in sorted(monsters.items())
                  if not (isinstance(value, int) and "(Deprecated)" in texts["en"]["ui"]["RunHistoryMonsterNames"]["TEXT"][value])},
        "result": result,
        "cards": cards,
        "relics": relics,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path, help="the folder with desktop-1.0.jar")
    parser.add_argument("--output", type=Path, default=ROOT / "plugin/py_modules/ddsaves/data/slay_the_spire.json")
    args = parser.parse_args()
    data = build(args.game)
    args.output.write_bytes((json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print(args.output, {key: len(value) for key, value in data.items()})


if __name__ == "__main__":
    main()
