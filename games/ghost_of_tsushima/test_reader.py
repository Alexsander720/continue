"""Ghost of Tsushima DIRECTOR'S CUT: slots written here step by step, and the numbers of real ones."""
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE.parents[1] / "tests")]
from ddsaves import ghost_of_tsushima as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402
from ghost_saves import slot  # noqa: E402

TABLE = table("ghost_of_tsushima")
STAGES = HERE / "stages"
KOMODA, UMUGI, SAKAI = (-1187, -3288), (560, 1790), (212, 581)
KATANA, LEGEND = TABLE["katana"], TABLE["legends"]["steps"]


def steps(counter, count):
    """The first steps of a counter, one for each of its points."""
    return [row if isinstance(row, str) else row[0] for row in TABLE["counters"][counter]["steps"][:count]]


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

    def card(self, data=None, **saved):
        path = self.root / "auto.sav"
        path.write_bytes(slot(**saved) if data is None else data)
        return reader.read(self.root)

    def facts(self, card):
        return {fact["id"]: fact.get("value") for fact in card["facts"] if "groups" not in fact}

    def cells(self, card, group):
        rows = next((fact["groups"][0]["people"] for fact in card["facts"] if fact["id"] == group), [])
        return [(cell["key"], cell["value"] or f"{cell['done']}/{cell['total']}") for cell in rows]


