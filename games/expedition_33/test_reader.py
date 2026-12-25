"""Clair Obscur: Expedition 33: saves put together here field by field, and the numbers of thirteen real ones."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
from ddsaves import expedition_33 as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("expedition_33")
STEPS = [step for step, _, _ in TABLE["objectives"]]
STATUS = TABLE["status"]
STAGES = HERE / "stages"


def story(done, *started):
    """The steps of the story: the first `done` are over, those of `started` (their numbers from 1) are going on."""
    state = ["Completed" if n <= done else "Started" if n in started else "NotStarted" for n in range(1, len(STEPS) + 1)]
    return ["Main_GoldenPath", {"ObjectivesStatus": [[step, STATUS[word]] for step, word in zip(STEPS, state)], "QuestStatus": STATUS["Started"]}]


def quest(name, status, **steps):
    return [name, {"QuestStatus": STATUS[status], "ObjectivesStatus": [[step, STATUS[word]] for step, word in steps.items()]}]


def person(name, level, **more):
    return [name, {"CharacterHardcodedName": name, "CurrentLevel": level, **more}]


def rest(level, point):
    return {"LevelAssetName": level, "SpawnPointTag": {"TagName": "Level.SpawnPoint." + point}}


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "EXPEDITION_0.sav"
        self.path.write_bytes(b"GVAS")
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, CONTINUE_LANG=code)
        change.start()
        self.addCleanup(change.stop)

    def card(self, quests=(), **save):
        save = {"MapToLoad": "Level_Goblu_Main_V5", "QuestStatuses": [story(2, 3), *quests], **save}
        with patch.object(reader.gvas, "read", return_value={"props": save}):
            return reader.read(self.path)

    def shown(self, card):
        cells = {cell["key"]: cell["value"] or cell["done"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["place"], card["facts"], card.get("proven"), card.get("source_path")), (None, [], None, None))


class Place(Case):
    def test_the_rest_point_belongs_to_the_map(self):
        goblu, meadows = "Level_Goblu_Main_V5", "Level_SpringMeadows_Main_V2"
        for save, line in (({"MapToLoad": goblu, "LastUsedSavePoint": rest(goblu, "Goblu.CrulerCave")}, "Flying Waters - Coral Cave"),
                           ({"MapToLoad": goblu, "LastUsedSavePoint": rest(meadows, "SpringMeadows.GrandArea")}, "Flying Waters"),
                           ({"MapToLoad": goblu, "LastUsedSavePoint": rest(goblu, "Goblu.NewCorner")}, "Flying Waters"),
                           ({"MapToLoad": goblu}, "Flying Waters"),
                           ({"MapToLoad": "Level_MonocoStation", "LastUsedSavePoint": rest("Level_MonocoStation", "MonocoStation.InsideStation")},
                            "Monoco's Station"),
                           ({"MapToLoad": "Level_Of_A_Later_Version"}, None), ({"MapToLoad": None}, None)):
            with self.subTest(line=line):
                card = self.card(**save)
                self.assertEqual((card["place"], "place" in card["proven"]), (line, line is not None))


class Story(Case):
    def test_the_task_and_the_act(self):
        for quests, act, task, stage in ((story(0, 1), "Act I", "Prepare for the Expedition", "stage 1 of 17"),
                                         (story(5, 6), "Act I", "Find and recruit the legendary Esquie at Esquie's Nest", "stage 6 of 17"),
                                         (story(7, 8), "Act II", "Go through the Forgotten Battlefield to continue to the Monolith", "stage 8 of 17"),
                                         (story(14, 15), "Act II", None, "stage 15 of 17"),        # the game says only "..." here
                                         (story(0), None, None, "stage 1 of 17")):
            with self.subTest(stage=stage, act=act):
                card = self.card(QuestStatuses=[quests])
                self.assertEqual((card["chapter"], self.shown(card)["story"]), (act, stage))
                self.assertEqual((card["objective"] or "")[:len(task or "")], task or "")
                self.assertEqual((card["progress"].get("objective_desc"), "objective" in card["proven"]), (card["objective"], task is not None))

    def test_an_older_step_that_never_ended(self):
        """Step 4 stays started when the story goes on without it."""
        quests = story(6, 7)
        quests[1]["ObjectivesStatus"][3][1] = STATUS["Started"]
        card = self.card(QuestStatuses=[quests])
        self.assertTrue(card["objective"].startswith("Cross the Stone Wave Cliffs"))
        self.assertEqual(self.shown(card)["story"], "stage 7 of 17")

    def test_the_endings(self):
        for step, line in (("EpilogueMaelle", "Epilogue: A Life to Paint"), ("EpilogueVerso", "Epilogue: A Life to Love"), (None, "Epilogue")):
            with self.subTest(line=line):
                ends = {name: "Completed" if name == step else "NotStarted" for name in ("EpilogueMaelle", "EpilogueVerso")}
                card = self.card(QuestStatuses=[story(17), quest("MainPath_Epîlogue", "Started", **ends)])
                self.assertEqual((card["chapter"], card["objective"], self.shown(card)["story"]), (line, None, "Story completed"))

    def test_other_steps_are_not_guessed(self):
        quests = story(3, 4)
        quests[1]["ObjectivesStatus"].append(["18_AfterEverything", STATUS["NotStarted"]])
        self.refused(self.card(QuestStatuses=[quests]))
        self.refused(self.card(QuestStatuses=[]))


class Party(Case):
    def test_who_walks_with_the_player_comes_first(self):
        card = self.card(CharactersCollection=[person("Frey", 9), person("Lune", 8), person("Maelle", 10), person("Guest", 3)],
                         CurrentParty=[{"CharacterHardcodedName": "Maelle"}, {"CharacterHardcodedName": "Guest"}])
        people = card["facts"][0]["groups"][0]["people"]
        self.assertEqual([(cell["key"], cell["name"], cell["value"]) for cell in people],
                         [("maelle", "Maelle", "10"), ("frey", "Gustave", "9"), ("lune", "Lune", "8")])

    def test_the_one_who_has_left(self):
        self.assertEqual(self.shown(self.card(CharactersCollection=[person("Frey", 9, IsExcluded=True), person("Verso", 14)]))["verso"], "14")
        self.assertNotIn("frey", self.shown(self.card(CharactersCollection=[person("Frey", 9, IsExcluded=True), person("Verso", 14)])))

    def test_friends(self):
        levels = [[key, 7 if who == "Esquie" else 0] for key, (who, _) in TABLE["friends"].items()] + [["E_CharacterList::NewEnumerator3", 2]]
        self.assertEqual({key: value for key, value in self.shown(self.card(Relationship_Level=levels)).items() if key.endswith("_friend")},
                         {"esquie_friend": "7/7"})


class Counters(Case):
    def test_all_there_is(self):
        rules = TABLE["counters"]
        bag = {item: 1 for key in ("journals", "records") for item in rules[key]["items"]} | {rules["gestrals"]["item"]: 9}
        bag |= {ways[-1]: 1 for ways in rules["beach"]["prizes"]}
        card = self.card([quest(name, "Failed" if n % 2 else "Completed") for n, name in enumerate(rules["nevrons"]["quests"])],
                         InventoryItems=[[item, amount] for item, amount in bag.items()],
                         CharactersCollection=[person("Monoco", 20, UnlockedSkills=[f"Skill{n}" for n in range(49)])])
        self.assertEqual({key: self.shown(card)[key] for key in reader.COUNTERS},
                         {"journals": "49/49", "records": "33/33", "gestrals": "9/9", "nevrons": "10/10", "beach": "5/5", "feet": "49/49"})

    def test_what_does_not_count(self):
        """A thing that was given away, a quest that is not over, the second prize of the same game."""
        rules = TABLE["counters"]
        game = next(ways for ways in rules["beach"]["prizes"] if len(ways) == 2)
        card = self.card([quest(rules["nevrons"]["quests"][0], "Started"), quest("Nevron_OfALaterVersion", "Completed")],
                         InventoryItems=[[rules["journals"]["items"][0], 0], [rules["journals"]["items"][1], 1], ["Journal_New", 1], *([way, 1] for way in game)])
        self.assertEqual({key: card["progress"][key] for key in reader.COUNTERS},
                         {"journals": 1, "records": 0, "gestrals": 0, "nevrons": 0, "beach": 1, "feet": 0})
        self.assertLessEqual({*reader.COUNTERS, "pictos", "weapons"}, set(card["proven"]))

    def test_what_esquie_can_do(self):
        swim, fly = TABLE["esquie"]["swim"], TABLE["esquie"]["fly"]
        esquie = next(key for key, (who, _) in TABLE["friends"].items() if who == "Esquie")
        for learnt, level, row in (([], 5, None), ([swim], 0, (1, 0, 0, 0)), ([swim, fly], 6, (1, 0, 1, 1))):
            with self.subTest(row=row):
                card = self.card(ExplorationProgression={"WorldMapCapacities": learnt}, Relationship_Level=[[esquie, level]])
                cells = [(cell["done"], cell["total"], cell["value"]) for fact in card["facts"] if fact["id"] == "esquie"
                         for cell in fact["groups"][0]["people"]]
                self.assertEqual(cells, [(done, 1, "") for done in row or ()])

    def test_the_other_numbers(self):
        owned = {key: items[0] for key, items in TABLE["owned"].items()}
        card = self.card(Gold=12047, FinishedGameCount=2, TimePlayed=34567.8, InventoryItems=[[owned["pictos"], 1], [owned["weapons"], 1]])
        self.assertEqual(self.shown(card), {"story": "stage 3 of 17", "chroma": "12,047", "pictos": "1", "weapons": "1", "new_game": "2",
                                            "play_time": "9 h 36 min"})
        self.assertNotIn("new_game", self.card()["progress"])
        self.assertNotIn("play_time", self.card(TimePlayed=20)["progress"])


class Files(Case):
    def test_every_language(self):
        expected = {"en": ("Flying Waters", "Act I", "Find Maelle", "Chroma"), "ru": ("Парящие воды", "Акт I", "Найдите Маэль", "Хрома"),
                    "uk": ("Летючі води", "Дія I", "Відшукайте Маєль", "Хрома"), "de": ("Fliegende Wässer", "1. Akt", "Finde Maelle", "Chroma"),
                    "es": ("Aguas voladoras", "Acto I", "Encuentra a Maelle", "Croma"),
                    "pt-br": ("Águas Flutuantes", "Ato I", "Encontre Maelle", "Chroma"), "zh-cn": ("飞流域", "第一幕", "前往飞流域", "源色")}
        self.assertEqual(set(expected), set(LANGUAGES))
        for code, (place, act, task, chroma) in expected.items():
            with self.subTest(language=code):
                self.language(code)
                card = self.card(Gold=5)
                label = next(fact["label"] for fact in card["facts"] if fact["id"] == "chroma")
                self.assertEqual((card["place"], card["chapter"], card["objective"][:len(task)], label), (place, act, task, chroma))

    def test_damage(self):
        for save in ({"Gold": -5}, {"Gold": "many"}, {"InventoryItems": [["LostGestral", True]]}, {"InventoryItems": 7},
                     {"CharactersCollection": [["Lune", 3]]}, {"Relationship_Level": "x"}, {"LastUsedSavePoint": "here"}):
            with self.subTest(save=save):
                self.refused(self.card(**save))
        for raw in (b"", b"GVAS", b"x" * 500):
            self.path.write_bytes(raw)
            self.refused(reader.read(self.path))

    def test_names_of_the_files(self):
        for name, fits in (("EXPEDITION_0.sav", True), ("EXPEDITION_12.sav", True), ("EXPEDITION_0_2025_5_19_21_38_0.sav", True),
                           ("SavesContainer.sav", False), ("EXPEDITION_0.sav.bak", False)):
            with self.subTest(name=name):
                folder = self.root / name.replace(".", "_")
                folder.mkdir()
                (folder / name).write_bytes(b"GVAS")
                self.assertEqual((reader.find(folder), reader.find(folder / name)), ((folder / name,) * 2 if fits else (None, None)))

    def test_where_the_game_keeps_them(self):
        folder = self.root / "Sandfall/Saved/SaveGames/1000"
        folder.mkdir(parents=True)
        (folder / "EXPEDITION_1.sav").write_bytes(b"GVAS")
        with patch.dict(os.environ, LOCALAPPDATA=str(self.root)), patch.object(reader, "proton_user", return_value=[]):
            self.assertEqual(reader.find(), folder / "EXPEDITION_1.sav")


class Table(unittest.TestCase):
    def test_the_shipped_table(self):
        self.assertEqual({key: rule["total"] for key, rule in TABLE["counters"].items()},
                         {"journals": 49, "records": 33, "gestrals": 9, "nevrons": 10, "beach": 5, "feet": 49})
        self.assertEqual((len(TABLE["levels"]), len(STEPS), len(TABLE["_source"]["files"])), (66, 17, 32))
        self.assertTrue(all(len(digest) == 64 for digest in TABLE["_source"]["files"].values()))
        for key, words in TABLE["word"].items():
            for language in LANGUAGES:
                with self.subTest(word=key, language=language):
                    self.assertTrue(words.get(language) or words["en"])


@unittest.skipUnless((STAGES / "axapyc_3/EXPEDITION_0.sav").exists(), "the real saves are not on this machine")
class RealSaves(unittest.TestCase):
    ORDER = ("story", "levels", "journals", "records", "gestrals", "nevrons", "beach", "feet", "friends", "esquie", "chroma", "pictos", "weapons")
    ANSWERS = {
        "stage_01_a1_1_1_spring_meadows_start": ("Spring Meadows", "Act I", 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 2550, 0, 1),
        "stage_02_a1_2_1_flying_waters_start": ("The Continent", "Act I", 2, 6, 1, 0, 0, 0, 0, 0, 0, 0, 3971, 4, 4),
        "platapoop_1": ("Hidden Gestral Arena - Entrance", "Act I", 6, 66, 6, 5, 1, 2, 1, 0, 0, 0, 12047, 28, 15),
        "axapyc_3": ("Lumière - Crooked Tower Walkway", "Epilogue: A Life to Love", 17, 374, 32, 16, 4, 5, 1, 22, 22, 3, 615664, 111, 60),
    }

    def test_known_answers(self):
        with patch.dict(os.environ, CONTINUE_LANG="en"):
            for name, answer in self.ANSWERS.items():
                card = reader.read(STAGES / name)
                with self.subTest(stage=name):
                    self.assertEqual((card["place"], card["chapter"], *(card["progress"][key] for key in self.ORDER)), answer)

    def test_the_saves_are_the_ones_of_the_proof(self):
        import hashlib
        doc = json.loads((HERE / "stages.json").read_text(encoding="utf-8"))
        for row in doc["stages"] + doc["cross_checks"]:
            for file, digest in row["sha256"].items():
                self.assertEqual(hashlib.sha256((HERE / row["path"] / file).read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
