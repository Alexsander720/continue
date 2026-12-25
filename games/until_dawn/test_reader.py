"""Until Dawn: cards from saves built here, the generator of the table, and the numbers of real saves."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
import tables  # noqa: E402
from ddsaves import until_dawn as reader  # noqa: E402
from ddsaves._common import table  # noqa: E402

TABLE = table("until_dawn")
STAGES = HERE / "stages"
CLUE = {line: [clue for clue, own in TABLE["clues"].items() if own == line] for line in TABLE["lines"]}


def save(title="SMG013_65157", clues=(), totems=(), events=(), dead=(), friends=tuple(TABLE["characters"])):
    """The parts of a save the card reads, the way gvas.py hands them over."""
    def tracker(known, found):
        return [(key, "ECollectibleStatus::Seen" if key in found else "ECollectibleStatus::Locked") for key in known]
    return {"GameSaveVersionData": {"ChapterNameKey": title},
            "GlobalStateSaveData": {"StateBools": [("SomethingElseDead", {"bValue": True}), *((key, {"bValue": key in dead}) for key in friends)]},
            "GameSaveData": {"ClueTracker": tracker(TABLE["clues"], clues), "TotemTracker": tracker(TABLE["totems"], totems),
                             "ButterflyTracker": [(key, 1) for key in events]}}


class Case(unittest.TestCase):
    def setUp(self):
        change = patch.dict(os.environ, CONTINUE_LANG="en")
        change.start()
        self.addCleanup(change.stop)

    def card(self, props):
        return reader._card(props, HERE / "tables.py")

    def fact(self, card, name):
        return next((fact for fact in card["facts"] if fact["id"] == name), None)


class Card(Case):
    def test_numbers(self):
        card = self.card(save(clues=CLUE["Miners"][:3], totems=list(TABLE["totems"])[:2], events=TABLE["butterflies"][:5]))
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Ten Hours Until Dawn",) * 2 + (None,))
        self.assertEqual([self.fact(card, name)["value"] for name in ("alive_count", "clues", "totems", "butterflies")],
                         ["8 / 8", "3 / 79", "2 / 36", "5 / 22"])
        self.assertEqual([fact["id"] for fact in card["facts"] if fact.get("extra")], ["clue_lines", "totem_kinds"])

    def test_who_is_alive(self):
        card = self.card(save(dead=["CallforwardMattDead"]))
        alive = self.fact(card, "alive_count")
        self.assertEqual((alive["value"], [friend["key"] for friend in alive["people"] if not friend["alive"]]), ("7 / 8", ["Matt"]))

    def test_a_missing_or_second_switch_shows_nobody(self):
        names = tuple(TABLE["characters"])
        for friends in (names[1:], names + names[:1]):
            card = self.card(save(friends=friends))
            self.assertIsNone(self.fact(card, "alive_count"))
            self.assertEqual(self.fact(card, "clues")["value"], "0 / 79")

    def test_lines_and_kinds_are_named_after_the_first_find(self):
        card = self.card(save(clues=CLUE["Psycho"][:2]))
        self.assertEqual([(cell["name"], cell["value"]) for cell in self.fact(card, "clue_lines")["groups"][0]["people"]], [("Mystery Man", "2/32")])
        self.assertIsNone(self.fact(card, "totem_kinds"))

    def test_something_the_tables_do_not_know(self):
        props = save(events=["ButterflyEffectEventResource:999"])
        props["GameSaveData"]["ClueTracker"].append(("CallforwardNewClueFound", "ECollectibleStatus::Seen"))
        props["GameSaveData"]["TotemTracker"].append(("CallforwardTotemDeath01", "ECollectibleStatus::Broken"))
        card = self.card(props)
        self.assertEqual([fact["id"] for fact in card["facts"]], ["alive_count"])

    def test_a_file_without_a_story(self):
        self.assertEqual(self.card({"GameSaveData": {}})["facts"], [])
        self.assertIsNone(self.card(save(title="SMG013_1"))["place"])

    def test_damaged_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "SaveGame0.sav"
            for data in (b"", b"GVAS", b"GVAS" + bytes(200)):
                path.write_bytes(data)
                self.assertEqual(reader.read(path)["facts"], [])


class Names(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(tables.calm("TEN HOURS UNTIL DAWN", "en"), "Ten Hours Until Dawn")
        self.assertEqual(tables.calm("ZEHN STUNDEN BIS ZUM MORGEN", "de"), "Zehn Stunden bis zum Morgen")
        self.assertEqual(tables.calm("¡POR FIN!", "es"), "¡Por fin!")
        self.assertEqual(tables.calm("Memento mori", "pt-br"), "Memento mori")

    def test_the_script_stops_when_the_game_is_another_one(self):
        words = {"en": {key: "X" for key in (*tables.TITLES, *tables.FRIENDS.values(), *tables.LINES.values())}}
        with self.assertRaisesRegex(ValueError, "the game has changed"):
            tables.build(words, {}, {}, {}, {}, {})

    def test_sizes(self):
        self.assertEqual({name: len(TABLE[name]) for name in tables.EXPECTED}, tables.EXPECTED)
        self.assertEqual({line: len(clues) for line, clues in CLUE.items()}, {"HannahAndBeth": 20, "Miners": 27, "Psycho": 32})
        self.assertEqual({list(TABLE["totems"].values()).count(kind) for kind in TABLE["kinds"]}, {6})


@unittest.skipUnless((STAGES / "stage_01_prey").is_dir(), "the saves stay on the maintainer's machine")
class Stages(unittest.TestCase):
    def test_numbers(self):
        numbers = {"stage_01_prey": [8, 35, 16, 9], "stage_02_psychosis": [8, 37, 18, 11], "stage_03_revelation": [8, 70, 25, 19],
                   "stage_04_despair": [8, 75, 28, 20], "crosscheck_haunted": [8, 13, 10, 6], "crosscheck_four_alive": [4, 79, 36, 22],
                   "crosscheck_everything": [8, 79, 36, 22]}
        for stage, expected in numbers.items():
            progress = reader.read(STAGES / stage)["progress"]
            self.assertEqual([progress[key] for key in ("alive_count", "clues", "totems", "butterflies")], expected, stage)


if __name__ == "__main__":
    unittest.main()
