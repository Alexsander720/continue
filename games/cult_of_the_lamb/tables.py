#!/usr/bin/env python3
"""Takes the names, quests and lists of Cult of the Lamb out of an installed game.

    python games/cult_of_the_lamb/tables.py "<game folder>" --output plugin/py_modules/ddsaves/data/cult_of_the_lamb.json

- texts: the table I2Languages in resources.assets, read here with the standard library;
- numbers of the save (which list holds the relics, what 479 means): Assembly-CSharp.dll, through the free decompiler
  `ilspycmd`, because the save keeps numbers where the code has names;
- the full lists of relics, robes and follower forms: resources.assets, through UnityPy.

The game has no Ukrainian: names stay English there, the general words are ours.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

LANGUAGES = ("en", "ru", "de", "es", "pt-br", "zh-cn")
MAX_BYTES = 256 * 1024 * 1024

# General words. The game has no Ukrainian, and for some headings it has no plain word in any language.
WORDS = {
    "day": ("UI/DayNumber", "День {0}"),
    "followers": ("Inventory/FOLLOWERS", "Послідовники"),
    "woolhaven": ("UI/DLC/Name", None),
    "bishops": ("Objectives/GroupTitles/BishopsOfTheOldFaith", "Єпископи старої віри"),
    "tarot": ("UI/Generic/TarotCards", "Карти Таро"),
    "fleeces": ("Tutorial UI/Fleeces", "Руна"),
    "robes": ("UI/OutfitMenu/Outfit", "Шати"),
    "lore": ("UI/PauseScreen/Lore", "Рукописи"),
    "relics": {"en": "Relics", "ru": "Реликвии", "uk": "Реліквії", "de": "Relikte", "es": "Reliquias", "pt-br": "Relíquias",
               "zh-cn": "圣物"},
    "forms": {"en": "Follower Forms", "ru": "Облики последователей", "uk": "Подоби послідовників", "de": "Anhängerformen",
              "es": "Formas de adeptos", "pt-br": "Formas de Seguidor", "zh-cn": "教徒皮肤"},
    "doctrines": {"en": "Doctrines", "ru": "Заповеди", "uk": "Заповіді", "de": "Doktrinen", "es": "Doctrinas",
                  "pt-br": "Doutrinas", "zh-cn": "教条"},
    "collection": {"en": "Collection", "ru": "Коллекция", "uk": "Колекція", "de": "Sammlung", "es": "Colección",
                   "pt-br": "Coleção", "zh-cn": "收藏品"},
}

# Fields of the state (class DataManager). The number in the save is the number of the attribute [Key(n)].
FIELDS = ("Objectives", "TrackedObjectiveGroupIDs", "Followers", "WeaponPool", "PlayerFoundTrinkets", "PlayerFoundRelics",
          "FollowerSkinsUnlocked", "UnlockedFleeces", "UnlockedClothing", "DoctrineUnlockedUpgrades", "LoreUnlocked",
          "SeasonsActive", "MAJOR_DLC", "MysticKeeperName")

# Texts of quests: the term and what stands in {0}, {1}… `icon` is a small picture in the game; a card has text only,
# so the name takes its place where the sentence has no other name.
QUESTS = {
    "find_relic": ("Objectives/FindRelic", "relic place"),
    "build": ("Objectives/BuildStructure", "structure"),
    "build_many": ("Objectives/BuildStructure/Plural", "structure done goal"),
    "winter_decorations": ("Objectives/BuildStructure/WinterDecorations", "done goal"),
    "collect": ("Objectives/CollectItem", "item done goal"),
    "collect_from": ("Objectives/CollectItemFromDungeon", "item icon place done goal"),
    "cook": ("Objectives/CookMeals", "meal - goal"),
    "robe": ("Objectives/CraftClothing", "robe"),
    "knucklebones": ("Objectives/Custom/Knucklebones", "npc"),
    "race": ("Objectives/FinishRace", "goal"),
    "flower_pots": ("Objectives/FlowerBaskets", "done goal"),
    "give": ("Objectives/Custom/GiveItem", "npc item done goal"),
    "give_in": ("Objectives/Custom/GiveItemWithLocation", "npc item place done goal"),
    "legendary": ("Objectives/LegendaryDungeonRun", "weapon"),
    "decorations": ("Objectives/PlaceDecorations", "done goal"),
    "decorations_woolhaven": ("Objectives/PlaceWoolhavenDecos", "done goal"),
    "decorations_rot": ("Objectives/PlaceRotDecos", "done goal"),
    "decorations_ewefall": ("Objectives/PlaceEwefallDecos", "done goal"),
    "decorations_steampunk": ("Objectives/PlaceSteampunkDecos", "done goal"),
    "recruit": ("Objectives/Custom/GetNewFollowersFromDungeon", ""),
    "recruit_many": ("Objectives/RecruitFollower/Plural", "goal done goal"),
    "shoot": ("Objectives/Custom/ShootCurse", "goal - goal"),
    "fleece": ("Objectives/ShowFleece", "fleece"),
    "use_relic": ("Objectives/Custom/UseRelic", ""),
    "wool_bet": ("Objectives/Flockade/WinBetFinal", "goal npc done goal"),
}
DECORATIONS = {"WOOLHAVEN_DECO": "decorations_woolhaven", "ROT_DECO": "decorations_rot", "EWEFALL_DECO": "decorations_ewefall",
               "WOOLHAVEN_MISC": "decorations_steampunk"}
# Families: one text for every value of an enum.
FAMILIES = {
    "animal": ("Objectives/GetAnimal/", "level"),
    "unlock": ("Objectives/Unlock/", ""),
    "cursed": ("Objectives/RecruitCursedFollower/", ""),
    "children": ("Objectives/FindChildren/", ""),
    "ritual": ("Objectives/PerformRitual/", ""),
    "custom": ("Objectives/Custom/", ""),
}
# Here a small picture stands for a word ("Pay Midas 10x [gold bars]"); without it the sentence means nothing.
PICTURE_FOR_A_WORD = {"UnlockSacredKnowledge", "CookFirstMeal", "DestroyBodiesForBones", "PayMidas", "RefineChargedRostone"}
LEGENDARY = {"Hammer": "Hammer", "Dagger": "Dagger", "Sword": "Sword", "Axe": "Axe", "Gauntlet": "Gauntlets",
             "Blunderbuss": "Blunderbuss", "Chain": "Chain"}
DOCTRINES = ("Afterlife", "Food", "LawAndOrder", "Possession", "WorkAndWorship", "Pleasure")


# ---- the assembly ----------------------------------------------------------------------------------------------
class Code:
    def __init__(self, dll: Path):
        self.dll, self.cache = dll, {}

    def source(self, name: str) -> str:
        if name not in self.cache:
            result = subprocess.run(["ilspycmd", "-t", name, str(self.dll)], capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", timeout=600)
            if result.returncode or not result.stdout.strip():
                raise RuntimeError(f"ilspycmd could not show {name}: {result.stderr[:200]}")
            self.cache[name] = result.stdout
        return self.cache[name]

    def enum(self, owner: str, name: str) -> dict:
        """{member: number}."""
        body = re.search(rf"\benum {name}\b[^{{]*\{{(.*?)\}}", self.source(owner), re.S)
        if not body:
            raise RuntimeError(f"no enum {name} in {owner}")
        numbers, value = {}, 0
        for member in re.sub(r"\[[^\]]*\]", "", body[1]).split(","):
            member, _, given = member.partition("=")
            if member.strip():
                value = int(given.strip(), 0) if given.strip() else value
                numbers[member.strip()] = value
                value += 1
        return numbers

    def members(self, owner: str, name: str, enum: dict) -> list:
        """The numbers of a list or an array of enum members written out in the code."""
        body = re.search(rf"\b{name}\s*(?:=|=>)\s*new [^{{;]*\{{(.*?)\}}", self.source(owner), re.S)
        if not body:
            raise RuntimeError(f"no list {name} in {owner}")
        return [enum[member] for member in re.findall(r"\.(\w+)\s*(?:,|$|\n)", body[1])]

    def keys(self) -> dict:
        """{field: number} of the class DataManager itself, not of the classes inside it."""
        found, depth, number = {}, 0, None
        for line in self.source("DataManager").splitlines():
            text = line.strip()
            key = re.match(r"\[Key\((\d+)\)\]", text)
            if key and depth == 1:
                number = int(key[1])
            elif number is not None and not text.startswith("["):
                field = re.match(r"public\s+.+?\s+(\w+)\s*(?:=.*|;|\{.*)?$", text)
                if field and depth == 1:
                    found[field[1]] = number
                number = None
            depth += line.count("{") - line.count("}")
        return found

    def fleeces(self) -> list:
        """What the percentage of the game counts: [the game, the DLC]. A pair in the DLC list means "either of them"."""
        both = self.source("src.CompletionCalculator").split("int CalculateDLC(")
        return [[[int(number) for number in re.findall(r"UnlockedFleeces\.Contains\((\d+)\)", line)]
                 for line in part.splitlines() if "UnlockedFleeces.Contains(" in line] for part in both]

    def lore(self) -> list:
        """How many tablets there are: [the game, with the DLC]."""
        body = re.search(r"int LoreCount\b(.*?)\n\t\}", self.source("LoreSystem"), re.S)[1]
        return sorted(int(number) for number in re.findall(r"return (\d+);", body))

    def doctrines(self) -> dict:
        """{category: [numbers]} out of DoctrineUpgradeSystem.GetDoctrinesForCategory."""
        source = self.source("DoctrineUpgradeSystem")
        enum = self.enum("DoctrineUpgradeSystem", "DoctrineType")
        start = source.index("GetDoctrinesForCategory(")
        body = source[start:source.index("\n\t}", start)]
        found = {}
        for block in re.split(r"(?=SermonCategory\.)", body)[1:]:
            category = re.match(r"SermonCategory\.(\w+)", block)[1]
            numbers = [enum[member] for member in re.findall(r"DoctrineType\.(\w+)", block)]
            if numbers:
                found.setdefault(category, numbers)
        return found


# ---- resources.assets ------------------------------------------------------------------------------------------
class Cursor:
    """Serialized fields of Unity: little endian, everything starts at a multiple of four."""

    def __init__(self, data, at=0):
        self.data, self.at = data, at

    def number(self) -> int:
        value = struct.unpack_from("<i", self.data, self.at)[0]
        self.at += 4
        return value

    def count(self) -> int:
        value = self.number()
        if not 0 <= value <= MAX_BYTES:
            raise ValueError("a length out of bounds")
        return value

    def skip(self, size: int) -> None:
        self.at += size

    def flag(self) -> bool:
        value = self.data[self.at]
        self.at = (self.at + 4) & ~3
        return bool(value)

    def string(self) -> str:
        size = self.count()
        value = bytes(self.data[self.at:self.at + size]).decode("utf-8")
        self.at = (self.at + size + 3) & ~3
        return value

    def strings(self) -> list:
        return [self.string() for _ in range(self.count())]


def terms(resources: bytes) -> dict:
    """{term: {language: text}} of the one table I2Languages."""
    marker = b"\x0b\0\0\0I2Languages\0"
    at = resources.find(marker)
    if at < 0 or resources.find(marker, at + 1) != -1:
        raise ValueError("one table I2Languages expected")
    cursor, rows = Cursor(resources, at + len(marker) + 12), {}
    for _ in range(cursor.count()):
        term = cursor.string()
        cursor.number()                                             # the kind of the term
        texts = cursor.strings()
        flags = cursor.count()
        cursor.at = (cursor.at + flags + 3) & ~3
        cursor.strings()                                            # texts for touch screens
        rows.setdefault(term, texts)
    cursor.skip(8)
    cursor.string()
    codes = {}
    for number in range(cursor.count()):
        cursor.string()
        code, off = cursor.string().lower(), cursor.number() & 1
        if code and not off:
            codes.setdefault(code, number)
    return {term: {code: texts[codes[code]] for code in LANGUAGES if texts[codes[code]].strip()} for term, texts in rows.items()}


def objects(data: Path) -> dict:
    """The lists that exist only as objects of Unity: {"relics": [...], "robes": [...], "forms": [...]}."""
    import UnityPy                                                  # only for contributors, never needed by the plugin

    scripts = {}
    for asset in UnityPy.load(str(data / "globalgamemanagers.assets")).files.values():
        for number, item in asset.objects.items():
            if item.type.name == "MonoScript":
                scripts[number] = item.read().m_ClassName
    lists = {"relics": [], "robes": [], "forms": []}
    for asset in UnityPy.load(str(data / "resources.assets")).files.values():
        for item in asset.objects.values():
            if item.type.name != "MonoBehaviour":
                continue
            cursor = Cursor(item.get_raw_data())
            cursor.skip(12 + 4)                                     # the game object, "enabled"
            file, script = cursor.number(), struct.unpack_from("<q", cursor.data, cursor.at)[0]
            cursor.skip(8)
            kind = scripts.get(script) if file == 1 else None
            if kind not in ("RelicData", "ClothingData", "WorshipperData"):
                continue
            cursor.string()                                         # the name of the object
            if kind == "RelicData":
                lists["relics"].append(cursor.number())
            elif kind == "ClothingData":
                cursor.skip(12)                                     # the prefab
                number = cursor.number()
                cursor.skip(4)
                _, _, _, pack, woolhaven = (cursor.flag() for _ in range(5))
                lists["robes"].append((number, pack, woolhaven))
            else:
                forms(cursor, lists["forms"])
    return lists


def forms(cursor: Cursor, found: list) -> None:
    def colours():
        for _ in range(cursor.count()):
            cursor.string()
            cursor.skip(16)
        cursor.skip(16)

    cursor.skip(12)
    for _ in range(cursor.count()):
        colours()
    for _ in range(cursor.count()):
        title, place = cursor.string(), cursor.number()
        hidden, invariant, _, _ = (cursor.flag() for _ in range(4))
        skins = cursor.strings()
        for _ in range(cursor.count()):
            colours()
        if not invariant and skins:
            found.append((title, place, hidden, skins[0]))


# ---- the table -------------------------------------------------------------------------------------------------
def plain(text: str) -> str:
    text = re.sub(r"<br\s*/?>", " ", text)
    text = re.sub(r"<[^>]*>", "", text)
    return re.sub(r"\s+", " ", text).strip().rstrip(".:").strip()


def named(text: str, roles: str) -> str:
    """{0}, {1}… become {item}, {goal}… A count the save does not have goes away together with its brackets."""
    names = roles.split()
    if "-" in names:
        at = names.index("-")
        text = re.sub(rf"\s*[(（]?\s*\{{{at}\}}\s*/\s*\{{{at + 1}\}}\s*[)）]?", "", text)
    if "icon" in names:
        at = names.index("icon")
        icon, name = f"{{{at}}}", f"{{{at - 1}}}"
        if name in text:
            text = text.replace(f" x {icon}", "").replace(f"{icon} x", "").replace(icon, "")
        text = text.replace(icon, name)
    for at, name in enumerate(names):
        text = text.replace(f"{{{at}}}", f"{{{name}}}")
    text = plain(text)
    return text + ")" * (text.count("(") - text.count(")"))


def generate(folder: Path) -> dict:
    data = folder / "Cult Of The Lamb_Data"
    resources, dll = (data / "resources.assets").read_bytes(), data / "Managed/Assembly-CSharp.dll"
    texts, code, lists = terms(resources), Code(dll), objects(data)

    def names(prefix, enum, suffix="") -> dict:
        found = {}
        for member, number in enum.items():
            row = {language: plain(text) for language, text in (texts.get(prefix + member + suffix) or {}).items()}
            if row.get("en") and "{" not in "".join(row.values()):
                found[str(number)] = row
        return found

    words = {}
    for key, entry in WORDS.items():
        if isinstance(entry, dict):
            words[key] = entry
        else:
            words[key] = {language: plain(text) for language, text in texts[entry[0]].items()}
            if entry[1]:
                words[key]["uk"] = entry[1]

    items = code.enum("InventoryItem", "ITEM_TYPE")
    cards = code.enum("TarotCards", "Card")
    relics = code.enum("RelicType", "RelicType")
    robes = code.enum("FollowerClothingType", "FollowerClothingType")
    weapons = code.enum("EquipmentType", "EquipmentType")
    upgrades = code.enum("UpgradeSystem", "Type")

    quests = {}
    for key, (term, roles) in QUESTS.items():
        quests[key] = {language: named(text, roles) for language, text in texts[term].items()}
    # "Clean Rubble (2/5)": the game puts this sentence together in the code.
    quests["clean"] = {language: plain(text) + " {structure} ({done}/{goal})" for language, text in texts["Interactions/Clean"].items()}
    enums = {"animal": items, "unlock": upgrades, "ritual": upgrades,
             "cursed": code.enum("Thought", "Thought"),
             "children": code.enum("Objectives_FindChildren", "ChildLocation"),
             "custom": code.enum("Objectives", "CustomQuestTypes")}
    for key, (prefix, roles) in FAMILIES.items():
        family = {}
        for member, number in enums[key].items():
            row = {language: named(text, roles) for language, text in (texts.get(prefix + member) or {}).items()}
            # What is left in {0} is a follower, an animal or the seller the player has named: those stay in the save.
            if row.get("en") and member not in PICTURE_FOR_A_WORD and not re.search(r"\{\d", " ".join(row.values())):
                family[str(number)] = row
        quests[key] = family
    keeper, back = texts["NAMES/MysticShopSellerDefault"], enums["custom"]["MysticShopReturn"]
    quests["custom"][str(back)] = {language: plain(text.replace("{0}", keeper.get(language) or keeper["en"]))
                                   for language, text in texts["Objectives/Custom/MysticShopReturn"].items()}

    legendary = {}
    for member, number in weapons.items():
        kind = LEGENDARY.get(member.removesuffix("_Legendary")) if member.endswith("_Legendary") else None
        if kind:
            legendary[str(number)] = [{language: plain(text) for language, text in texts[term].items()}
                                      for term in (f"Objectives/GroupTitles/Legendary{kind}", f"UpgradeSystem/{member}/Name")]

    coop, dlc_cards = (code.members("TarotCards", name, cards) for name in ("CoopCards", "MajorDLCCards"))
    fleeces = code.fleeces()
    doctrines = code.doctrines()
    unique = {}
    for title, place, hidden, skin in lists["forms"]:
        unique.setdefault((place, title), (skin, hidden))
    by_place = {}
    for (place, _), (skin, hidden) in unique.items():
        by_place.setdefault(place, []).append([skin, int(hidden)])
    keys = code.keys()
    return {
        "_source": {"game": "Cult of the Lamb, Steam 1313140",
                    "files": {f"Cult Of The Lamb_Data/{name}": hashlib.sha256(blob).hexdigest() for name, blob in
                              (("resources.assets", resources), ("Managed/Assembly-CSharp.dll", dll.read_bytes()))},
                    "texts": "I2Languages", "fallbacks": {"uk": "en"}},
        "word": words,
        "keys": {name: keys[name] for name in FIELDS},
        "lists": {
            "tarot": sorted(set(code.members("DataManager", "AllTrinkets", cards)) - {*coop, *dlc_cards}),
            "tarot_dlc": sorted(dlc_cards), "tarot_coop": sorted(coop), "tarot_coop_sign": cards["CoopBetterApart"],
            "relics": sorted(set(lists["relics"]) - set(code.members("EquipmentManager", "CoopRelics", relics))),
            "relics_coop": sorted(code.members("EquipmentManager", "CoopRelics", relics)),
            "relics_coop_sign": relics["DamageEye_Coop"],
            "robes": sorted(number for number, pack, woolhaven in lists["robes"] if not pack and not woolhaven),
            "robes_dlc": sorted(number for number, _, woolhaven in lists["robes"] if woolhaven),
            "forms": [row for place in range(5) for row in by_place.get(place, [])],
            "forms_dlc": [row for place in (7, 8, 9) for row in by_place.get(place, [])],
            "fleeces": fleeces[0], "fleeces_dlc": fleeces[1],
            "lore": code.lore(),
            "doctrines": sorted({number for name in DOCTRINES for number in doctrines[name]}),
            "doctrines_dlc": sorted(doctrines["Winter"]),
        },
        "fleece": names("TarotCards/", code.enum("PlayerFleeceManager", "FleeceType"), "/Name"),
        "quest": quests,
        "group": {term: {language: plain(text) for language, text in row.items()} for term, row in texts.items()
                  if term.startswith("Objectives/GroupTitles/") and "{" not in "".join(row.values()) and row.get("en")},
        "npc": {term: {language: plain(text) for language, text in row.items()} for term, row in texts.items()
                if term.startswith("NAMES/") and not term.startswith("NAMES/Places/") and "{" not in "".join(row.values())
                and row.get("en")},
        "place": names("NAMES/Places/", code.enum("FollowerLocation", "FollowerLocation")),
        "structure": names("Structures/", code.enum("StructureBrain", "TYPES")),
        "item": names("Inventory/", items),
        "meal": names("CookingData/", items, "/Name"),
        "relic": names("Relics/", relics),
        "robe": names("Clothing/", robes, "/Name"),
        "legendary": legendary,
        "decoration": {str(number): DECORATIONS[member] for member, number in
                       code.enum("Objectives_PlaceStructure", "DecorationType").items() if member in DECORATIONS},
        "keeper_quest": back,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path, help="the folder of the installed game")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    table = generate(options.game)
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_text(json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print({key: len(value) for key, value in table.items() if isinstance(value, dict)}, options.output.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
