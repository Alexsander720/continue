"""Builds plugin/py_modules/ddsaves/data/expedition_33.json from an installed Clair Obscur: Expedition 33.

    pip install pyooz
    python games/expedition_33/tables.py "<library>/steamapps/common/Expedition 33"

tools/unreal_io.py reads the files of the game; none of them is encrypted. What is taken:
  levels       map in the save -> [its name, {rest point: its name}]
  objectives   the steps of the story in order: [name in the save, what to do or null, the act that begins when it is done]
  acts, epilogue, endings
  characters   the expeditioners; friends: who can become closer and up to which level
  esquie       what Esquie can do: the abilities on the map and the level of friendship the last one takes
  counters     what the card counts. How many there are is read from the conditions of the game's own achievements:
               a number of items of one kind, a number of skills, quests that are completed or failed, prizes won
  owned        the kinds of items the card counts without a total: the game does not say how many there are
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Bytes, Files, Pak, texts  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/expedition_33.json"
PAKS = "Sandfall/Content/Paks"
LANGUAGES = {"en": "en-US", "ru": "ru", "uk": "uk", "de": "de", "es": "es", "pt-br": "pt-BR", "zh-cn": "zh-Hans"}
DATA = "/Game/Gameplay/"
ITEMS = ("/Game/jRPGTemplate/Datatables/DT_jRPG_Items", "/Game/jRPGTemplate/Datatables/DT_MusicRecords",
         "/Game/Narrative/ExpeditionersJournals/DT_Items_Journals")
TITLES = DATA + "UI/Sequencer/Widget/TitleWidget/DT_SequencerTitleWidgetParameters"
PARTY = ("Frey", "Lune", "Maelle", "Sciel", "Verso", "Monoco")
MENU, ACHIEVEMENT = "ST_UI_GameMenu", "ST_Achievement"
WORDS = {
    "level": (MENU, "ST_GM_LEVEL"), "new_game": (MENU, "ST_GM_FLAG_NGP"), "pictos": (MENU, "ST_GM_PICTOS"),
    "weapons": (MENU, "ST_GM_INVENTORY_FILTER_WEAPONS"), "chroma": ("ST_Items", "ITEM_Chroma_Name"),
    "esquie": ("ST_Characters_Name", "Chara_Name_ESQUIE"),
    "swim": (MENU, "ST_GM_NOTIFICATION_ESQUIE_ABILITY_SWIM"), "coral": (MENU, "ST_GM_NOTIFICATION_ESQUIE_ABILITY_SWIM_UPGRADE"),
    "fly": (MENU, "ST_GM_NOTIFICATION_ESQUIE_ABILITY_FLY"), "dive": (MENU, "ST_GM_NOTIFICATION_ESQUIE_ABILITY_UNDERWATER"),
    "journals": ("ST_Tutorial_Cards", "CARD_ExpeditionOverview_2_Title"),
    "gestrals": (ACHIEVEMENT, "ST_Achievement_LostGestrals_Name"), "beach": (ACHIEVEMENT, "ST_Achievement_GestralBeach_Name"),
    "feet": (ACHIEVEMENT, "ST_Achievement_AllMonocoSkills_Name"),
}
# The game has no such words by themselves: these are ours, from its sentences.
OURS = {
    "friends": ("Relationships", "Отношения", "Стосунки", "Beziehungen", "Relaciones", "Relacionamentos", "感情"),
    "records": ("Music records", "Музыкальные записи", "Музичні записи", "Musikalben", "Discos", "Canções", "唱片"),
    "nevrons": ("Nevron quests", "Задания невронов", "Завдання невронів", "Nevronen-Quests", "Misiones de los nevrones",
                "Missões dos Nevrons", "经怪任务"),
}
# The files have no Chinese names of the achievements: these are from the list of achievements on Steam.
CHINESE = {"gestrals": "失踪的刷头精", "beach": "横刷冠军", "feet": "腿脚收藏"}


class Words:
    """The texts of the game in the languages of the plugin. A text left out of a language is the same as the English one."""

    def __init__(self, pak):
        self.sums, self._tables = {}, {}
        for language, folder in LANGUAGES.items():
            name = f"Sandfall/Content/Localization/Game/{folder}/Game.locres"
            raw = pak.read(name)
            self.sums[name], self._tables[language] = hashlib.sha256(raw).hexdigest(), texts(raw)

    def __call__(self, table, key):
        found = {language: words.get(table, {}).get(key) for language, words in self._tables.items()}
        assert found["en"], (table, key)
        same = {language: " ".join(text.split()).removesuffix(".").removesuffix("。") for language, text in found.items() if text}
        return {"_i18n": 1, **{language: text for language, text in same.items() if language == "en" or text != same["en"]}}

    def of(self, text):
        return self(text["table"], text["key"])

    def ours(self, key):
        return {"_i18n": 1, **dict(zip(LANGUAGES, OURS[key]))}


class Game:
    def __init__(self, folder):
        paks = Path(folder) / PAKS
        self._boxes = [Files(paks / f"pakchunk{number}-Windows.utoc") for number in (0, 999)]
        self.words, self.sums = Words(Pak(paks / "pakchunk0-Windows.pak")), {}

    def package(self, name):
        for box in self._boxes:
            try:
                found = box.package(name)
            except KeyError:
                continue
            self.sums[found.path] = hashlib.sha256(found.data).hexdigest()
            return found
        raise KeyError(name)

    def table(self, name):
        return self.package(name).table()

    def rule(self, achievement):
        """The conditions of an achievement: [(class of the condition, reader of its fields, the package)]."""
        package = self.package(self.table("/Game/Achievements/Data/DT_Expedition33Achievements")[achievement]["Validator"])
        out = []
        for name, place, size in package.exports:
            file = Bytes(package.data[:place + size], place)
            file.raw(4)
            out.append((name.split("_C_")[0].removeprefix("BP_ConditionChecker_"), file, package))
        return out

    def amount(self, achievement, form):
        """The numbers of a rule that has one condition."""
        _own, (_name, file, package) = self.rule(achievement)
        given = [number for number, has in package.header(file).items() if has]
        assert given[:len(form)] == list(range(len(form))), (achievement, given)
        return file.take(form)


def row(package, file):
    """The name of the row a condition points at: a structure around a DataTableRowHandle of which only the row is written."""
    assert package.header(file) == {0: True} and package.header(file) == {1: True}
    return package.name(file)


def joined(package, file):
    """(all of them are needed, the numbers of the conditions) of a condition made of others."""
    fields = package.header(file)
    every = not (fields.get(0) and file.take("B"))
    inside = []
    for _ in range(file.take("i")):
        assert package.header(file) == {0: True}
        inside.append(file.take("i"))
    return every, inside


def either(rule, leaf):
    """[[ways to get one thing], …]: a list of conditions, some of which may be got in two ways."""
    _name, file, package = rule[1]
    every, parts = joined(package, file)
    assert every
    out = []
    for part in parts:
        name, file, package = rule[part - 1]
        ways = [part]
        if name == "BinaryLogicOperators":
            every, ways = joined(package, file)
            assert not every
        out.append([leaf(*rule[way - 1]) for way in ways])
    return out


def prize(name, file, package):
    assert name == "ItemInInventory" and package.header(file)[0]
    return row(package, file)


def quest(name, file, package):
    assert name == "QuestStatus" and package.header(file) == {0: True, 1: True}
    return row(package, file), file.take("B")


def levels(game):
    out = {}
    for name, level in game.table(DATA + "LevelData/DT_LevelData").items():
        if "table" in level.get("DisplayName", ()) and name != "MainMenu":  # a level of the developers has no text of its own
            points = {tag["TagName"].removeprefix("Level.SpawnPoint."): game.words.of(text) for tag, text in level["SubAreas"] if text}
            assert level["LevelAssetName"] not in out, name
            out[level["LevelAssetName"]] = [game.words.of(level["DisplayName"]), points]
    return out


def objectives(game):
    texts_ = game.table(DATA + "Quests/Data/Main_GoldenPath/DT_Objective_Main_GoldenPath")
    steps = game.table(DATA + "Quests/Data/Main_GoldenPath/DT_MainQuestData")
    assert list(texts_) == list(steps) and [step["StepOnCompleted"] for step in steps.values()] == list(range(1, len(steps) + 1))
    acts = [name for _, (_, name) in sorted(game.package("/Game/Narrative/E_CurrentAct").enumeration().items())]
    assert acts == ["Act1", "Act2", "Act3", "PostGame"], acts
    rows = [(name, game.words.of(texts_[name]["UIData"]["Description"]), steps[name].get("ActOnCompleted", 0)) for name in steps]
    return [[name, text if any(map(str.isalpha, text["en"])) else None, act] for name, text, act in rows]    # one is only "..."


def items(game, kind, subtype=None):
    """Every item of a kind. The kinds are the numbers the conditions of the achievements use."""
    return [name for table in ITEMS for name, item in game.table(table).items()
            if item.get("Item_Type") == kind and subtype in (None, item.get("Item_Subtype"))]


def counters(game, statuses):
    numbers = {}
    for key, achievement in (("journals", "Journals"), ("records", "AllSongs")):
        total, kind, subtype = game.amount(achievement, "iBB")
        numbers[key] = {"items": items(game, kind, subtype), "total": total}
        assert len(numbers[key]["items"]) == total, (key, total)
    _own, (_name, file, package) = game.rule("LostGestrals")
    assert package.header(file) == {0: True, 1: True}
    total = file.take("i")
    numbers["gestrals"] = {"item": row(package, file), "total": total}
    tasks = either(game.rule("NevronQuests"), quest)
    ends = {statuses[status][0] for ways in tasks for _, status in ways}
    assert {statuses[status][1] for ways in tasks for _, status in ways} == {"Completed", "Failed"}
    assert all(len({name for name, _ in ways}) == 1 and len(ways) == 2 for ways in tasks)
    numbers["nevrons"] = {"quests": [ways[0][0] for ways in tasks], "over": sorted(ends), "total": len(tasks)}
    prizes = either(game.rule("GestralBeach"), prize)
    numbers["beach"] = {"prizes": prizes, "total": len(prizes)}
    who, total = game.amount("AllMonocoSkills", "Bi")
    numbers["feet"] = {"skills": who, "total": total}
    return numbers


def build(folder):
    game = Game(folder)
    words = game.words
    names = {name: text["CharacterDisplayName"] for name, text in
             game.table("/Game/jRPGTemplate/Datatables/DT_jRPG_CharacterDefinitions").items()}
    people = game.package(next(name for name in game._boxes[0].names if name.endswith("/E_CharacterList.uasset"))).enumeration()
    statuses = game.package(DATA + "Quests/System/Runtime/E_QuestStatus").enumeration()
    count = counters(game, statuses)
    assert people[count["feet"].pop("skills")][1] == "Monoco"
    friends = {}
    for name in ("Lune", "Maelle", "Sciel", "Monoco", "Esquie"):
        who, level = game.amount(name + "Relationship", "Bi")
        assert people[who][1] == name
        friends[people[who][0]] = [name, level]
    who, dive = game.amount("EsquieUpgrades", "Bi")
    assert people[who][1] == "Esquie"
    abilities = {shown: name for name, shown in game.package(
        DATA + "Exploration/ExplorationCapacities/E_WorldMapExplorationCapacity").enumeration().values()}
    titles = game.table(TITLES)
    word = {key: words(*place) for key, place in WORDS.items()} | {key: words.ours(key) for key in OURS}
    for key, chinese in CHINESE.items():
        word[key].setdefault("zh-cn", chinese)
    table = {
        "word": word,
        "levels": levels(game),
        "objectives": objectives(game),
        "status": {shown: name for name, shown in statuses.values()},
        "acts": [words("ST_UI_Core", f"ST_CORE_NARRATIVE_ACT_{number}") for number in ("ONE", "TWO", "THREE")],
        "epilogue": words.of(titles["EpilogueVersoWins"]["PrimaryTitleText"]),
        "endings": {f"Epilogue{name}": words.of(titles[f"Epilogue{name}Wins"]["SecondaryTitleText"]) for name in ("Maelle", "Verso")},
        "characters": {name: words.of(names[name]) for name in PARTY},
        "friends": friends,
        "esquie": {"swim": abilities["Swim"], "coral": abilities["SwimBoost"], "fly": abilities["Fly"], "dive": dive},
        "counters": count,
        "owned": {"pictos": items(game, 2), "weapons": items(game, 1)},
    }
    return {"_source": {"game": "Clair Obscur: Expedition 33", "appid": 1903340, "files": dict(sorted({**words.sums, **game.sums}.items())),
                        "fallbacks": {}}, **table}


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    table = build(sys.argv[1])
    OUT.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{OUT}: {len(table['levels'])} levels, {len(table['objectives'])} steps of the story, "
          f"{ {key: counter['total'] for key, counter in table['counters'].items()} }, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