class Card(Case):
    def test_tracked_tale_and_what_waits_in_it(self):
        tale = "m_li_duel_armor"
        card = self.card(done=[f"{tale}/t_accept", *LEGEND[:3], *KATANA[:2]], running=[f"{tale}/t_defeat_assassins"], point=KOMODA,
                         tracked=tale, talent=2, supplies=1289, flowers=40)
        self.assertEqual((card["place"], card["chapter"], card["objective"]),
                         ("Izuhara - Komoda Town", "The Six Blades of Kojiro", "Locate the Straw Hat Assassins in Toyotama"))
        self.assertEqual(card["progress"]["objective_desc"], card["objective"])
        self.assertEqual(self.facts(card), {"legend": TABLE["legends"]["names"][3]["en"], "sakai_katana": "2/6", "technique_points": "2",
                                            "supplies": "1,289", "flowers": "40"})
        self.assertEqual([fact["id"] for fact in card["facts"]], ["legend", "stances", "sakai_katana", "technique_points", "supplies", "flowers"])

    def test_without_a_tracked_tale_the_act_speaks(self):
        acts = [step for step, _ in TABLE["acts"]]
        card = self.card(done=acts[:2], running=["m_gp_escape/t_defeat_first_encounter"], point=KOMODA)
        self.assertEqual((card["chapter"], card["objective"]), ("Act II: Reclaim Castle Shimura", None))
        self.assertNotIn("objective", card["proven"])
        self.assertNotIn("objective_desc", card["progress"])

    def test_the_night_of_the_landing(self):
        card = self.card(island=None)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), (None, "Prologue", None))
        self.assertNotIn("place", card["proven"])
        self.assertEqual(self.facts(card)["legend"], "The Broken Samurai")
        self.assertNotIn("sakai_katana", self.facts(card))

    def test_place_is_the_smallest_zone_then_the_county(self):
        self.assertEqual(self.card(point=(-205, -4648))["place"], "Izuhara - Golden Temple")
        self.assertEqual(self.card(point=(110, 2602))["place"], "Toyotama - Castle Shimura")
        self.assertEqual(self.card(island="iki", point=SAKAI)["place"], "Iki - Fort Sakai")
        self.assertIsNone(self.card(point=(90000, 90000))["place"])

    def test_counters(self):
        card = self.card(done=[*steps("inari", 3), *steps("bamboo", 16), *steps("banners", 7), "m_gp_yuna_backstab/t_end"], point=KOMODA,
                         freed=steps("occupied", 5), running=["m_gp_ishikawa_intro/t_talkto_inn_keeper"])
        self.assertEqual(self.cells(card, "story"), [("journey", "1/24")])
        self.assertEqual(self.cells(card, "activities"), [("inari", "3/49"), ("bamboo", "16/16"), ("occupied", "5/56")])
        self.assertEqual(self.cells(card, "collections"), [("banners", "7/80")])
        self.assertEqual(self.cells(card, "iki"), [])

    def test_a_place_counts_when_it_is_freed_and_not_when_it_was_found(self):
        places = steps("occupied", 4)
        self.assertEqual(self.cells(self.card(done=places[:3], freed=places[3:]), "activities"), [("occupied", "1/56")])

    def test_either_end_of_a_tale_counts(self):
        two = next(row for row in TABLE["counters"]["tales"]["steps"] if not isinstance(row, str))
        for end in two:
            self.assertEqual(self.card(done=[end])["progress"]["tales"], 1)
        self.assertEqual(self.card(done=two)["progress"]["tales"], 1)

    def test_a_tale_is_over_when_nothing_in_it_runs(self):
        tale = "m_gp_yuna_backstab"
        self.assertEqual(self.card(done=[f"{tale}/t_one"], running=[f"{tale}/t_two"])["progress"]["journey"], 0)
        self.assertEqual(self.card(done=[f"{tale}/t_one"])["progress"]["journey"], 1)
        self.assertEqual(self.card(running=[f"{tale}/t_one"])["progress"]["journey"], 0)

    def test_the_other_island(self):
        done = [*steps("iki_records", 2), *steps("iki_archery", 1)]
        self.assertEqual(self.cells(self.card(done=done, point=KOMODA), "iki"), [])              # a record of Iki lies on Tsushima
        there = [("iki_archery", "1/8"), ("iki_records", "2/25")]
        self.assertEqual(self.cells(self.card(done=done, island="iki", point=SAKAI), "iki"), there)
        back = self.card(done=[*done, TABLE["journey"]["iki"][0] + "/t_end"], point=KOMODA)
        self.assertEqual(self.cells(back, "iki"), [("iki_journey", "1/9"), *there])

    def test_stances_are_pictures(self):
        card = self.card(done=[TABLE["stances"][name][0] for name in ("stone", "wind")])
        self.assertEqual(self.cells(card, "stances"), [("stone", "1/1"), ("water", "0/1"), ("wind", "1/1"), ("moon", "0/1")])

    def test_the_seventh_upgrade_belongs_to_a_second_playthrough(self):
        self.assertEqual(self.facts(self.card(done=KATANA[:6]))["sakai_katana"], "6/6")
        self.assertEqual(self.facts(self.card(done=KATANA[:6], running=KATANA[6:]))["sakai_katana"], "6/7")
        self.assertEqual(self.facts(self.card(done=KATANA))["sakai_katana"], "7/7")

    def test_capitals_of_a_name_do_not_count(self):
        self.assertTrue(any(name != name.lower() for name in LEGEND))
        self.assertEqual(self.card(done=LEGEND)["progress"]["legend"], 10)

    def test_nothing_in_the_bag(self):
        facts = self.facts(self.card())
        self.assertEqual((facts["supplies"], facts["flowers"], facts["technique_points"]), ("0", "0", "0"))

    def test_every_shown_number_is_proven(self):
        done = [step for counter in TABLE["counters"] for step in steps(counter, 2)]
        card = self.card(done=[*done, *KATANA[:1]], freed=steps("occupied", 2), island="iki", point=SAKAI)
        shown = {fact["id"] for fact in card["facts"] if "groups" not in fact}
        shown |= {cell["key"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        self.assertEqual(shown, set(card["fact_sources"]))
        self.assertLessEqual(set(card["fact_sources"].values()), set(card["proven"]))
        self.assertFalse(card["unproven"])


class Files(Case):
    def test_the_slot_written_last(self):
        for age, name in enumerate(("manual_0012.sav", "auto.sav", "backup_03.sav", "user.sav")):
            path = self.root / name
            path.write_bytes(slot(supplies=100 + age))
            os.utime(path, (1_600_000_000 + age, 1_600_000_000 + age))
        self.assertEqual(self.facts(reader.read(self.root))["supplies"], "102")                  # user.sav holds settings
        self.assertEqual(self.facts(reader.read(self.root / "manual_0012.sav"))["supplies"], "100")
        self.assertFalse(reader.read(self.root / "user.sav")["facts"])

    def test_spoiled_slots(self):
        whole = slot(done=[*steps("inari", 9), *KATANA[:3]], running=["m_gp_escape/t_end"], point=KOMODA, supplies=9)
        self.assertTrue(self.card(whole)["facts"])
        for data in (b"", b"\0" * 64, whole[:-1], whole + b"\0", whole[: len(whole) // 2], b"NOT A SLOT" * 100):
            self.assertFalse(self.card(data)["facts"])
        chance = random.Random(2215430)
        for _ in range(300):
            data = bytearray(whole)
            for _ in range(chance.randint(1, 6)):
                data[chance.randrange(8, len(data))] = chance.randrange(256)
            self.assertIsInstance(self.card(bytes(data))["facts"], list)

    def test_no_slot(self):
        self.assertFalse(reader.read(self.root)["facts"])
        self.assertFalse(reader.read(self.root / "nowhere")["facts"])


class Words(Case):
    def test_every_language(self):
        tale = "m_li_duel_armor"
        done = [*(step for counter in TABLE["counters"] for step in steps(counter, 1)), *KATANA[:1]]
        seen = set()
        for code in LANGUAGES:
            self.language(code)
            card = self.card(done=done, running=[f"{tale}/t_defeat_assassins"], tracked=tale, island="iki", point=SAKAI)
            groups = [group for fact in card["facts"] for group in fact.get("groups", ())]
            words = [card["place"], card["chapter"], card["objective"], *(fact["label"] for fact in card["facts"] if "groups" not in fact),
                     *(group["label"] for group in groups), *(cell["name"] for group in groups for cell in group["people"])]
            self.assertTrue(all(isinstance(word, str) and word.strip() for word in words), (code, words))
            seen.add(json.dumps(words))
        self.assertEqual(len(seen), 7)

    def test_ukrainian_words_and_english_names(self):
        self.language("uk")
        card = self.card(tracked="m_gp_escape", point=KOMODA)
        self.assertEqual((card["place"], card["chapter"]), ("Izuhara - Komoda Town", "Escape Komoda"))
        self.assertEqual({fact["id"]: fact.get("label") for fact in card["facts"]}["legend"], "Легенда")

    def test_table(self):
        self.assertEqual(TABLE["_source"]["fallbacks"], {"uk": "en"})
        self.assertTrue(all(len(value) == 64 for value in TABLE["_source"]["files"].values()))
        counted = {counter: len(row["steps"]) for counter, row in TABLE["counters"].items()}
        self.assertEqual(counted, {"tales": 61, "mythic": 7, "inari": 49, "springs": 18, "haiku": 19, "bamboo": 16, "shinto": 16,
                                   "lighthouses": 8, "pillars": 23, "duels": 25, "occupied": 56, "banners": 80, "artifacts": 50,
                                   "records": 40, "crickets": 20, "iki_tales": 8, "iki_occupied": 6, "iki_memories": 5,
                                   "iki_sanctuaries": 9, "iki_archery": 8, "iki_records": 25, "iki_banners": 30})
        self.assertEqual({key for keys in reader.GROUPS.values() for key in keys}, {*counted, "journey", "iki_journey"})
        for row in TABLE["counters"].values():
            flat = [step for steps_ in row["steps"] for step in ([steps_] if isinstance(steps_, str) else steps_)]
            self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual((len(TABLE["legends"]["names"]), len(LEGEND), len(KATANA)), (11, 10, 7))
        self.assertTrue(all(0 <= name < len(TABLE["names"]) for rows in TABLE["places"].values() for name, *_ in rows))
        lines = {line for _, tale in TABLE["tales"].values() for line in tale.values()}
        self.assertEqual(lines, set(range(len(TABLE["lines"]))))


@unittest.skipUnless((STAGES / "stage_07/auto.sav").is_file(), "the stages stay with their owner")
class Stages(Case):
    def test_stages(self):
        cards = [reader.read(STAGES / f"stage_{number:02d}") for number in range(1, 8)]
        self.assertEqual([card["place"] for card in cards],
                         [None, "Izuhara - Komoda Town", "Izuhara - Hiyoshi", "Izuhara - Hiyoshi", "Toyotama - Umugi",
                          "Toyotama - Kushi Grasslands", "Kamiagata - Kin"])
        self.assertEqual([card["chapter"] for card in cards],
                         ["Prologue", "Escape Komoda", "The Tale of Sensei Ishikawa", "Act II: Reclaim Castle Shimura",
                          "The Six Blades of Kojiro", "The Conspirator", "Act IV: Reclaim Tsushima Island"])
        self.assertEqual([[card["progress"][key] for card in cards] for key in ("journey", "tales", "inari", "duels", "sakai_katana")],
                         [[0, 0, 1, 10, 14, 16, 24], [0, 0, 0, 9, 32, 49, 60], [0, 0, 0, 2, 8, 27, 44], [0, 0, 1, 3, 9, 14, 25],
                          [0, 0, 0, 2, 3, 4, 6]])


if __name__ == "__main__":
    unittest.main()
