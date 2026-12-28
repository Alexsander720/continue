"""God of War Ragnarök: slots put together here field by field."""
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves import god_of_war_ragnarok as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("god_of_war_ragnarok")
STORY = TABLE["story"]


def number(kind, name):
    return next(int(key) for key, words in TABLE[kind].items() if words["en"].startswith(name))


SVARTALFHEIM, APPLECORE, HOUSE = number("places", "Svartalfheim"), number("places", "The Applecore"), number("places", "Sindri's House")
BEYOND, SAFE = number("quests", "Beyond Ragnarök"), number("goals", "The realms are safe.")
APPLECORE_LIST = {kind: (key, total) for kind, key, total in TABLE["regions"][str(APPLECORE)]}


def slot(found=None, done=0, realm=SVARTALFHEIM, area=APPLECORE, quest=BEYOND, goal=SAFE, silver=None, counter=1, seconds=3600,
         text="Свартальвхейм - Сердцевина - После Рагнарёка"):
    head = bytearray(reader.TABLE1_OFFSET)
    for at in (0x0C, 0x4C):
        struct.pack_into("<I", head, at, reader.MAGIC_VERSION)
    head[0x50:0x50 + len(text.encode())] = text.encode()
    struct.pack_into("<I", head, 0x190, seconds)
    struct.pack_into("<4I", head, 0x1A8, realm, area, quest, goal)
    struct.pack_into("<I", head, 0x1BC, counter)
    found = {1: 5, **(found or {})}
    values = b"".join(struct.pack("<QQII", key, value << 11, 0, 0) for key, value in found.items())
    # Only the low byte of a stage counts: the rest of the number is left over from something else.
    quests = b"".join(struct.pack("<QIIII", name, 0, 0, 0x7A3100 | (reader.QUEST_DONE if n < done else 2 if n == done else 0), 0)
                      for n, name in enumerate(STORY))
    data = bytes(head) + struct.pack("<I", len(found)) + values + struct.pack("<4I", len(quests), 2, len(STORY), len(STORY)) + quests
    if silver is not None:
        data += struct.pack("<QIQ", reader.HERO_WALLET_HASH, 1, 0) + struct.pack("<QII", reader.HACKSILVER, silver, 0)
    return data


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, CONTINUE_LANG=code)
        change.start()
        self.addCleanup(change.stop)

    def card(self, data=None, **save):
        path = self.root / "GOWRSAVE0"
        path.write_bytes(slot(**save) if data is None else data)
        return reader.read(path)

    def cells(self, card, fact):
        row = next((item for item in card["facts"] if item["id"] == fact), {})
        return {cell["key"]: cell["value"] for group in row.get("groups", ()) for cell in group["people"]} or row.get("value")


class Lines(Case):
    def test_the_card_speaks_the_language_of_steam_and_not_of_the_save(self):
        card = self.card()
        self.assertEqual((card["place"], card["chapter"]), ("Svartalfheim - The Applecore", "Beyond Ragnarök"))
        self.assertTrue(card["objective"].startswith("The realms are safe. For now."))
        self.language("de")
        self.assertEqual(self.card()["chapter"], "Jenseits von Ragnarök")
        self.language("uk")
        self.assertEqual(self.card()["place"], "Svartalfheim - The Applecore")      # the game has no Ukrainian

    def test_a_house_of_its_own_is_named_once(self):
        self.assertEqual(self.card(realm=HOUSE, area=HOUSE)["place"], "Sindri's House")

    def test_unknown_numbers_leave_the_words_of_the_save(self):
        card = self.card(realm=1, area=2, quest=3, goal=4)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Свартальвхейм - Сердцевина", "После Рагнарёка", None))
        self.assertNotIn("objective", card["proven"])
        card = self.card(quest=3, goal=4)
        self.assertEqual((card["place"], card["chapter"]), ("Svartalfheim - The Applecore", "После Рагнарёка"))
        self.assertEqual(self.card(realm=1, area=2, quest=3, goal=4, text="Мидгард")["place"], "Мидгард")

    def test_goals_have_no_marks_of_the_game_in_them(self):
        for goal in TABLE["goals"].values():
            for language, text in goal.items():
                if language != "_i18n":
                    self.assertNotRegex(text, r"[\[\]{}%*]")


