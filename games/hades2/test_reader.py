"""Hades II: saves made here value by value, and the numbers of seven real ones."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE.parents[1] / "tests"), str(HERE)]
from ddsaves import _supergiant, hades2 as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402
from supergiant_saves import save  # noqa: E402

TABLE = table("hades2")
TOTAL = TABLE["total"]
COLLECTED = ("prophecies", "incantations", "arcana", "grasp", "arms", "aspects", "keepsakes", "familiars", "bonds", "codex", "fish", "trials")
STAGES = HERE / "stages"


def home(result=2, room="F_Boss01", **run):
    return {"Hero": {"IsDead": True, "Health": 30, "MaxHealth": 30, "LastStands": [{}]}, "RunResult": result, "EndingRoomName": room,
            "RunDepthCache": 30, **run}


def underway(chamber=15, weapon="WeaponAxe", traits=(), **run):
    hero = {"IsDead": False, "Health": 61.4, "MaxHealth": 105, "Mana": 69.6, "MaxMana": 70, "LastStands": [{"Icon": "x"}, {"Icon": "y"}],
            "Weapons": {"WeaponSprint": True, weapon: True}, "Traits": [{"Name": name} for name in traits]}
    return {"Hero": hero, "RunDepthCache": chamber, **run}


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

    def card(self, run=None, *, nights=30, fear=0, location="Location_Home", **game):
        self.path.write_bytes(save(18, location, (nights, 0, fear, 26, 1833), {"GameState": game, "CurrentRun": run or home()}))
        return reader.read(self.path)

    def shown(self, card):
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["place"], card["facts"], card.get("proven"), card.get("source_path")), (None, [], None, None))


class AtHome(Case):
    def test_how_the_last_night_ended(self):
        for result, room, line in ((1, "I_Boss01", "prevailed"), (3, "Q_Boss01", "prevailed"), (2, "F_Combat01", "failed in Erebus"),
                                   (4, "P_Boss01", "failed on Olympus"), (2, "B_Combat05", "failed in Asphodel?"),
                                   (9, "Q_Boss01", "prevailed"), (10, "C_Boss01", "failed in Elysium?"), (10, "G_Boss01", "failed in Oceanus?"),
                                   (2, "Z_Combat01", "failed"), (77, None, "failed")):
            with self.subTest(result=result, room=room):
                card = self.card(home(result, room))
                self.assertEqual((card["place"], card["chapter"]), ("The Crossroads", "Night 31: " + line))

    def test_a_trial_has_its_name(self):
        trial = "PackageBountyRandomSurface_Difficulty1"
        for result, line in ((5, "cleared"), (6, "failed"), (7, "prevailed")):
            self.assertEqual(self.card(home(result, ActiveBounty=trial))["chapter"], "Night 31, Chaos Above: " + line)
        self.assertEqual(self.card(home(5, ActiveBounty="PackageBountyOfTomorrow"))["chapter"], "Night 31: cleared")

    def test_a_night_without_a_result(self):
        """A save of an older version of the game: the state does not say how the night ended."""
        self.assertEqual(self.card(home(None))["chapter"], "Night 31")

    def test_the_weapon_that_was_used(self):
        """The game writes the caches when a night ends; the hero at home may already hold another weapon."""
        run = home(WeaponsCache={"WeaponSprint": 3, "WeaponAxe": 40}, TraitCache={"AxeRallyAspect": 1, "ZeusWeaponBoon": 2})
        fact = next(fact for fact in self.card(run)["facts"] if fact["id"] == "run_weapon")
        self.assertEqual((fact["label"], fact["value"], fact["picture"]), ("Moonstone Axe", "Aspect of Nergal", "WeaponAxe"))
        fact = next(fact for fact in self.card(home(WeaponsCache={"WeaponLob": 40}))["facts"] if fact["id"] == "run_weapon")
        self.assertEqual((fact["label"], fact["value"], fact["picture"]), ("Weapon", "Argent Skull", "WeaponLob"))
        self.assertNotIn("run_weapon", self.shown(self.card(home(WeaponsCache={"WeaponSprint": 3}))))

    def test_the_health_of_the_ended_night_is_not_shown(self):
        card = self.card(Resources={"Money": 99})
        self.assertFalse({"hit_points", "magick", "crowns", "last_stands", "chamber"} & {*self.shown(card), *card["progress"]})


class InANight(Case):
    def test_the_lines_and_the_numbers(self):
        card = self.card(underway(traits=("BoonTrait", "AxeRallyAspect")), nights=15, fear=4, location="Location_BiomeG", Resources={"Money": 1497})
        self.assertEqual((card["place"], card["chapter"]), ("Oceanus", "Night 16, location 15"))
        self.assertEqual(self.shown(card), {"hit_points": "62 / 105", "magick": "69 / 70", "crowns": "1,497", "last_stands": "2",
                                            "run_weapon": "Aspect of Nergal", "fear": "4"})
        labels = {fact["id"]: fact["label"] for fact in card["facts"]}
        self.assertEqual((labels["magick"], labels["crowns"], labels["last_stands"]), ("Magick", "Gold Crowns", "Death Defiance"))
        self.assertLessEqual({"hit_points", "magick", "crowns", "last_stands", "chamber"}, set(card["nonmonotonic"]))

    def test_what_a_boon_holds_in_reserve_is_not_in_the_bar(self):
        run = underway()
        run["Hero"].update(MaxMana=130, ReserveManaSources={"SpecialBoon": 40, "Other": 5.5}, ReserveHealthSources={"Curse": 200})
        shown = self.shown(self.card(run))
        self.assertEqual((shown["magick"], shown["hit_points"]), ("69 / 85", "62 / 0"))

    def test_nothing_left(self):
        run = underway()
        run["Hero"]["LastStands"] = []
        self.assertEqual(self.shown(self.card(run)), {"hit_points": "62 / 105", "magick": "69 / 70", "run_weapon": "Moonstone Axe"})

    def test_a_trial_and_a_region_of_a_later_version(self):
        card = self.card(underway(ActiveBounty="PackageBountyRandomSurface_Difficulty1"), location="Location_BiomeZ")
        self.assertEqual((card["place"], card["chapter"], "place" in card["proven"]), (None, "Night 31, Chaos Above, location 15", False))


class Pinned(Case):
    def pinned(self, *names, **resources):
        return self.card(StoreItemPins=[{"Name": name, "StoreName": "x"} for name in names], Resources=resources,
                         QuestStatus={"QuestWakeHypnos": "Unlocked"})["objective"]

    def test_the_newest_one_with_what_is_missing(self):
        self.assertEqual(self.pinned("WorldUpgradeTimeStop", "WorldUpgradeSurfacePenaltyCure", PlantGLotus=2, PlantFNightshade=1, PlantNMoss=5),
                         "Forget-Me-Not: Unraveling a Fateful Bond, Nightshade 1 / 2, Thalamus 0 / 2")

    def test_everything_is_there(self):
        self.assertEqual(self.pinned("WorldUpgradeSurfacePenaltyCure", PlantGLotus=2, PlantFNightshade=2, PlantNMoss=2, PlantChaosThalamus=2),
                         "Everything is gathered for: Unraveling a Fateful Bond")

    def test_an_aspect_has_a_rank(self):
        self.assertEqual(self.pinned("BaseStaffAspect3", MemPointsCommon=20), "Forget-Me-Not: Aspect of Melinoë, rank III, Silver 0 / 3")

    def test_a_boon_or_a_thing_of_a_later_version_is_passed_over(self):
        self.assertEqual(self.pinned("WorldUpgradeSurfacePenaltyCure", "ZeusWeaponBoon", "WorldUpgradeOfTomorrow").split(",")[0],
                         "Forget-Me-Not: Unraveling a Fateful Bond")
        self.assertEqual(self.pinned("ZeusWeaponBoon"), "Prophecy: Rouse Hypnos from His Slumber")

    def test_the_prophecies_come_after_it(self):
        weapons = {f"Weapon{name}": 1 for name in ("StaffSwing", "Dagger", "Torch", "Axe")}
        for status, more, line in (
                ({"QuestWakeHypnos": "Unlocked", "QuestBeatTyphonWithWeapons": "Unlocked"}, {"ClearedWithWeapons": {"Q": weapons}},
                 "Closest prophecy: Sword of the Night, 4 / 6"),
                ({"QuestWakeHypnos": "Unlocked"}, {}, "Prophecy: Rouse Hypnos from His Slumber"),
                ({"QuestWakeHypnos": "Unlocked", "QuestBeatHecate": "Complete"}, {}, "A reward is waiting for the prophecy: Witch of the Crossroads"),
                ({"QuestBeatHecate": "CashedOut"}, {}, None), ({}, {}, None)):
            with self.subTest(line=line):
                card = self.card(QuestStatus=status, **more)
                self.assertEqual((card["objective"], card["progress"].get("objective_desc")), (line, line))
                self.assertEqual("objective" in card["proven"], line is not None)


class Crossroads(Case):
    def test_an_empty_hideout(self):
        card = self.card(nights=0)
        self.assertEqual(self.shown(card), {})
        self.assertEqual({card["progress"][kind] for kind in COLLECTED}, {0})
        self.assertLessEqual({*COLLECTED, *TABLE["resources"], *reader.ROUTES}, set(card["proven"]))
        self.assertEqual(sorted(reader.COLLECTED + reader.MORE), sorted(COLLECTED))   # two rows of the card, nothing twice

    def test_everything_collected(self):
        game = {}
        for where, names, *field in TABLE["collections"].values():
            there = game.setdefault(where.removeprefix("GameState."), {})
            there.update({name: {field[0]: True, "Level": 1} if field else 1 for name in names})
        quests = {ident: "CashedOut" for row in TABLE["prophecies"] for ident in row["ids"]}
        card = self.card(QuestStatus=quests, CodexEntriesUnlockedCache=TOTAL["codex"], MaxMetaUpgradeCostCache=TOTAL["grasp"], **game)
        self.assertEqual({key: self.shown(card)[key] for key in COLLECTED}, {kind: f"{TOTAL[kind]}/{TOTAL[kind]}" for kind in COLLECTED})

    def test_what_does_not_count(self):
        """A card that is only seen, a tool among the weapons, an aspect that comes with its weapon, a gift that is no bond, a trial that was lost."""
        card = self.card(MetaUpgradeState={"ChanneledCast": {"Unlocked": True}, "HealthRegen": {"Level": 1}, "Tomorrow": {"Unlocked": True}},
                         WeaponsUnlocked={"WeaponAxe": True, "ToolPickaxe": True, "BaseStaffAspect": True, "BaseStaffAspect2": True, "AxeRallyAspect": True},
                         TextLinesRecord={"ZeusGift06": True, "ZeusGift07": True}, FishCaught={"FishFCommon": 3, "FishFRare": 0},
                         PackagedBountyClears={"PackageBountyRandomSurface_Difficulty1": 2, "PackageBountyRandomSurface_Difficulty2": 0})
        self.assertEqual({key: card["progress"][key] for key in COLLECTED if card["progress"][key]},
                         {"arcana": 1, "arms": 1, "aspects": 1, "fish": 1, "bonds": 1, "trials": 1})

    def test_the_other_numbers(self):
        card = self.card(fear=2, FrogPetRunCount=14, ClearedUnderworldRunsCache=9, ClearedSurfaceRunsCache=0,
                         FastestUnderworldClearTimeCache=1018.62, FastestSurfaceClearTimeCache=999999,
                         Resources={"MetaCurrency": 1023.0, "SuperGiftPoints": 1, "GiftPoints": 0})
        self.assertEqual(self.shown(card), {"best_underworld": "16:58", "fear": "2", "petted": "14", "underworld": "9", "bones": "1,023", "ambrosia": "1"})
        labels = {fact["id"]: fact.get("label") or fact["groups"][0]["label"] for fact in card["facts"]}
        self.assertEqual(labels, {"best_underworld": "Best Time: Underworld", "fear": "Fear", "petted": "Frinos petted",
                                  "victories": "Nights Prevailed", "resources": "Resources"})
        self.assertEqual((card["progress"]["best_surface"], card["progress"]["surface"]), (0, 0))

    def test_every_language(self):
        expected = {
            "en": ("The Crossroads", "Night 31: failed in Erebus",
                   "Forget-Me-Not: Unraveling a Fateful Bond, Thalamus 1 / 2", "Fear"),
            "ru": ("Распутье", "Ночь 31: поражение в Эребе",
                   "Отслеживается: Распутывая судьбоносную нить, Таламус 1 / 2", "Страх"),
            "uk": ("Роздоріжжя", "Ніч 31: вас подолали в Еребі",
                   "Нагадування: Розрив доленосних пут, Таламус 1 / 2", "Страх"),
            "de": ("Die Wegkreuzung", "Nacht 31: gescheitert im Erebos",
                   "Vergissmeinnicht: Entwirrung der Schicksalsfäden, Thalamus 1 / 2", "Furcht"),
            "es": ("Las Encrucijadas", "Noche 31: fracaso en Érebo",
                   "Nomeolvides: Desmadejar el Destino, Tálamo 1 / 2", "Miedo"),
            "pt-br": ("A Encruzilhada", "Noite 31: sucumbiu no Érebo",
                   "Lembrete: Desenlace de Amarras Ctônicas, Tálamo 1 / 2", "Medo"),
            "zh-cn": ("三岔路口", "第 31 夜：倒在了厄瑞玻斯",
                   "勿忘我：解开宿命羁绊，混沌苞蕾 1 / 2", "恐惧")}
        self.assertEqual(set(expected), set(LANGUAGES))
        for code, lines in expected.items():
            with self.subTest(language=code):
                self.language(code)
                card = self.card(fear=1, StoreItemPins=[{"Name": "WorldUpgradeSurfacePenaltyCure"}],
                                 Resources={"PlantGLotus": 2, "PlantFNightshade": 2, "PlantNMoss": 2, "PlantChaosThalamus": 1})
                self.assertEqual((card["place"], card["chapter"], card["objective"], card["facts"][0]["label"]), lines)


class Files(Case):
    def test_only_the_header_is_understood(self):
        """A new version of the game may write the state in another way: the region and the number of the night are still there."""
        self.path.write_bytes(save(18, "BiomeP_Short", (30, 0, 2, 26, 1833), b"\xf0"))
        card = reader.read(self.path)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Olympus", None, None))
        self.assertEqual(self.shown(card), {"night": "31", "fear": "2"})

    def test_damage(self):
        good = save(18, "Location_Home", (30, 0, 0, 0, 0), {"GameState": {}, "CurrentRun": home()})
        for raw in (b"", good[:60], b"SGB2" + good[4:], save(16, "Location_Home", (30, 0, 0), {}), b"x" * 500):
            self.path.write_bytes(raw)
            self.refused(reader.read(self.path))
        self.refused(reader.read(self.root / "missing"))

    def test_values_of_a_wrong_kind_count_as_nothing(self):
        broken = {"StoreItemPins": {1: "x", 2: {"Name": 5}}, "WeaponsUnlocked": 5, "MetaUpgradeState": {"ChanneledCast": True}, "Resources": [1],
                  "ClearedUnderworldRunsCache": "9", "QuestStatus": 1, "FishCaught": "x", "FastestSurfaceClearTimeCache": "fast",
                  "CodexEntriesUnlockedCache": [5]}
        card = self.card({"Hero": {"IsDead": True}, "RunResult": "x", "EndingRoomName": 5, "WeaponsCache": 1, "TraitCache": 2}, **broken)
        self.assertEqual((card["place"], card["chapter"], self.shown(card)), ("The Crossroads", "Night 31: failed", {}))

    def test_the_save_of_the_night_and_of_the_crossroads(self):
        """Profile1_Temp.sav is written while a night lasts; at home it stays behind."""
        for temporary, line in ((200, "Night 31, location 15"), (50, "Night 31: failed in Erebus")):
            with self.subTest(line=line):
                self.path.write_bytes(save(18, "Location_Home", (30, 0, 0, 0, 0), {"GameState": {}, "CurrentRun": home()}, written=100))
                (self.root / "Profile1_Temp.sav").write_bytes(
                    save(18, "Location_BiomeF", (30, 0, 0, 0, 0), {"GameState": {}, "CurrentRun": underway()}, written=temporary))
                self.assertEqual(reader.read(self.root)["chapter"], line)

    def test_where_the_game_keeps_them(self):
        folder = self.root / "Saved Games/Hades II"
        folder.mkdir(parents=True)
        (folder / "Profile2.sav").write_bytes(save(18, "Location_Home", (4, 0, 0, 0, 0), {"GameState": {}, "CurrentRun": home()}))
        with patch.dict(os.environ, USERPROFILE=str(self.root)), patch.object(_supergiant, "proton_user", return_value=[]), \
                patch.object(_supergiant, "documents_dirs", return_value=[]):
            self.assertEqual(reader.read()["progress"]["night"], 5)


class Table(unittest.TestCase):
    def test_the_shipped_table(self):
        import tables
        self.assertEqual(TOTAL, tables.EXPECTED)
        self.assertEqual(len(TABLE["_source"]["files"]), len(tables.SCRIPTS) + len(tables.TEXTS) * len(LANGUAGES))
        self.assertNotIn("fallbacks", TABLE["_source"])
        said = [*TABLE["places"].values(), *TABLE["results"].values(), *TABLE["names"].values(), *TABLE["ranks"].values(), *TABLE["word"].values(),
                *(row["name"] for row in TABLE["prophecies"]), *(row["what"] for row in TABLE["prophecies"] if "what" in row)]
        for names in said:
            self.assertEqual(set(names), set(LANGUAGES))
            self.assertTrue(all(names.values()), names)
        self.assertLessEqual(set(TABLE["rooms"]), set(TABLE["results"]))
        for name, rank, cost in TABLE["pins"].values():
            self.assertTrue(name in TABLE["names"] and (not rank or str(rank) in TABLE["ranks"]) and cost and cost.keys() <= TABLE["names"].keys(), name)
        for word, parts in (("run_result", "{night} {result}"), ("run_place", "{night} {chamber}"), ("of_trial", "{night} {trial}"),
                            ("of_route", "{word} {route}"), ("chamber", "{n}"), ("night", "{n}"), ("pin", "{name}"), ("pin_ready", "{name}"),
                            ("ranked", "{name} {rank}"), ("needs", "{line} {name} {done} {all}"), ("steps", "{line} {done} {all}"),
                            ("reward", "{name}"), ("closest", "{name}"), ("open", "{name}")):
            for language, text in TABLE["word"][word].items():
                with self.subTest(word=word, language=language):
                    self.assertTrue(all(text.count(part) == 1 for part in parts.split()) and text.count("{") == len(parts.split()), text)


@unittest.skipUnless((STAGES / "stage_01_runs4/Profile1.sav").exists(), "the real saves are not on this machine")
class RealSaves(unittest.TestCase):
    ORDER = ("underworld", "surface", "best_underworld", "best_surface", "petted", *COLLECTED, *TABLE["resources"])
    ANSWERS = {
        "stage_01_runs4": ("The Crossroads", "Night 5: failed in Oceanus",
                   "Closest prophecy: Mindful Craft, 12 / 14", "Witch's Staff", None,
                   0, 0, 0, 0, 0, 1, 7, 7, 12, 1, 0, 2, 0, 0, 21, 0, 0, 250, 3, 30, 0, 0, 3, 0, 0),
        "stage_02_runs15": ("Oceanus", "Night 16, location 15",
                   "Forget-Me-Not: Unraveling a Fateful Bond, Nightshade 1 / 2, Thalamus 0 / 2", "Moonstone Axe", None,
                   0, 0, 0, 0, 2, 10, 20, 13, 18, 5, 0, 17, 0, 0, 54, 4, 0, 586, 30, 120, 0, 0, 3, 0, 0),
        "stage_03_runs27": ("The Fields", "Night 28, location 27",
                   "Forget-Me-Not: Sandy Lifespring, Driftwood 2 / 3, Iron 0 / 3", "Sister Blades", None,
                   3, 0, 1214.7, 0, 9, 19, 36, 21, 26, 6, 1, 23, 2, 0, 88, 11, 1, 2196, 35, 134, 0, 0, 2, 0, 0),
        "stage_04_runs35": ("The Crossroads", "Night 36: prevailed",
                   "Forget-Me-Not: Rush of Fresh Air, Driftwood 0 / 2", "Witch's Staff", "Aspect of Circe",
                   8, 1, 1018.5, 1315.7, 15, 28, 41, 25, 28, 6, 6, 24, 4, 0, 103, 13, 3, 2735, 47, 127, 15, 0, 3, 0, 0),
        "stage_05_runs44": ("The Crossroads", "Night 45, Trial of Brawn: cleared",
                   "Forget-Me-Not: Insight into Offerings, Fate Fabric 0 / 3", "Moonstone Axe", None,
                   9, 2, 1018.5, 1315.7, 20, 33, 56, 25, 29, 6, 6, 28, 5, 0, 127, 20, 5, 613, 22, 277, 0, 1, 1, 2, 1413),
        "stage_06_runs74": ("Ephyra", "Night 75, location 5",
                   "Forget-Me-Not: Moonlit Essence from Stars, Star Dust 0 / 1", "Black Coat", "Aspect of Selene",
                   13, 7, 935.2, 1113.7, 34, 47, 75, 25, 30, 6, 12, 32, 5, 1, 152, 25, 17, 3376, 248, 417, 8, 3, 6, 0, 1466),
        "stage_07_runs88": ("Ephyra", "Night 89, location 9",
                   "Everything is gathered for: Moonlit Essence from Stars", "Moonstone Axe", "Aspect of Charon",
                   14, 7, 935.2, 1113.7, 40, 52, 77, 25, 30, 6, 12, 32, 5, 10, 154, 25, 20, 244, 341, 622, 0, 2, 14, 6, 486)}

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
                                 self.ANSWERS[name])

    def test_the_header_and_the_state_agree(self):
        """The nights the state remembers one by one are as many as the header counts; so are the Grasp and all Kudos ever earned."""
        for name in self.ANSWERS:
            raw = _supergiant.load(_supergiant.find(STAGES / name, reader.APPID, "", 18), 18, 5, ("GameState",))
            state, (nights, _, _, grasp, kudos) = raw["state"]["GameState"], raw["counters"]
            with self.subTest(stage=name):
                earned = state["LifetimeResourcesGained"].get("CosmeticsPoints", 0)
                self.assertEqual((len(state["RunHistory"]), state["MaxMetaUpgradeCostCache"], earned), (nights, grasp, kudos))

    def test_the_saves_are_the_ones_of_the_proof(self):
        import hashlib
        for row in json.loads((HERE / "stages.json").read_text(encoding="utf-8"))["stages"]:
            for file, digest in row["sha256"].items():
                self.assertEqual(hashlib.sha256((HERE / row["path"] / file).read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
