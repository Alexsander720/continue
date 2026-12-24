"""Cyberpunk 2077: descriptions of saves made here, and the numbers of nine real ones."""
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "plugin/py_modules"))
from ddsaves import cyberpunk2077 as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("cyberpunk2077")
STAGES = HERE / "stages"
KINDS = {"gigs": 72, "assaults": 114, "crimes": 26, "organized": 17, "psychos": 17}
DISTRICTS = {"watson": 59, "westbrook": 30, "city_center": 17, "heywood": 31, "santo_domingo": 40, "pacifica": 13, "badlands": 36}


def description(**changes):
    md = {"level": 20.0, "streetCred": 35.0, "playTime": 72930.3, "lifePath": "StreetKid", "locationName": "LocKey#10959",
          "trackedQuest": "LocKey#11946", "mainQuest": "LocKey#18011",
          "trackedQuestEntry": "quests/minor_quest/mq013_punknicks/01_meet/01_talk", "finishedQuests": "q001 sts_wat_kab_02 ma_wat_kab_02",
          "strength": 10.0, "reflexes": 9.0, "technicalAbility": 8.0, "intelligence": 6.0, "cool": 4.0, "additionalContentIds": None,
          "difficulty": "Easy", "userName": "PRIVATE PLAYER", "debugString": "PRIVATE DEBUG", "playthroughID": "PRIVATE ID"}
    md.update(changes)
    return json.dumps({"Data": {"metadata": {key: value for key, value in md.items() if value is not ...}}}).encode()


