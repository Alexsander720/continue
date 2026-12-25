"""It Takes Two: saves built here key by key, the generator of the table, and the numbers of real saves."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
import tables  # noqa: E402
from ddsaves import it_takes_two as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("it_takes_two")
STAGES = HERE / "stages"
SPACE = "/Game/Maps/PlayRoom/Spacestation/Spacestation_Hub_BP##SpaceStationIntro"
INTRO = "/Game/Maps/RealWorld/RealWorld_House_Kitchen_Divorce_BP##RealWorld_House_Kitchen_Divorce"


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "SaveData.Nuts"
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, CONTINUE_LANG=code)
        change.start()
        self.addCleanup(change.stop)

    def card(self, chapter=None, found=(), **wins):
        save = {"EULA_Accepted": "true", "UID": "0" * 32, **{f"Minigame.{key}": "true" for key in found}}
        if chapter:
            save["LastSaveChapter"] = chapter
        for player, games in wins.items():
            save.update({f"MinigameCounter.{game}_{player.capitalize()}WinsData": str(count) for game, count in games.items()})
        self.path.write_text(json.dumps(save), encoding="utf-8-sig")
        return reader.read(self.path)

    def facts(self, card):
        return {fact["id"]: fact["value"] for fact in card["facts"] if "groups" not in fact}


class Card(Case):
    def test_chapter_and_minigames(self):
        card = self.card(SPACE, ["Whack-A-Cody", "Tank Brothers"])
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Spaced Out", "Rose's Room", None))
        facts = self.facts(card)
        self.assertEqual((facts["chapter"], facts["here_minigames"], facts["minigames"]), ("3 / 7", "1 / 7", "2 / 25"))
        self.assertNotIn(TABLE["minigames"]["Tank Brothers"]["name"]["en"], facts["here_left"])
        self.assertIn(TABLE["minigames"]["Rodeo"]["name"]["en"], facts["here_left"])
        self.assertEqual([fact["id"] for fact in card["facts"] if fact.get("extra")], ["here_left"])

    def test_nothing_is_left(self):
        everything = self.facts(self.card(SPACE, TABLE["minigames"]))
        self.assertEqual((everything["here_minigames"], everything["minigames"]), ("7 / 7", "25 / 25"))
        self.assertNotIn("here_left", everything)

    def test_the_first_chapter(self):
        card = self.card(INTRO)
        self.assertEqual((card["place"], card["chapter"]), ("Intro", "The Shed"))
        self.assertEqual(self.facts(card)["here_minigames"], "0 / 2")

    def test_who_wins_more(self):
        card = self.card(SPACE, may={"Plunger": 2, "Tug of War": 2}, cody={"Rodeo": 1})
        [row] = [fact["groups"][0] for fact in card["facts"] if fact["id"] == "wins"]
        self.assertEqual((row["label"], [(cell["name"], cell["value"]) for cell in row["people"]]),
                         ("Total Wins", [("May", "4"), ("Cody", "1")]))
        self.assertNotIn("wins", [fact["id"] for fact in self.card(SPACE)["facts"]])

    def test_a_minigame_the_table_does_not_know(self):
        self.assertEqual(self.facts(self.card(SPACE, ["Something New"]))["minigames"], "0 / 25")

    def test_a_profile_without_a_checkpoint(self):
        for chapter in (None, "/Game/Maps/New##Place"):
            card = self.card(chapter, ["Plunger"])
            self.assertEqual((card["place"], card["facts"]), (None, []))

    def test_damaged_files(self):
        for text in ("", "[]", "{", '{"LastSaveChapter": []}', '{"LastSaveChapter": "%s", "MinigameCounter.X_MayWinsData": "many"}' % SPACE):
            self.path.write_text(text, encoding="utf-8")
            self.assertEqual(reader.read(self.path)["facts"], [], text)

    def test_no_account_leaves_the_reader(self):
        self.assertNotIn("0" * 32, json.dumps(self.card(SPACE)))


class Names(unittest.TestCase):
    LISTING = """
+ChapterGroups=(GroupName=NSLOCTEXT("[/Script/Nuts]", "A1", "Rose\\'s Room"),ProgressPoint=(InLevel="/Game/One",Name="Start"))
+Chapters=(Name=NSLOCTEXT("[/Script/Nuts]", "B1", "Intro"),ProgressPoint=(InLevel="/Game/One",Name="Start"),bIsMinigame=False,MinigameId="",X=1)
+Chapters=(Name=NSLOCTEXT("[/Script/Nuts]", "B2", "Chess"),ProgressPoint=(InLevel="/Game/One",Name="Chess"),bIsMinigame=True,MinigameId="Chess",X=1)
"""

    def test_rows_of_the_list(self):
        rows = tables.ROW.findall(self.LISTING)
        self.assertEqual([row[0] for row in rows], ["ChapterGroups", "Chapters", "Chapters"])
        self.assertEqual(rows[2][3:], ("/Game/One", "Chess", "True", "Chess"))

    def test_the_script_stops_when_the_list_is_another_one(self):
        with self.assertRaisesRegex(ValueError, "the game has changed"):
            tables.build(self.LISTING, {"en": {}})

    def test_every_chapter_has_its_minigames(self):
        per_chapter = [sum(game["chapter"] == number for game in TABLE["minigames"].values()) for number in range(1, 8)]
        self.assertEqual(per_chapter, [2, 2, 7, 2, 4, 3, 5])
        self.assertEqual((len(TABLE["chapters"]), len(TABLE["places"])), (7, 62))

    def test_our_own_words_in_every_language(self):
        for key in ("here", "left"):
            self.assertEqual(set(TABLE["words"][key]), set(LANGUAGES))
        for key in ("may", "cody", "wins"):
            self.assertLessEqual({"en", "ru", "uk"}, set(TABLE["words"][key]))


@unittest.skipUnless((STAGES / "stage_01_roses_room").is_dir(), "the saves stay on the maintainer's machine")
class Stages(unittest.TestCase):
    def numbers(self, stage):
        progress = reader.read(STAGES / stage)["progress"]
        return [progress[key] for key in ("chapter_num", "here_minigames", "minigames", "may_wins", "cody_wins")]

    def test_numbers(self):
        self.assertEqual(self.numbers("stage_01_roses_room"), [3, 1, 5, 5, 2])
        self.assertEqual(self.numbers("stage_02_cuckoo_clock"), [4, 0, 8, 5, 8])
        self.assertEqual(self.numbers("crosscheck_everything"), [7, 5, 25, 2, 6])


if __name__ == "__main__":
    unittest.main()
