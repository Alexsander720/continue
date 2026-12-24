"""Crash Bandicoot N. Sane Trilogy: slots made here value by value, and the numbers of real ones."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE.parents[1] / "tests"), str(HERE)]
from crash_saves import save, session  # noqa: E402
from ddsaves import crash_bandicoot as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("crash_bandicoot")
STAGES = HERE / "stages"
TOAD, BONE, WADER = "crash3/l301_toadvillage/l301_toadvillage", "crash3/l304_boneyard/l304_boneyard", "crash3/l320_tombwader/l320_tombwader"
TINY, HIGH = "crash3/bosses/b301_tinytiger/b301_tinytiger", "crash3/l307_hangemhigh/l307_hangemhigh"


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

    def slot(self, number, data, age=0):
        path = self.root / f"SAVE_{number}.sav"
        path.write_bytes(data)
        os.utime(path, (1_600_000_000 - age, 1_600_000_000 - age))
        return path

    def card(self, *slots):
        """The card of these slots alone; the last one is the newest."""
        for old in self.root.glob("*.sav"):
            old.unlink()
        for age, (number, data) in enumerate(reversed(slots)):
            self.slot(number, data, age)
        return reader.read(self.root)

    def facts(self, card):
        return {fact["id"]: fact.get("value") for fact in card["facts"] if "groups" not in fact}

    def cells(self, card, group):
        rows = next((fact["groups"][0]["people"] for fact in card["facts"] if fact["id"] == group), [])
        return [(cell["key"], cell["value"] or f"{cell['done']}/{cell['total']}") for cell in rows]


class Card(Case):
    def test_last_level_and_what_is_left_there(self):
        card = self.card((8, save(4, TOAD, {TOAD: session(2, ["crystal"], [5544, 6023], 2)}, lives=7, crystals=1, relics=(0, 1, 0))))
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Toad Village", "Crash Bandicoot 3: Warped", None))
        self.assertEqual(self.facts(card), {"completion": "4%", "boss_ahead": "Tiny Tiger", "lives": "7", "best_time": "0:55.44", "relic_time": "0:44.03"})
        self.assertEqual(self.cells(card, "on_level"), [("crystal", "1/1"), ("gem_clear", "0/1"), ("relic_gold", "1/1")])
        self.assertEqual(self.cells(card, "collected"), [("stages", "1/31"), ("crystals", "1/25"), ("relics", "1/31"), ("relics_gold", "1")])
        self.assertEqual(self.cells(card, "colored_gems"), [])                    # nothing to show before the first one
        pictures = {fact["id"]: fact.get("picture") for fact in card["facts"]}
        self.assertEqual(pictures["relic_time"], "relic_platinum")

    def test_hint_of_the_game_speaks_until_its_gem_is_found(self):
        def hint(last, **found):
            levels = {path: session(1, things) for path, things in found.items()}
            return self.card((8, save(9, last, levels)))["objective"]

        wader, bone, high = "A special Gem lies at the end of the Death Route.", "Unlock a new path by earning the Red Gem elsewhere.", HIGH
        self.assertEqual(hint(WADER, **{WADER: ["crystal", "gem_clear"]}), wader)
        self.assertIsNone(hint(WADER, **{WADER: ["crystal", "gem_blue"]}))
        self.assertEqual(hint(BONE, **{BONE: ["crystal", "gem_clear"], high: ["gem_yellow"]}), bone)      # the gem lies in another level
        self.assertIsNone(hint(BONE, **{BONE: ["crystal"], "crash3/l312_deeptrouble/l312_deeptrouble": ["gem_red"]}))
        waves = "crash3/l305_makinwaves/l305_makinwaves"
        self.assertEqual(hint(waves, **{waves: []}), "Complete the course to earn the Power Crystal.")
        self.assertIsNone(hint(waves, **{waves: ["crystal"]}))

    def test_all_colored_gems(self):
        last = "crash3/l325_buglite/l325_buglite"
        colors = {WADER: ["gem_blue"], HIGH: ["gem_yellow"], "crash3/l312_deeptrouble/l312_deeptrouble": ["gem_red"],
                  "crash3/l313_hightime/l313_hightime": ["gem_purple"]}
        rows = {path: session(1, things) for path, things in colors.items()}
        card = self.card((8, save(60, last, {**rows, last: session(1, ["crystal"])}, gems=4)))
        self.assertEqual(card["objective"], "Unlock a new path by earning all of the Colored Gems.")
        self.assertEqual(self.cells(card, "colored_gems"), [("gem_blue", "1/1"), ("gem_green", "0/1"), ("gem_purple", "1/1"),
                                                            ("gem_red", "1/1"), ("gem_yellow", "1/1")])
        rows["crash3/l323_flamingpassion/l323_flamingpassion"] = session(1, ["gem_green"])
        self.assertIsNone(self.card((8, save(60, last, {**rows, last: session(1, ["crystal"])}, gems=5)))["objective"])

    def test_boss_and_the_next_one(self):
        card = self.card((9, save(10, TINY, {TINY: session(1)}, gems=1)))
        self.assertEqual((card["place"], self.facts(card)["boss_ahead"]), ("Tiny Tiger", "Dingodile"))
        self.assertEqual((self.cells(card, "on_level"), self.cells(card, "collected")), ([], [("gems", "1/47"), ("bosses", "1/5")]))
        bosses = {f"crash1/bosses/{code}_x/{code}_x": session(1) for code in TABLE["levels"] if code.startswith("b1")}
        card = self.card((1, save(80, "crash1/l127_thegreathall/l127_thegreathall", bosses, keys=1)))
        self.assertEqual((card["place"], card["chapter"]), ("The Great Hall", "Crash Bandicoot"))
        self.assertNotIn("boss_ahead", self.facts(card))
        self.assertEqual(self.cells(card, "collected"), [("keys", "1/2"), ("bosses", "6/6")])

    def test_a_platinum_relic_has_no_next_time(self):
        card = self.card((8, save(4, TOAD, {TOAD: session(2, [], [4400], 3)}, relics=(0, 0, 1))))
        self.assertNotIn("relic_time", self.facts(card))
        self.assertEqual(self.cells(card, "on_level")[-1], ("relic_platinum", "1/1"))

    def test_the_other_two_games(self):
        self.slot(0, save(102, "crash1/l101_nsanitybeach/l101_nsanitybeach"), age=500)
        self.slot(1, save(45, "crash1/l102_junglerollers/l102_junglerollers"), age=90)
        self.slot(2, save(), age=1)                                               # a new slot never played does not count
        self.slot(4, save(), age=2)
        self.slot(8, save(4, TOAD, {TOAD: session()}), age=20)
        card = reader.read(self.root)
        self.assertEqual((card["place"], self.cells(card, "trilogy")), ("Toad Village", [("part_1", "45%")]))
        self.assertEqual(card["progress"]["part_1"], 45)

    def test_a_new_slot(self):
        card = self.card((5, save()))
        self.assertEqual((card["place"], card["chapter"], card["objective"]), (None, "Crash Bandicoot 2: Cortex Strikes Back", None))
        self.assertNotIn("place", card["proven"])

    def test_every_shown_number_is_proven(self):
        card = self.card((0, save(45, "crash1/l101_nsanitybeach/l101_nsanitybeach")),
                         (8, save(30, WADER, {WADER: session(1, ["gem_blue"], [9000], 2)}, gems=3, crystals=2, relics=(1, 1, 1))))
        shown = {cell["key"] for fact in card["facts"] for group in fact.get("groups", []) for cell in group["people"]}
        shown |= {fact["id"] for fact in card["facts"] if "groups" not in fact}
        self.assertTrue(shown)
        self.assertLessEqual(shown, set(card["fact_sources"]))
        self.assertLessEqual({card["fact_sources"][key] for key in shown}, set(card["proven"]))
        self.assertLessEqual(set(card["proven"]) - {"place", "chapter", "objective"}, set(card["progress"]))


class Files(Case):
    def test_spoiled_slots(self):
        whole = save(4, TOAD, {TOAD: session(1, ["crystal"], [5544])}, crystals=1)
        for size in range(0, len(whole), 7):
            card = self.card((8, whole[:size]))
            self.assertIn(card.get("place"), (None, "Toad Village"))
        for at in range(0, len(whole), 5):
            card = self.card((8, whole[:at] + b"\xff\xff\xff" + whole[at + 3:]))
            self.assertIsInstance(card["facts"], list)

    def test_numbers_of_the_load_screen_survive_spoiled_objects(self):
        whole = save(19, TOAD, {TOAD: session()}, lives=6, gems=6, crystals=10)
        card = self.card((8, whole[:-60]))
        self.assertEqual((card["place"], self.facts(card)), ("Toad Village", {"completion": "19%", "lives": "6"}))
        self.assertEqual(self.cells(card, "collected"), [("crystals", "10/25"), ("gems", "6/47")])

    def test_other_files_and_impossible_numbers(self):
        for name in ("ALCHEMYXSAVE_OPTIONS.sav", "GraphicsOptions.sav", "SAVE_12.sav", "SAVE_8.sav.bak"):
            (self.root / name).write_bytes(save(50, TOAD))
        self.slot(0, save(900, TOAD))
        self.slot(1, save(float("nan"), TOAD))
        self.slot(2, save(5, TOAD, lives=-1))
        self.assertEqual(reader.read(self.root)["facts"], [])
        self.assertEqual(reader.read(self.root / "none")["facts"], [])

    def test_names_of_the_file_on_other_systems(self):
        for name in ("ALCHEMYXSAVE_8.sav", "MACK_8.sav", "save_8.SAV"):
            path = self.root / name
            path.write_bytes(save(4, TOAD))
            self.assertEqual(reader.read(self.root)["place"], "Toad Village")
            path.unlink()


class Words(Case):
    def test_every_language(self):
        slots = [(0, save(45, "crash1/l101_nsanitybeach/l101_nsanitybeach")),
                 (8, save(30, WADER, {WADER: session(1, ["gem_blue"], [9000], 2), TINY: session()}, gems=3, crystals=2, relics=(1, 1, 1)))]
        seen = {}
        for code in LANGUAGES:
            self.language(code)
            card = self.card(*slots)
            seen[code] = [fact.get("label") or fact["groups"][0]["label"] for fact in card["facts"]]
            seen[code] += [cell["name"] for fact in card["facts"] for cell in fact.get("groups", [{"people": []}])[0]["people"]]
            self.assertTrue(all(seen[code]), code)
            self.assertEqual(card["place"], "Tomb Wader")
        self.assertEqual(len({json.dumps(words) for words in seen.values()}), len(LANGUAGES))

    def test_the_games_own_languages(self):
        self.language("de")
        card = self.card((0, save(5, "crash1/bosses/b101_papupapu/b101_papupapu")))
        self.assertEqual(card["place"], "Papu-Papu")
        self.language("es")
        self.assertEqual(self.card((8, save(9, WADER, {WADER: session()})))["objective"], "Una gema especial te aguarda al final de la ruta de la muerte.")
        self.language("ru")
        card = self.card((8, save(4, TOAD, {TOAD: session(1, [], [5544], 0)})))
        self.assertEqual(self.facts(card)["best_time"], "0:55,44")

    def test_table(self):
        self.assertEqual({part: sum(code[1] == part and "relics" in row for code, row in TABLE["levels"].items()) for part in "123"},
                         {"1": 27, "2": 27, "3": 31})
        for code, row in TABLE["levels"].items():
            self.assertTrue(row["name"]["en"], code)
            if "relics" in row:
                self.assertEqual(sorted(row["relics"], reverse=True), row["relics"], code)       # sapphire, gold, platinum
            if "goal" in row:
                self.assertIn(row["goal"], (*reader._THINGS.values(), "colored"), code)
        self.assertEqual(len(TABLE["_source"]["files"]), 5)
        self.assertTrue(all(len(digest) == 64 for digest in TABLE["_source"]["files"].values()))
        for words in TABLE["words"].values():
            self.assertEqual(set(words), set(LANGUAGES))


@unittest.skipUnless((STAGES / "stage_05").is_dir(), "the stages stay on the maintainer's machine")
class Real(Case):
    def test_stages(self):
        def row(name):
            card = reader.read(STAGES / name)
            return (card["place"], self.facts(card)["completion"], *(card["progress"].get(key) for key in ("stages", "crystals", "gems", "relics", "bosses")))

        self.assertEqual(row("stage_01"), (None, "0%", 0, 0, 0, 0, 0))
        self.assertEqual(row("stage_03"), ("Under Pressure", "4%", 2, 2, 2, 0, 0))
        self.assertEqual(row("stage_05"), ("Dingodile", "19%", 10, 10, 6, 1, 2))

    def test_levels_add_up_to_the_load_screen(self):
        """Gems, crystals, keys and relics counted level by level are the numbers the game keeps for its load screen."""
        files = sorted(STAGES.glob("*/*.sav"))
        self.assertGreater(len(files), 10)
        for path in files:
            slot = reader._slot(path)
            known = {code: row for code, row in TABLE["levels"].items() if code[1] == slot["part"]}
            levels = reader._levels(slot, known)
            found = [thing for level in levels.values() for thing in level["found"]]
            count = slot["count"]
            gems = sum(thing.startswith("gem_") for thing in found)
            self.assertEqual((found.count("crystal"), found.count("key")), (count["crystal"], count["key"]), path)
            self.assertIn(count["gem"] - gems, (0, 1) if slot["part"] == "3" else (0,), path)          # one gem for the relics
            self.assertEqual([sum(level["relic"] == kind for level in levels.values()) for kind in (1, 2, 3)],
                             [count[kind] for kind in ("sapphire", "gold", "platinum")], path)
            for code, level in levels.items():
                self.assertLessEqual(set(level["found"]), set(known[code].get("holds", level["found"])), (path, code))
                if level["best"]:
                    times = known[code]["relics"]
                    self.assertEqual(level["relic"], sum(level["best"] <= time for time in times), (path, code))


if __name__ == "__main__":
    unittest.main()