class Made(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / reader.NAME

    def card(self, language="en", **changes):
        return self.read(description(**changes), language)

    def read(self, raw, language="en"):
        self.path.write_bytes(raw)
        with patch.dict(os.environ, CONTINUE_LANG=language):
            return reader.read(self.path)

    def cells(self, card, row):
        group = next((fact["groups"][0] for fact in card["facts"] if fact["id"] == row), {"people": []})
        return {cell["key"]: cell["value"] for cell in group["people"]}

    def texts(self, card):
        return {fact["id"]: fact["value"] for fact in card["facts"] if "groups" not in fact}


class Description(Made):
    def test_the_place_the_job_and_the_numbers(self):
        card = self.card()
        self.assertEqual((card["place"], card["chapter"], card["play_seconds"]), ("Arroyo", "Sinnerman", 72930))
        self.assertEqual(self.texts(card), {"level": "20", "street_cred": "35", "main_job": "Down on the Street", "life_path": "Streetkid"})
        self.assertEqual(self.cells(card, "attributes"), {"strength": "10", "reflexes": "9", "technicalAbility": "8", "intelligence": "6",
                                                          "cool": "4"})
        self.assertNotIn("PRIVATE", json.dumps(card))
        self.assertEqual(card["unproven"], [])
        for fact in card["facts"]:
            for key in [cell["key"] for cell in fact["groups"][0]["people"]] if "groups" in fact else [fact["id"]]:
                self.assertIn(card["fact_sources"][key], card["proven"])

    def test_the_main_job_is_not_named_twice(self):
        card = self.card(trackedQuest="LocKey#18011")
        self.assertEqual(card["chapter"], "Down on the Street")
        self.assertNotIn("main_job", self.texts(card))
        self.assertEqual(self.texts(self.card(trackedQuest=""))["main_job"], "Down on the Street")

    def test_the_picture_of_a_life_path_is_its_own(self):
        for path, name in (("Nomad", "Nomad"), ("StreetKid", "Streetkid"), ("Corporate", "Corpo")):
            fact = next(fact for fact in self.card(lifePath=path)["facts"] if fact["id"] == "life_path")
            self.assertEqual((fact["value"], fact["picture"]), (name, path))
        self.assertNotIn("life_path", self.texts(self.card(lifePath="Somebody")))

    def test_a_name_the_table_does_not_know_is_not_shown(self):
        card = self.card(locationName="LocKey#1", trackedQuest="LocKey#2", mainQuest="Nocturne", trackedQuestEntry="quests/new/one/two")
        self.assertEqual((card["place"], card["chapter"], card["objective"]), (None, None, None))
        self.assertNotIn("main_job", self.texts(card))
        self.assertFalse({"place", "chapter", "objective", "main_job"} & set(card["proven"]))
        self.assertNotIn("LocKey", json.dumps(card))

    def test_a_field_that_is_not_there_only_leaves_its_line_out(self):
        for field in ("level", "streetCred", "playTime", "lifePath", "locationName", "trackedQuest", "mainQuest", "trackedQuestEntry",
                      "finishedQuests", "cool", "additionalContentIds"):
            with self.subTest(field=field):
                self.assertTrue(self.card(**{field: ...})["facts"])
        self.assertEqual(self.card(streetCred=..., playTime=...)["proven"][0], "level")

    def test_the_picture_of_the_slot_is_named_but_not_opened(self):
        self.assertNotIn("save_picture", self.card())
        picture = self.root / "screenshot.png"
        picture.mkdir()
        self.assertNotIn("save_picture", self.card())
        picture.rmdir()
        picture.write_bytes(b"not read here")
        with patch.object(reader, "bounded_read_bytes", wraps=reader.bounded_read_bytes) as opened:
            self.assertEqual(self.card()["save_picture"], str(picture))
        self.assertEqual([Path(call.args[0]).name for call in opened.call_args_list], [reader.NAME])

    def test_seven_languages(self):
        said = set()
        for language in LANGUAGES:
            card = self.card(language)
            words = [fact["label"] for fact in card["facts"] if "groups" not in fact]
            words += [name for fact in card["facts"] if "groups" in fact for name in (fact["groups"][0]["label"], *(
                cell["name"] for cell in fact["groups"][0]["people"]))]
            self.assertTrue(all(words))
            said.add((card["place"], card["chapter"], *words))
            if language in ("en", "de", "es", "pt-br", "zh-cn"):
                self.assertNotRegex(json.dumps([card["place"], card["chapter"], words], ensure_ascii=False), "[а-яА-Я]")
        self.assertEqual(len(said), 7)


class Objectives(Made):
    def test_every_objective_is_found_by_its_path(self):
        for job, lines in TABLE["journal"].items():
            for part, number in lines.items():
                self.assertEqual(reader._objective(TABLE, f"{job}/{part}"), reader.select(TABLE["lines"][number]))

    def test_the_path_of_the_expansion_begins_with_its_name(self):
        job = "quests/street_stories/sts_ep1_08"
        part = next(iter(TABLE["journal"][job]))
        card = self.card(trackedQuestEntry=f"ep1/{job}/{part}")
        self.assertEqual(card["objective"], TABLE["lines"][TABLE["journal"][job][part]]["en"])
        self.assertEqual(card["progress"]["objective_desc"], card["objective"])

    def test_the_job_alone_is_no_objective(self):
        for tracked in ("quests/street_stories/sts_ep1_08", "", "/", None, 5, ["quests"], "quests/" * 500):
            self.assertIsNone(self.card(trackedQuestEntry=tracked)["objective"])


class Counters(Made):
    def test_what_is_finished_counts_for_its_kind_and_its_district(self):
        card = self.card()
        self.assertEqual(self.cells(card, "kinds"), {"gigs": "1/72", "psychos": "1/17"})
        self.assertEqual(self.cells(card, "districts"), {"watson": "1/59"})     # a cyberpsycho is not in the achievement of the district

    def test_the_game_decides_which_district_a_job_counts_for(self):
        card = self.card(finishedQuests="sts_pac_wwd_05 sts_hey_rey_09 ma_bls_ina_se1_01 sts_wat_kab_01")
        self.assertEqual(self.cells(card, "districts"), {"westbrook": "1/30", "santo_domingo": "2/40"})
        self.assertEqual(self.cells(card, "kinds"), {"gigs": "3/72", "assaults": "1/114"})

    def test_everything(self):
        everything = " ".join(TABLE["activities"])
        base = self.card(finishedQuests=everything)
        self.assertEqual(self.cells(base, "kinds"), {key: f"{total}/{total}" for key, total in KINDS.items()})
        self.assertEqual(self.cells(base, "districts"), {key: f"{total}/{total}" for key, total in DISTRICTS.items()})
        expansion = self.card(finishedQuests=everything, additionalContentIds=["EP1"])
        self.assertEqual(self.cells(expansion, "kinds")["gigs"], "81/81")
        self.assertEqual(self.cells(expansion, "districts"), {**{key: f"{total}/{total}" for key, total in DISTRICTS.items()}, "dogtown": "8/8"})

    def test_nothing_yet_shows_no_zeros(self):
        card = self.card(finishedQuests="q001 mq013 unknown_job")
        self.assertEqual((self.cells(card, "kinds"), self.cells(card, "districts")), ({}, {}))
        self.assertEqual(card["progress"]["gigs"], 0)
        self.assertIn("gigs", card["proven"])

    def test_a_job_named_twice_counts_once(self):
        self.assertEqual(self.cells(self.card(finishedQuests="sts_wat_kab_02 " * 3), "kinds"), {"gigs": "1/72"})


class Broken(Made):
    def assert_empty(self, card):
        self.assertEqual((card["facts"], card.get("proven", []), card.get("source_path")), ([], [], None))
        self.assertTrue(card["reason"])

    def test_wrong_numbers(self):
        for field in ("level", "streetCred", "playTime", "cool"):
            for value in (-1, True, None, [], {}, "12", float("inf"), float("nan"), 10**1000):
                with self.subTest(field=field, value=str(value)[:20]):
                    self.assert_empty(self.card(**{field: value}))

    def test_wrong_lists(self):
        for changes in ({"finishedQuests": 3}, {"finishedQuests": ["q001"]}, {"additionalContentIds": 5}, {"lifePath": ["Nomad"]}):
            with self.subTest(**changes):
                self.assert_empty(self.card(**changes))

    def test_wrong_files(self):
        for raw in (b"", b"null", b"[]", b"{}", b'{"Data":[]}', b'{"Data":{"metadata":[]}}', b'{"Data":{"metadata":{}}}',
                    b'{"Data":{},"Data":{}}', b'{"Data":{"metadata":{"level":1,"level":2}}}', b'{"Data":{"metadata":{"level":1e9999}}}',
                    b"[" * 65 + b"0" + b"]" * 65, b"\xff", description() + b"trailing", bytes(reader.MAX_BYTES + 1)):
            self.assert_empty(self.read(raw))
        whole, chance = description(), random.Random(1091500)
        for size in range(0, len(whole), 7):
            self.assert_empty(self.read(whole[:size]))
        for size in (1, 16, 1024, 4096):
            self.assert_empty(self.read(chance.randbytes(size)))


class Files(Made):
    def slot(self, name, level, when):
        path = self.root / name / reader.NAME
        path.parent.mkdir(parents=True)
        path.write_bytes(description(level=level))
        os.utime(path, (when, when))
        return path

    def test_the_newest_slot_wins(self):
        self.slot("AutoSave-0", 12, 10)
        newest = self.slot("ManualSave-1", 31, 20)
        (newest.with_name("sav.dat")).write_bytes(b"never opened")
        self.assertEqual((reader.find(self.root), reader.find(newest.parent), reader.find(newest)), (newest,) * 3)
        self.assertEqual(reader.read(self.root)["progress"]["level"], 31)
        self.assertIsNone(reader.find(newest.with_name("sav.dat")))

    def test_windows_and_proton(self):
        self.slot(reader.SUB / "QuickSave-0", 36, 10)
        with patch.dict(os.environ, USERPROFILE=str(self.root)), patch.object(reader, "proton_user", return_value=[]):
            self.assertEqual(reader.read()["progress"]["level"], 36)
        with patch.dict(os.environ, USERPROFILE=str(self.root / "nobody")), patch.object(reader, "proton_user", return_value=[self.root]):
            self.assertEqual(reader.read()["progress"]["level"], 36)
        with patch.dict(os.environ, USERPROFILE=""), patch.object(reader, "proton_user", return_value=[]):
            self.assertIn("not found", reader.read()["reason"])

    def test_links_are_not_followed(self):
        real = self.slot("real", 12, 10).parent
        link = self.root / "link"
        try:
            link.symlink_to(real, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                self.skipTest("this host cannot make a link to a folder")
            import _winapi
            _winapi.CreateJunction(str(real), str(link))
            self.addCleanup(os.rmdir, link)
        self.assertIsNone(reader.find(link))
        self.assertIsNone(reader.find(real / ".." / "real"))


@unittest.skipUnless((STAGES / "stage_01").is_dir(), "the saves are not in the repository")
class RealSaves(Made):
    ORDER = ("level", "street_cred", *KINDS, *DISTRICTS)
    ANSWERS = {
        "stage_01": ("Arroyo", "Sinnerman", "Sit and wait for Bill Jablonsky.", 20, 35, 4, 10, 1, 3, 1, 11, 2, 0, 1, 4, 0, 0),
        "stage_02": ("North Oak", "Down on the Street", "Meet with Takemura.", 31, 50, 21, 33, 13, 6, 9, 36, 4, 0, 1, 14, 0, 18),
        "stage_03": ("Arroyo", "Nocturne Op55N1", "Meet Hanako at Embers.", 36, 50, 25, 39, 13, 7, 10, 39, 8, 0, 2, 15, 2, 18),
        "stage_04": ("Little China", "Gig: Bloodsport", "Go to the Tyger Claws' dojo.",
                     43, 50, 38, 73, 19, 10, 12, 55, 29, 6, 4, 24, 3, 19),
        "stage_05": ("Biotechnica Flats", 'Quadra Type-66 "Javelina"', 'Buy Vehicle: Quadra Type-66 "Javelina" (€$99,000)',
                     50, 50, 65, 101, 26, 14, 16, 58, 29, 17, 30, 40, 12, 20)}
    EXPANSION = {
        "stage_01": ("Trailer Park", "Following the River", "Talk to River."),
        "stage_02": ("Dogtown", "Shot by Both Sides", "Find Bree."),
        "stage_03": ("Dogtown", "Go Your Own Way", "Meet with Hasan in the Longshore Stacks."),
        "stage_04": ("Dogtown", "Gig: Spy in the Jungle", "Go to Organitopia.")}

    def cards(self, names, folder=STAGES):
        with patch.dict(os.environ, CONTINUE_LANG="en"):
            for name in names:
                yield name, reader.read(folder / name)

    def test_known_answers(self):
        for name, card in self.cards(self.ANSWERS):
            with self.subTest(stage=name):
                self.assertEqual((card["place"], card["chapter"], card["objective"], *(card["progress"][key] for key in self.ORDER)),
                                 self.ANSWERS[name])
                self.assertNotIn("dogtown", card["progress"])

    def test_an_expansion_and_another_player(self):
        for name, card in self.cards(self.EXPANSION, STAGES / "crosscheck_riggs249"):
            with self.subTest(stage=name):
                self.assertEqual((card["place"], card["chapter"], card["objective"]), self.EXPANSION[name])
                self.assertEqual((self.cells(card, "districts")["dogtown"], self.cells(card, "kinds")["gigs"]), ("3/8", "41/81"))
                self.assertEqual(self.texts(card)["life_path"], "Corpo")

    def test_every_finished_gig_and_hustle_is_known(self):
        """What the saves call ma_... and sts_... is in the table; the one exception is a hidden stash that has no counter."""
        for folder, names in ((STAGES, self.ANSWERS), (STAGES / "crosscheck_riggs249", self.EXPANSION)):
            for name in names:
                finished = json.loads((folder / name / reader.NAME).read_bytes())["Data"]["metadata"]["finishedQuests"].split()
                with self.subTest(folder=folder.name, stage=name):
                    self.assertLessEqual({job for job in finished if job.startswith(("ma_", "sts_"))} - TABLE["activities"].keys(),
                                         {"ma_wat_kab_10"})


if __name__ == "__main__":
    unittest.main()
