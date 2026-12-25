"""Hades: saves made here value by value, and the numbers of seven real ones."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE.parents[1] / "tests"), str(HERE)]
from ddsaves import _supergiant, hades as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402
from supergiant_saves import save  # noqa: E402

TABLE = table("hades")
TOTAL = TABLE["total"]
STAGES = HERE / "stages"


def home(room="C_Boss01", **run):
    return {"Hero": {"IsDead": True, "Health": 50, "MaxHealth": 50, "LastStands": [{}]}, "EndingRoomName": room, "RunDepthCache": 30, "Money": 99, **run}


def underway(chamber=24, weapon="SwordWeapon", traits=(), **run):
    hero = {"IsDead": False, "Health": 61.4, "MaxHealth": 150, "LastStands": [{"Icon": "x"}, {"Icon": "y"}],
            "Weapons": {"RushWeapon": True, weapon: True}, "Traits": [{"Name": name} for name in traits]}
    return {"Hero": hero, "RunDepthCache": chamber, "Money": 1240, **run}


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "Profile1.sav"
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, CONTINUE_LANG=code)
        change.start()
        self.addCleanup(change.stop)

    def card(self, run=None, *, runs=30, heat=0, location="Location_Home", state=None, **game):
        """`game` is what GameState holds, `state` what lies beside it."""
        whole = {"GameState": game, "CurrentRun": run or home(), **(state or {})}
        self.path.write_bytes(save(16, location, (runs, 8463, heat), whole))
        return reader.read(self.path)

    def shown(self, card):
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["place"], card["facts"], card.get("proven"), card.get("source_path")), (None, [], None, None))


class AtHome(Case):
    def test_how_the_last_attempt_ended(self):
        for room, line in (("C_Boss01", "slain by the Champions of Elysium"), ("D_Boss01", "slain by [redacted] beyond Styx"),
                           ("A_Combat03", "perished in Tartarus"), ("RoomChallenge02", "perished in Erebus")):
            with self.subTest(room=room):
                card = self.card(home(room))
                self.assertEqual((card["place"], card["chapter"]), ("House of Hades", "Escape attempt 31: " + line))
        self.assertEqual(self.card(home("D_Boss01", Cleared=True))["chapter"], "Escape attempt 31: escaped")

    def test_a_room_of_a_later_version(self):
        card = self.card(home("E_Boss07"))
        self.assertEqual((card["place"], card["chapter"], "chapter" in card["proven"]), ("House of Hades", None, False))

    def test_the_weapon_that_was_used(self):
        """The game writes the caches when an attempt ends; the hero at home may already hold another weapon."""
        run = home(WeaponsCache={"RushWeapon": 3, "SwordWeapon": 40}, TraitCache={"SwordCriticalParryTrait": 1, "ZeusWeaponTrait": 2})
        fact = next(fact for fact in self.card(run)["facts"] if fact["id"] == "run_weapon")
        self.assertEqual((fact["label"], fact["value"], fact["picture"]), ("Stygian Blade", "Aspect of Nemesis", "SwordWeapon"))
        fact = next(fact for fact in self.card(home(WeaponsCache={"BowWeapon": 40}))["facts"] if fact["id"] == "run_weapon")
        self.assertEqual((fact["label"], fact["value"], fact["picture"]), ("Weapon", "Heart-Seeking Bow", "BowWeapon"))
        self.assertNotIn("run_weapon", self.shown(self.card(home(WeaponsCache={"RushWeapon": 3}))))

    def test_the_health_of_the_ended_attempt_is_not_shown(self):
        self.assertFalse({"hit_points", "obols", "last_stands", "chamber"} & {*self.shown(self.card()), *self.card()["progress"]})


class InAnAttempt(Case):
    def test_the_lines_and_the_numbers(self):
        card = self.card(underway(traits=("BoonTrait", "SwordCriticalParryTrait")), runs=31, heat=4, location="Location_Elysium")
        self.assertEqual((card["place"], card["chapter"]), ("Elysium", "Escape attempt 32, chamber 24"))
        self.assertEqual(self.shown(card), {"hit_points": "62 / 150", "obols": "1,240", "last_stands": "2", "run_weapon": "Aspect of Nemesis", "heat": "4"})
        self.assertLessEqual({"hit_points", "obols", "last_stands", "chamber"}, set(card["nonmonotonic"]))

    def test_nothing_left(self):
        run = underway()
        run["Hero"]["LastStands"], run["Money"] = [], 0
        self.assertEqual(self.shown(self.card(run)), {"hit_points": "62 / 150", "run_weapon": "Stygian Blade"})

    def test_a_region_of_a_later_version(self):
        card = self.card(underway(), location="Location_Olympus")
        self.assertEqual((card["place"], card["chapter"], "place" in card["proven"]), (None, "Escape attempt 31, chamber 24", False))


class Fates(Case):
    def test_the_next_prophecy(self):
        for status, more, line in (
                ({"CosmeticsSmall": "Unlocked"}, {"CosmeticsAdded": {str(n): True for n in range(31)}}, "Closest prophecy: A Simple Job, 24 / 30"),
                ({"CosmeticsSmall": "Unlocked"}, {}, "Prophecy: A Simple Job"),
                ({"CosmeticsSmall": "Unlocked", "FirstClear": "Complete"}, {}, "A reward is waiting for the prophecy: Is There No Escape?"),
                ({"FirstClear": "CashedOut"}, {}, None), ({}, {}, None)):
            with self.subTest(line=line):
                card = self.card(QuestStatus=status, **more)
                self.assertEqual((card["objective"], card["progress"].get("objective_desc")), (line, line))
                self.assertEqual("objective" in card["proven"], line is not None)

    def test_a_single_step_has_no_fraction(self):
        rows = [{"ids": ["X"], "name": {"en": "One"}, "needs": [[["GameState.TimesCleared", 1]]]}]
        with patch.dict(TABLE, prophecies=rows), patch.object(reader, "table", return_value=TABLE):
            self.assertEqual(self.card(QuestStatus={"X": "Unlocked"}, TimesCleared=1)["objective"], "Closest prophecy: One")


class House(Case):
    def test_an_empty_house(self):
        card = self.card(runs=0)
        self.assertEqual(self.shown(card), {})
        self.assertEqual({card["progress"][kind] for kind in reader.HOUSE}, {0})
        self.assertLessEqual({*reader.HOUSE, *TABLE["resources"], "escapes"}, set(card["proven"]))

    def test_everything_collected(self):
        gifts = {person: {"Value": max(level for who, level in TABLE["keepsakes"] + TABLE["companions"] if who == person)}
                 for person, _ in TABLE["keepsakes"] + TABLE["companions"]}
        unlocks = {weapon: {index: 1 for who, index in TABLE["aspects"] if who == weapon} for weapon in TABLE["weapons"]}
        first, second = ([sides[side] for sides in TABLE["mirror"]] for side in (0, 1))
        quests = {ident: "CashedOut" for row in TABLE["prophecies"] for ident in row["ids"]}
        codex = {"Book": {str(n): {1: {"Unlocked": True}, 2: {}} for n in range(TOTAL["codex"])}}
        card = self.card(state={"CodexStatus": codex}, Gift=gifts, WeaponUnlocks=unlocks, QuestStatus=quests,
                         WeaponsUnlocked=dict.fromkeys(TABLE["weapons"], True), MetaUpgradesSelected=first,
                         MetaUpgrades=dict.fromkeys(first, 1), MetaUpgradeState=dict.fromkeys(second, 1),
                         TotalCaughtFish={str(n): 2 for n in range(TOTAL["fish"])})
        self.assertEqual({key: self.shown(card)[key] for key in reader.HOUSE}, {kind: f"{TOTAL[kind]}/{TOTAL[kind]}" for kind in reader.HOUSE})

    def test_what_does_not_count(self):
        """A gift below the level of the keepsake, an entry seen but not opened, the side of the mirror whose level is an old copy."""
        person, level = TABLE["companions"][0]
        first, second = TABLE["mirror"][0]
        card = self.card(state={"CodexStatus": {"Book": {"Known": {1: {}}, "Bare": True, "Open": {1: {"Unlocked": True}}}, "SelectedChapterName": "Book"}},
                         Gift={person: {"Value": level - 1}}, WeaponUnlocks={"SwordWeapon": {1: 5}},
                         MetaUpgradesSelected=[second], MetaUpgrades={first: 3, second: 0}, MetaUpgradeState={first: 0, second: 4},
                         WeaponsUnlocked={"SwordWeapon": True, "SecretWeapon": True}, TotalCaughtFish={"a": 0, "b": 1})
        self.assertEqual({key: card["progress"][key] for key in reader.HOUSE},
                         {"prophecies": 0, "codex": 1, "keepsakes": 1, "companions": 0, "arms": 1, "aspects": 0, "mirror": 0, "fish": 1})

    def test_the_other_numbers(self):
        card = self.card(heat=2, TimesCleared=9, NumCerberusPettings=14, Resources={"MetaPoints": 1023.0, "SuperGems": 1, "Gems": 0},
                         WeaponRecordsClearTime={"SwordWeapon": 1514.62, "BowWeapon": 1890.2, "BaseWeapon": 5})
        shown = self.shown(card)
        self.assertEqual(shown, {"escapes": "9", "best_time": "25:14", "heat": "2", "petted": "14", "darkness": "1,023", "diamonds": "1"})
        labels = {fact["id"]: fact.get("label") or fact["groups"][0]["label"] for fact in card["facts"]}
        self.assertEqual(labels, {"escapes": "Escapes", "best_time": "Best Time", "heat": "Heat", "petted": "Cerberus petted", "resources": "Resources"})

    def test_every_language(self):
        expected = {"en": ("House of Hades", "Escape attempt 31: slain by the Champions of Elysium", "Closest prophecy: A Simple Job, 24 / 30", "Heat"),
                    "ru": ("Дом Аида", "Попытка побега 31: убит Чемпионами Элизиума", "Ближайшее пророчество: Простая работа, 24 / 30", "Пекло"),
                    "uk": ("House of Hades", "Спроба втечі 31: поразка, Elysium", "Найближче пророцтво: A Simple Job, 24 / 30", "Жар"),
                    "de": ("Das Haus des Hades", "Fluchtversuch 31: getötet von den Recken des Elysions",
                           "Fast erfüllte Prophezeiung: Ein simpler Auftrag, 24 / 30", "Hitze"),
                    "es": ("Morada de Hades", "Tentativa de huida 31: asesinado por los Campeones de El Elíseo",
                           "Profecía más próxima: Un trabajo sencillo, 24 / 30", "Calor"),
                    "pt-br": ("Casa de Hades", "Tentativa de fuga 31: abatido pelos Campeões do Elísio",
                              "Profecia mais próxima: Um Trabalho Simples, 24 / 30", "Calor"),
                    "zh-cn": ("冥王圣殿", "逃脱行动 31：于至福乐土被最强战士所杀", "最接近完成的预言：不在话下，24 / 30", "热度")}
        self.assertEqual(set(expected), set(LANGUAGES))
        for code, lines in expected.items():
            with self.subTest(language=code):
                self.language(code)
                card = self.card(heat=1, QuestStatus={"CosmeticsSmall": "Unlocked"}, CosmeticsAdded={str(n): True for n in range(31)})
                self.assertEqual((card["place"], card["chapter"], card["objective"], card["facts"][0]["label"]), lines)


class Files(Case):
    def test_only_the_header_is_understood(self):
        """A new version of the game may write the state in another way: the region and the number of the attempt are still there."""
        self.path.write_bytes(save(16, "Location_Styx", (30, 8463, 2), b"\xf0"))
        card = reader.read(self.path)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("The Temple of Styx", None, None))
        self.assertEqual(self.shown(card), {"attempt": "31", "heat": "2"})

    def test_damage(self):
        good = save(16, "Location_Home", (30, 1, 0), {"GameState": {}, "CurrentRun": home()})
        for raw in (b"", good[:60], b"SGB2" + good[4:], save(17, "Location_Home", (30, 1, 0), {}), b"x" * 500):
            self.path.write_bytes(raw)
            self.refused(reader.read(self.path))
        self.refused(reader.read(self.root / "missing"))

    def test_values_of_a_wrong_kind_count_as_nothing(self):
        broken = {"Gift": 5, "WeaponUnlocks": {"SwordWeapon": True}, "MetaUpgrades": "x", "Resources": [1], "TimesCleared": "9", "QuestStatus": 1,
                  "TotalCaughtFish": {"a": "b"}, "WeaponRecordsClearTime": {"SwordWeapon": "fast"}, "MetaUpgradesSelected": 7}
        card = self.card({"Hero": {"IsDead": True}, "EndingRoomName": 5, "WeaponsCache": 1, "TraitCache": 2}, state={"CodexStatus": {"Book": 3}}, **broken)
        self.assertEqual((card["place"], card["chapter"], self.shown(card)), ("House of Hades", None, {}))

    def test_the_save_of_the_run_and_of_the_house(self):
        """Profile1_Temp.sav is written while an attempt lasts; at home it stays behind."""
        for temporary, line in ((200, "Escape attempt 31, chamber 24"), (50, "Escape attempt 31: slain by the Champions of Elysium")):
            with self.subTest(line=line):
                self.path.write_bytes(save(16, "Location_Home", (30, 0, 0), {"GameState": {}, "CurrentRun": home()}, written=100))
                (self.root / "Profile1_Temp.sav").write_bytes(
                    save(16, "Location_Elysium", (30, 0, 0), {"GameState": {}, "CurrentRun": underway()}, written=temporary))
                self.assertEqual(reader.read(self.root)["chapter"], line)

    def test_where_the_game_keeps_them(self):
        folder = self.root / "Documents/Saved Games/Hades"
        folder.mkdir(parents=True)
        (folder / "Profile2.sav").write_bytes(save(16, "Location_Home", (4, 0, 0), {"GameState": {}, "CurrentRun": home()}))
        with patch.dict(os.environ, USERPROFILE=str(self.root)), patch.object(_supergiant, "proton_user", return_value=[]), \
                patch.object(_supergiant, "documents_dirs", return_value=[self.root / "Documents"]):
            self.assertEqual(reader.read()["progress"]["attempt"], 5)


class Table(unittest.TestCase):
    def test_the_shipped_table(self):
        import tables
        self.assertEqual(TOTAL, tables.EXPECTED)
        self.assertEqual(len(TABLE["_source"]["files"]), 21)
        self.assertEqual(TABLE["_source"]["fallbacks"], {"uk": "en"})
        said = [*TABLE["places"].values(), *TABLE["results"].values(), *TABLE["weapons"].values(), *TABLE["aspect_names"].values(),
                *TABLE["word"].values(), *(row["name"] for row in TABLE["prophecies"]), *(name for _, name in TABLE["resources"].values())]
        for names in said:
            self.assertEqual(set(names), set(LANGUAGES))
            self.assertTrue(all(names.values()), names)
        self.assertEqual(set(TABLE["rooms"]), set(TABLE["results"]))
        for word, parts in (("run_result", "{attempt} {n} {result}"), ("run_chamber", "{attempt} {n} {chamber}"), ("chamber", "{n}"),
                            ("steps", "{line} {done} {all}"), ("reward", "{name}"), ("closest", "{name}"), ("open", "{name}")):
            for language, text in TABLE["word"][word].items():
                with self.subTest(word=word, language=language):
                    self.assertTrue(all(text.count(part) == 1 for part in parts.split()) and text.count("{") == len(parts.split()), text)


@unittest.skipUnless((STAGES / "stage_01_runs11/Profile1.sav").exists(), "the real saves are not on this machine")
class RealSaves(unittest.TestCase):
    ORDER = ("escapes", "best_time", "petted", *reader.HOUSE, *TABLE["resources"])
    ANSWERS = {
        "stage_01_runs11": ("Escape attempt 12: perished in Styx", "Closest prophecy: Wanton Ransacking, 9 / 12", "Eternal Spear", None,
                            0, 0, 1, 4, 86, 8, 0, 4, 0, 9, 0, 26, 16, 6, 0, 0, 2, 0),
        "stage_02_runs12": ("Escape attempt 13: slain by [redacted] beyond Styx", "Closest prophecy: Wanton Ransacking, 10 / 12", "Eternal Spear", None,
                            0, 0, 2, 4, 86, 8, 0, 4, 0, 9, 0, 13, 11, 8, 0, 0, 2, 0),
        "stage_03_runs13": ("Escape attempt 14: slain by [redacted] beyond Styx", "Closest prophecy: Wanton Ransacking, 11 / 12", "Twin Fists", None,
                            0, 0, 3, 4, 87, 8, 0, 5, 0, 10, 0, 11, 16, 5, 0, 1, 3, 0),
        "stage_04_runs18": ("Escape attempt 19: perished in Styx", "Closest prophecy: A Simple Job, 24 / 30", "Stygian Blade", None,
                            1, 1522.8, 5, 7, 91, 10, 0, 6, 0, 10, 0, 2, 3, 16, 0, 2, 10, 0),
        "stage_05_runs20": ("Escape attempt 21: escaped", "Closest prophecy: A Simple Job, 24 / 30", "Eternal Spear", "Aspect of Achilles",
                            3, 1522.8, 13, 7, 92, 10, 0, 6, 2, 10, 1, 41, 95, 25, 0, 3, 2, 0),
        "stage_06_runs28": ("Escape attempt 29: escaped", "Closest prophecy: God of the Sea, 11 / 13", "Stygian Blade", "Aspect of Nemesis",
                            8, 1514.6, 14, 8, 102, 20, 0, 6, 6, 11, 9, 41, 72, 7, 2, 5, 3, 1),
        "stage_07_runs30": ("Escape attempt 31: slain by the Champions of Elysium", "Closest prophecy: God of the Sea, 11 / 13", "Stygian Blade",
                            "Aspect of Nemesis", 9, 1514.6, 14, 8, 102, 22, 0, 6, 6, 12, 9, 23, 118, 10, 1, 5, 5, 1)}

    def cards(self):
        with patch.dict(os.environ, CONTINUE_LANG="en"):
            for name in self.ANSWERS:
                yield name, reader.read(STAGES / name)

    def test_known_answers(self):
        for name, card in self.cards():
            with self.subTest(stage=name):
                weapon = next(fact for fact in card["facts"] if fact["id"] == "run_weapon")
                used = (weapon["value"], None) if weapon["label"] == "Weapon" else (weapon["label"], weapon["value"])
                self.assertEqual((card["place"], card["chapter"], card["objective"], *used, *(card["progress"][key] for key in self.ORDER)),
                                 ("House of Hades", *self.ANSWERS[name]))

    def test_the_header_and_the_state_agree(self):
        """The attempts the state remembers one by one are as many as the header counts."""
        for name in self.ANSWERS:
            raw = _supergiant.load(STAGES / name / "Profile1.sav", 16, 3, ("GameState",))
            history = raw["state"]["GameState"]["RunHistory"]
            with self.subTest(stage=name):
                self.assertEqual(len(history), raw["counters"][0])

    def test_the_saves_are_the_ones_of_the_proof(self):
        import hashlib
        for row in json.loads((HERE / "stages.json").read_text(encoding="utf-8"))["stages"]:
            for file, digest in row["sha256"].items():
                self.assertEqual(hashlib.sha256((HERE / row["path"] / file).read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