class Counters(Case):
    def test_what_is_left_in_the_area(self):
        found = {APPLECORE_LIST["nornir_chests"][0]: 1, APPLECORE_LIST["lore"][0]: 3, APPLECORE_LIST["artifacts"][0]: 9}
        here = self.cells(self.card(found=found), "here")
        self.assertEqual((here["here_nornir_chests"], here["here_legendary_chests"]), ("1/2", "0/2"))
        self.assertFalse({"here_lore", "here_artifacts"} & set(here), "found in full")

    def test_an_area_does_not_tell_what_is_still_to_come(self):
        self.assertNotIn("here_rifts", self.cells(self.card(), "here"))
        elsewhere = next(key for number, rows in TABLE["regions"].items() if int(number) != APPLECORE for kind, key, _ in rows if kind == "rifts")
        self.assertEqual(self.cells(self.card(found={elsewhere: 1}), "here")["here_rifts"], "0/1")
        found = {key: total for kind, (key, total) in APPLECORE_LIST.items() if kind in reader.KNOWN}
        card = self.card(found=found)
        self.assertIsNone(self.cells(card, "here"), "neither a riddle nor a lie that everything is found")

    def test_everything_is_found(self):
        card = self.card(found=dict(APPLECORE_LIST.values()))
        self.assertEqual(self.cells(card, "here"), "everything found")

    def test_an_area_without_a_list(self):
        self.assertNotIn("here", [fact["id"] for fact in self.card(realm=HOUSE, area=HOUSE)["facts"]])

    def test_favors_of_an_area_are_counted_without_their_names(self):
        area, rows = next((area, rows) for area, rows in TABLE["regions"].items() if [kind for kind, *_ in rows].count("favor") > 1)
        favors = [(key, total) for kind, key, total in rows if kind == "favor"]
        found = {favors[0][0]: favors[0][1] + 7}
        self.assertEqual(self.cells(self.card(found=found, area=int(area)), "here")["here_favor"], f"1/{len(favors)}")

    def test_all_realms_together(self):
        totals = {}
        for rows in TABLE["regions"].values():
            for kind, _, total in rows:
                totals[kind] = totals.get(kind, 0) + total
        self.assertEqual({kind: totals[kind] for kind in reader.FOUND}, {"nornir_chests": 35, "legendary_chests": 53, "lore": 80,
                                                                       "artifacts": 38, "treasure": 10, "rifts": 15, "remnants": 10})
        found = {key: total + 1 for rows in TABLE["regions"].values() for _, key, total in rows}
        cells = self.cells(self.card(found=found), "found")
        self.assertEqual(cells, {kind: f"{totals[kind]}/{totals[kind]}" for kind in reader.FOUND})
        self.assertIsNone(self.cells(self.card(), "found"), "nothing is found yet")

    def test_the_lists_and_the_favors_agree(self):
        """The same ravens and flowers are counted twice in the files of the game: by the areas and by the favor."""
        for kind in ("odin_ravens", "draugr_holes", "flowers", "stags"):
            self.assertEqual(sum(total for rows in TABLE["regions"].values() for name, _, total in rows if name == kind), TABLE["favors"][kind][1])

    def test_a_favor_that_has_not_begun_is_none_of_all(self):
        cells = self.cells(self.card(found={TABLE["favors"]["odin_ravens"][0]: 41}), "gow_favors")
        self.assertEqual((cells["odin_ravens"], cells["berserkers"]), ("41/48", "0/12"))
        self.assertEqual(list(cells), list(TABLE["favors"]))

    def test_the_story(self):
        self.assertEqual(self.cells(self.card(), "story"), "stage 1 of 17")
        self.assertEqual(self.cells(self.card(done=12), "story"), "stage 13 of 17")
        self.assertEqual(self.cells(self.card(done=17), "story"), "completed")

    def test_silver_and_time(self):
        card = self.card(silver=612180, seconds=53 * 3600 + 17 * 60)
        self.assertEqual((self.cells(card, "silver"), self.cells(card, "play_time")), ("612,180", "53 h 17 min"))
        self.assertNotIn("silver", self.card()["proven"])


class Files(Case):
    def test_the_newest_slot_by_the_counter_of_the_game(self):
        for number_, counter in ((0, 7), (1, 9), (2, 8)):
            (self.root / f"GOWRSAVE{number_}").write_bytes(slot(counter=counter))
        self.assertEqual(Path(reader.read(self.root)["source_path"]).name, "GOWRSAVE1")

    def test_a_slot_cut_short(self):
        whole = slot(done=3, silver=5)
        for size in (0, 0x40, 0x1BF):
            self.assertEqual(self.card(whole[:size])["facts"], [], size)
        for size in (0x1C0, reader.TABLE1_OFFSET + 3, reader.TABLE1_OFFSET + 20):
            card = self.card(whole[:size])
            self.assertEqual(card["place"], "Svartalfheim - The Applecore", size)
            self.assertEqual([fact["id"] for fact in card["facts"]], ["play_time"], size)

    def test_a_table_of_quests_from_another_version(self):
        data = bytearray(slot(done=5))
        struct.pack_into("<I", data, reader.TABLE1_OFFSET + 4 + 24 + 4, 3)
        self.assertNotIn("story", self.card(bytes(data))["progress"])

    def test_every_word_in_every_language(self):
        for leaf in (*TABLE["word"].values(), *TABLE["names"].values()):
            self.assertEqual({key for key in leaf if key != "_i18n"}, set(LANGUAGES))
        self.assertEqual((len(STORY), len(TABLE["regions"]), sum(map(len, TABLE["regions"].values()))), (17, 60, 262))


if __name__ == "__main__":
    unittest.main()
