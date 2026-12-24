"""Builds plugin/py_modules/ddsaves/data/nine_sols.json from an installed Nine Sols.

    python games/nine_sols/tables.py "<library>/steamapps/common/Nine Sols"

Needs UnityPy (a maintainer tool, the plugin itself does not use it). The data of the game
lie in one Unity file, not encrypted but without descriptions of the fields, so every object
is read here in the order in which the classes of Assembly-CSharp.dll declare them.

What is taken:
  zones        the title of every scene, and for a room without a map of its own the zone
               whose map counts it (GameLevelMapData.ZDoorMaps)
  nodes        the titles of the root nodes: the game shows one when a scene has no map data
  maps         what the map of a zone counts: mini-bosses, resources, information, by the
               tags of MapDescriptionPanel, and the chip that makes the numbers visible
  collections  Sol Seals, jades, skills of the skill tree, arrows, database, poisons
  words        texts of the game in seven languages

The script stops when the numbers stop matching what the achievements of the game ask for.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "plugin/py_modules/ddsaves/data/nine_sols.json"
LANGUAGES = {"en": "en-US", "ru": "ru", "uk": "uk", "de": "de-DE", "es": "es-ES", "pt-br": "pt-BR", "zh-cn": "zh-CN"}

# The three counters of the map panel, in its order, by the tag each of them shows.
KINDS = {"0_VariableTag_王": "mini_bosses", "2_VariableTag_掉落物": "resources", "5_VariableTag_資訊點": "information"}
# Collections of the game, by the name of the object that holds the list.
COLLECTIONS = {
    "seals": ("王璽Collection", "ItemData"),
    "jades": ("0_JadeDataCollection", "JadeData"),
    "skills": ("AllSkillNodeDataCollection_正式版(成就統計用)", "SkillNodeData"),
    "arrows": ("(Arrow) PlayerWeaponDataCollection", "PlayerWeaponData"),
    "characters": ("Encyclopedia_Character", "EncyclopediaItem"),
    "objects": ("Encyclopedia_Obj", "EncyclopediaItem"),
    "poisons": ("0_ShinNon_ReceiveItemDataCollection", "ReceiveItemData"),
}
DATA = "NineSols_Data/data.unity3d"
EXPECTED = {"mini_bosses": 13, "resources": 150, "information": 46, "seals": 8, "jades": 28, "skills": 36,
            "arrows": 9, "characters": 29, "objects": 45, "poisons": 15}
CLASSES = {"GameLevelMapData", "GameLevelMapData_VaraibleTagType", "ScriptableDataBool", "LanguageSourceAsset",
           "ItemDataCollection", "JadeDataCollection", "SkillNodeDataCollection", "PlayerWeaponDataCollection",
           "EncyclopediaCollection", "ReceiveItemDataCollection", "TeleportPointData", "PlayerDeadRecord"} | {kind for _, kind in COLLECTIONS.values()}

# Texts of the game used as they are.
TERMS = {
    "level": "UI_System/PlayerLevelPrefixText", "skill_points": "UI_System/SkillTree_SkillPoint",
    "jin": "UI_System/MoneyHolding", "skills": "UI_System/MenuTab_Button_Skill", "jades": "UI_System/MenuTab_Button_Jade",
    "database": "UI_System/MenuTab_Button_Pedia", "status": "UI_System/MenuTab_Button_Status", "seal": "Inventory/TypeTitle_Authority",
    "battle_memories": "Challenge/Challenge_BossMemory_Title",
}
# Words that the game has only inside sentences: checked against those sentences below.
WORDS = {
    "new_kunlun": {"en": "New Kunlun", "ru": "Новый Куньлунь", "uk": "Новий Куньлунь", "de": "New Kunlun",
                   "es": "Nueva Kunlun", "pt-br": "Nova Kunlun", "zh-cn": "新昆仑"},
    "seals": {"en": "Sol Seals", "ru": "Печати Солов", "uk": "Печатки Солів", "de": "Sol-Siegel",
              "es": "Sellos Sol", "pt-br": "Selos Sol", "zh-cn": "王玺"},
    "mini_bosses": {"en": "Minibosses", "ru": "Мини-боссы", "uk": "Мінібоси", "de": "Minibosse",
                    "es": "Minijefes", "pt-br": "Mini-chefes", "zh-cn": "小头目"},
    "resources": {"en": "Resources", "ru": "Ресурсы", "uk": "Ресурси", "de": "Ressourcen",
                  "es": "Recursos", "pt-br": "Recursos", "zh-cn": "物资"},
    "information": {"en": "Information", "ru": "Информация", "uk": "Інформація", "de": "Informationen",
                    "es": "Información", "pt-br": "Informações", "zh-cn": "资讯"},
    "arrows": {"en": "Arrows", "ru": "Стрелы", "uk": "Стріли", "de": "Pfeile",
               "es": "Flechas", "pt-br": "Flechas", "zh-cn": "箭矢"},
    "poisons": {"en": "Poisons", "ru": "Яды", "uk": "Отрути", "de": "Gifte",
                "es": "Venenos", "pt-br": "Venenos", "zh-cn": "毒物"},
}
PROOF = {
    "new_kunlun": ("AG_S2/M301_AG_S2_易公奪取所有權限_Chat11", 14),
    "mini_bosses": ("Achievements/NEW_ACHIEVEMENT_3_0_DESC", 5),
    "resources": ("Achievements/NEW_ACHIEVEMENT_1_28_DESC", 6),
    "information": ("Achievements/NEW_ACHIEVEMENT_1_28_DESC", 6),
    "seals": ("Inventory/TypeTitle_Authority", 3),
    "arrows": ("Inventory/TypeTitle_Arrow", 4),
    "poisons": ("Inventory/TypeTitle_Toxin", 2),
}
# Sentences of the card itself, our own words around the names of the game.
OWN = {
    "dropped": {"en": "Lost at the last death: {place}", "ru": "Осталось после смерти: {place}",
                "uk": "Залишилося після смерті: {place}", "de": "Beim letzten Tod verloren: {place}",
                "es": "Perdido al morir: {place}", "pt-br": "Perdido ao morrer: {place}", "zh-cn": "死亡后遗落于：{place}"},
    "left_here": {"en": "Left in this area: {what}", "ru": "Осталось в этой зоне: {what}",
                  "uk": "Лишилося в цій зоні: {what}", "de": "Noch offen in diesem Gebiet: {what}",
                  "es": "Queda en esta zona: {what}", "pt-br": "Falta nesta área: {what}", "zh-cn": "此区域还剩：{what}"},
}


class Raw:
    """The bytes of one object, read field by field. Everything is aligned to four bytes."""

    def __init__(self, data, file, externals):
        self.data, self.at, self.file, self.externals = data, 0, file, externals

    def int(self):
        value = struct.unpack_from("<i", self.data, self.at)[0]
        self.at += 4
        return value

    def bool(self):
        value = self.data[self.at]
        if value > 1:
            raise ValueError("not a bool at %d" % self.at)
        self.at += 4
        return bool(value)

    def text(self):
        size = self.int()
        if not 0 <= size <= len(self.data) - self.at:
            raise ValueError("not a text at %d" % self.at)
        value = self.data[self.at:self.at + size].decode("utf-8")
        self.at += (size + 3) // 4 * 4
        return value

    def link(self):
        file, path = struct.unpack_from("<iq", self.data, self.at)
        self.at += 12
        return ((self.file if file == 0 else self.externals[file - 1]), path) if path else None

    def list(self, item):
        size = self.int()
        if not 0 <= size <= len(self.data):
            raise ValueError("not a list at %d" % self.at)
        return [item() for _ in range(size)]

    def skip(self, words):
        self.at += 4 * words

    def term(self):
        """LocalizedString: the key of the text, five service fields and two spare texts."""
        key = self.text()
        self.skip(4)
        spare = self.text()
        self.text()
        return key or spare

    def head(self):
        """MonoBehaviour: owner, enabled, script and the name of the object."""
        self.link(), self.bool(), self.link()
        return self.text()

    def flag(self):
        """GameFlagBase: the name of the object and the id under which it is saved."""
        name, ident = self.head(), self.text()
        self.int()
        return name, ident + self.kind          # GameFlagBase.FinalSaveID


def load(game):
    import UnityPy
    env = UnityPy.load(str(game / DATA))
    scripts = {}
    for item in env.objects:
        if item.type.name == "MonoScript":
            scripts[(item.assets_file.name.lower(), item.path_id)] = item.read().m_ClassName
    found = {}
    for item in env.objects:
        if item.type.name != "MonoBehaviour":
            continue
        data = item.get_raw_data()
        if len(data) < 32:
            continue
        file = item.assets_file
        externals = [other.name.lower() for other in file.externals]
        raw = Raw(bytes(data), file.name.lower(), externals)
        raw.at = 16
        raw.kind = scripts.get(raw.link())
        if raw.kind in CLASSES:
            raw.at = 0
            found.setdefault(raw.kind, {})[(file.name.lower(), item.path_id)] = raw
    return found


def texts(raw):
    raw.head()
    raw.skip(3)

    def one():
        key = raw.text()
        raw.int()
        values = raw.list(raw.text)
        size = raw.int()
        raw.at += (size + 3) // 4 * 4
        raw.list(raw.text)
        return key, values
    terms = dict(raw.list(one))
    raw.skip(2)
    raw.text()

    def language():
        raw.text()
        code = raw.text()
        raw.skip(1)
        return code
    codes = raw.list(language)
    place = {lang: codes.index(code) for lang, code in LANGUAGES.items()}
    return {key: {lang: values[at].strip() for lang, at in place.items()} for key, values in terms.items()}


def level(raw):
    name, ident = raw.flag()
    title, scene, hidden = raw.term(), raw.text(), raw.bool()
    raw.skip(1 + 1 + 3 + 3)                     # ShowAllInterestPoint, CullingBudget, Unlocked, InfoAnimated
    raw.skip(8 + 4 + 2 + 4 + 4)                 # numbers of the picture of the map
    raw.text(), raw.text(), raw.text()          # minimapLevelSkinRef
    chip = raw.link()
    raw.list(raw.link), raw.list(raw.link)      # points of interest, root nodes
    counted = raw.list(lambda: (raw.link(), raw.list(lambda: (raw.skip(3), raw.link())[1])))
    return {"name": name, "id": ident, "title": title, "scene": scene, "hidden": hidden, "chip": chip,
            "counted": counted, "rooms": raw.list(raw.link)}


def node(raw):
    """TeleportPointData: the title comes right after the flags of GameFlagDescriptable."""
    _, ident = raw.flag()
    raw.skip(3 + 3 + 1 + 3 + 3 + 1)
    return ident, raw.term()


def collection(raw):
    name, _ = raw.flag()
    raw.skip(1 + 3)                             # IsDisplayingNotAcquiredItems, index
    return name, raw.list(raw.link)


def build(game):
    found = load(game)
    language = texts(next(iter(found["LanguageSourceAsset"].values())))
    ids = {key: raw.flag()[1] for kind in {k for _, k in COLLECTIONS.values()} | {"ScriptableDataBool"}
           for key, raw in found[kind].items()}
    tags = {key: KINDS.get(raw.head()) for key, raw in found["GameLevelMapData_VaraibleTagType"].items()}
    levels = {key: level(raw) for key, raw in found["GameLevelMapData"].items()}

    names, zones, nodes, maps, owner = [], {}, {}, {}, {}

    def name(title):
        if title not in names:
            names.append(title)
        return names.index(title)
    for key, item in levels.items():
        title = language.get(item["title"])
        if not title or not title["en"] or item["hidden"] or not item["chip"]:
            continue
        counts = {kind: [] for kind in KINDS.values()}
        for part in [key] + [room for room in item["rooms"] if room in levels]:
            owner.setdefault(part, item["id"])
            for tag, flags in levels[part]["counted"]:
                if tags.get(tag):
                    counts[tags[tag]] += [ids[flag] for flag in flags if flag]
        maps[item["id"]] = dict(chip=ids[item["chip"]], **{kind: rows for kind, rows in counts.items() if rows})
    for key, item in levels.items():
        title = language.get(item["title"])
        if not title or not title["en"]:
            continue
        zones[item["id"]] = {"name": name(title), "scene": item["scene"]}
        if key in owner:
            zones[item["id"]]["map"] = owner[key]
    for ident, term in map(node, found["TeleportPointData"].values()):
        title = language.get(term)
        if title and title["en"]:
            nodes[ident] = name(title)
    record, = {raw.flag()[1] for raw in found["PlayerDeadRecord"].values()}

    lists = {}
    by_name = {}
    for kind in CLASSES:
        if kind.endswith("Collection"):
            by_name.update(collection(raw) for raw in found[kind].values())
    for key, (name, _) in COLLECTIONS.items():
        lists[key] = [ids[item] for item in by_name[name]]

    totals = {kind: len({flag for row in maps.values() for flag in row.get(kind, ())}) for kind in KINDS.values()}
    totals.update((key, len(set(rows))) for key, rows in lists.items())
    if totals != EXPECTED:
        raise SystemExit("the game counts something else now: %r" % {k: v for k, v in totals.items() if v != EXPECTED[k]})
    for kind in KINDS.values():
        rows = [flag for row in maps.values() for flag in row.get(kind, ())]
        if len(rows) != len(set(rows)):
            raise SystemExit("two zones count the same thing: " + kind)

    word = {key: language[term] for key, term in TERMS.items()}
    for key, (term, size) in PROOF.items():
        for lang, own in WORDS[key].items():
            said = language[term][lang].lower().replace("\u00a0", " ")
            if own.lower()[:size if lang != "zh-cn" else 2] not in said:
                raise SystemExit("%s in %s is not a word of the game: %r not in %r" % (key, lang, own, said))
    word.update(WORDS)
    word.pop("seal")
    word.update(OWN)
    with (game / DATA).open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {"_source": {"game": "Nine Sols", "file": DATA, "sha256": digest, "objects": "GameLevelMapData, collections, I2 Localization"},
            "names": names, "zones": zones, "nodes": nodes, "maps": maps, "lists": lists, "dropped": record, "word": word}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    table = build(Path(sys.argv[1]))
    OUT.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print(OUT.name, OUT.stat().st_size, "bytes;", len(table["zones"]), "scenes,", len(table["maps"]), "maps,",
          len(table["names"]), "names")


if __name__ == "__main__":
    main()
