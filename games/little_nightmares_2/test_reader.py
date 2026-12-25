"""Little Nightmares II: slots and profiles built here value by value, the words, and the numbers of real saves."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE.parents[1] / "tests"), str(HERE)]
import tables  # noqa: E402
from nightmares_saves import boards, profile, progression  # noqa: E402
from ddsaves import little_nightmares_2 as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("little_nightmares_2")
STAGES = HERE / "stages"
SCHOOL, CITY, LAST = "PLVL_School", "PLVL_PaleCity", "PLVL_Transmission"
REMAINS = [name for names in tables.REMAINS.values() for name in names]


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

    def write(self, data, name="ProgressionMetaData_0.sav", age=0):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (1_600_000_000 - age, 1_600_000_000 - age))
        return path

    def card(self, level, hats=(), remains=(), **numbers):
        self.write(profile(hats, remains), "MetaData.sav")
        return reader.read(self.write(progression(level, **numbers)))

    def facts(self, card):
        return {fact["id"]: fact["value"] for fact in card["facts"] if "groups" not in fact}

    def hats(self, card):
        group = next((fact["groups"][0] for fact in card["facts"] if fact["id"] == "hats"), {"label": None, "people": []})
        return group["label"], [cell["name"] for cell in group["people"]]


class Card(Case):
    def test_everything_at_once(self):
        card = self.card(SCHOOL, ["MASK_PAPERBAG", "MASK_SCOUT", "MASK_FOOTBALL"], REMAINS[:6], deaths=1310, broken=7, defeated=12, held=200.9,
                         seconds=40207.4)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("School", "School", None))
        self.assertEqual(self.facts(card), {"here_remains": "2 / 6", "remains": "6 / 18", "hand_held": "3:20", "deaths": "1,310", "kills_total": "12",
                                            "broken": "7", "save_time": "11 h 10 min"})
        self.assertEqual(self.hats(card), ("Hats · 2/9", ["Paper bag", "Raccoon cap", "Soccer ball"]))

    def test_nothing_is_named_before_it_is_found(self):
        card = self.card(SCHOOL)
        self.assertEqual((card["place"], card["facts"]), ("School", []))
        self.assertNotIn("here_remains", card["progress"])

    def test_the_chapters_have_their_own_remains(self):
        for level, names in tables.REMAINS.items():
            shown = self.facts(self.card(level, remains=REMAINS))
            self.assertEqual(shown.get("here_remains"), f"{len(names)} / {len(names)}" if names else None, level)
            self.assertEqual(shown["remains"], "18 / 18")
        self.assertEqual(self.facts(self.card(CITY, remains=["KID_1"]))["here_remains"], "1 / 4")

    def test_a_find_counts_once_and_unknown_ones_do_not(self):
        card = self.card(SCHOOL, ["MASK_SCOUT", "MASK_SCOUT", "MASK_NEW"], ["KID_SCHOOL_BOAT", "KID_SCHOOL_BOAT", "KID_NEW"])
        self.assertEqual((self.facts(card)["here_remains"], self.facts(card)["remains"]), ("1 / 6", "1 / 18"))
        self.assertEqual(self.hats(card), ("Hats · 1/9", ["Raccoon cap", "Hats"]))

    def test_an_unknown_level(self):
        card = self.card("PLVL_Another", remains=REMAINS[:1], deaths=2)
        self.assertEqual((card["place"], self.facts(card)), (None, {"remains": "1 / 18", "deaths": "2"}))
        self.assertNotIn("place", card["proven"])

    def test_every_shown_number_is_proven(self):
        card = self.card(SCHOOL, tables.HATS, REMAINS, deaths=1, broken=1, defeated=1, held=1.0, seconds=60.0)
        shown = {cell["key"] for fact in card["facts"] for group in fact.get("groups", []) for cell in group["people"]}
        shown |= {fact["id"] for fact in card["facts"] if "groups" not in fact}
        self.assertEqual(len(shown), 12 + 7)
        self.assertLessEqual({card["fact_sources"][key] for key in shown}, set(card["proven"]))
        self.assertLessEqual(set(card["proven"]) - {"place", "chapter"}, set(card["progress"]))


class Files(Case):
    def test_the_profile_of_the_same_account(self):
        self.write(profile(["MASK_SCOUT"]), "MetaData_111.sav")
        self.write(profile(["MASK_TINCAN"]), "MetaData_222.sav")
        self.write(progression(SCHOOL), "ProgressionMetaData_222_1.sav", age=50)
        self.write(progression(CITY), "ProgressionMetaData_111_0.sav")
        card = reader.read(self.root)
        self.assertEqual((card["place"], self.hats(card)[1]), ("Pale City", ["Raccoon cap"]))
        self.assertEqual(self.hats(reader.read(self.root / "ProgressionMetaData_222_1.sav"))[1], ["Tin can"])

    def test_the_world_of_a_slot_leads_to_its_numbers(self):
        self.write(progression(CITY), "ProgressionMetaData_1.sav", age=90)
        self.write(progression(SCHOOL), "ProgressionMetaData_0.sav")
        self.assertEqual(reader.read(self.write(b"the world", "Data_1.sav"))["place"], "Pale City")
        self.assertEqual(reader.read(self.write(profile(), "MetaData.sav"))["place"], "School")

    def test_a_slot_without_a_profile_or_with_a_spoiled_one(self):
        path = self.write(progression(SCHOOL, deaths=4))
        self.assertEqual(self.facts(reader.read(path)), {"deaths": "4"})
        whole = profile(["MASK_SCOUT"], REMAINS)
        for size in range(0, len(whole), 9):
            self.write(whole[:size], "MetaData.sav")
            self.assertEqual((reader.read(path)["place"], self.facts(reader.read(path))), ("School", {"deaths": "4"}))

    def test_where_the_game_keeps_them(self):
        def place(local="", proton=(), installed=()):
            with patch.dict(os.environ, LOCALAPPDATA=str(local)), patch.object(reader, "proton_user", return_value=list(proton)), \
                    patch.object(reader, "game_dirs", return_value=list(installed)):
                return reader.read()["place"]

        self.write(progression(SCHOOL), "Local/Helios/Saved/SaveGames/ProgressionMetaData_7_0.sav", age=9)
        self.assertEqual(place(self.root / "Local"), "School")
        self.write(progression(CITY), "pfx/AppData/Local/Helios/Saved/SaveGames/ProgressionMetaData_7_0.sav", age=9)
        self.assertEqual(place(proton=[self.root / "pfx"]), "Pale City")
        self.write(progression(LAST), "game/Helios/Saved/SaveGames/ProgressionMetaData_0.sav", age=5)
        self.assertEqual(place(self.root / "Local", installed=[self.root / "game"]), "Transmission")
        self.write(progression("PLVL_Hospital"), "game/EnhancedEdition/Helios/Saved/SaveGames/ProgressionMetaData_0.sav")
        self.assertEqual(place(self.root / "Local", installed=[self.root / "game"]), "Hospital")

    def test_a_cut_file_and_noise(self):
        whole = progression(SCHOOL, deaths=2, seconds=99.0)
        for size in range(0, len(whole), 5):
            self.assertEqual(reader.read(self.write(whole[:size]))["facts"], [])
        for at in range(0, len(whole), 3):
            self.assertIsInstance(reader.read(self.write(whole[:at] + b"\xff\xff\xff" + whole[at + 3:]))["facts"], list)

    def test_impossible_numbers(self):
        for numbers in ({"deaths": -1}, {"held": float("nan")}, {"seconds": float("inf")}, {"broken": "many"}):
            self.assertEqual(self.card(SCHOOL, **numbers)["facts"], [], numbers)
        self.assertEqual(reader.read(self.write(boards("__Manager_<MetaGameProgression>", "MetaGameProgressionChalkboard", {})))["facts"], [])

    def test_missing_paths(self):
        for path in (self.root / "none", self.root / "MetaData.sav", self.root):
            card = reader.read(path)
            self.assertEqual((card["place"], card["facts"]), (None, []))


class Words(Case):
    def test_every_language(self):
        seen = {}
        for code in LANGUAGES:
            self.language(code)
            card = self.card(SCHOOL, tables.HATS, REMAINS, deaths=1, broken=1, defeated=1, held=60.0, seconds=60.0)
            label, hats = self.hats(card)
            seen[code] = [card["place"], label, *hats, *(fact["label"] for fact in card["facts"] if "groups" not in fact)]
            self.assertTrue(all(seen[code]), code)
            self.assertEqual(len(set(hats)), 12, code)
        self.assertEqual(len({json.dumps(words) for words in seen.values()}), len(LANGUAGES))

    def test_the_shipped_table(self):
        self.assertEqual({level: tuple(row["remains"]) for level, row in TABLE["chapters"].items()}, tables.REMAINS)
        self.assertEqual((len(set(REMAINS)), len(TABLE["counted"]), len(TABLE["hats"])), (18, 9, 12))
        self.assertLessEqual(set(TABLE["counted"]), set(TABLE["hats"]))
        self.assertTrue(TABLE["_source"]["own_words"])
        for words in [*(row["name"] for row in TABLE["chapters"].values()), *TABLE["hats"].values(), *TABLE["words"].values()]:
            self.assertEqual(set(words), set(LANGUAGES))

    def test_the_words_of_the_achievements_must_still_be_there(self):
        said = {key: dict(zip(tables.STEAM, forms, strict=True)) for key, forms, _ in tables.CHAPTERS.values()}
        said = {key: {language: ["", f"… {form} …"] for language, form in texts.items()} for key, texts in said.items()}
        with patch.object(tables, "achievements", return_value=said):
            self.assertEqual(tables.build(b"")["chapters"][SCHOOL]["name"], TABLE["chapters"][SCHOOL]["name"])
            said["KidsSchool"]["en"] = ["", "another text"]
            with self.assertRaisesRegex(ValueError, "KidsSchool says it in another way"):
                tables.build(b"")


@unittest.skipUnless((STAGES / "stage_05_hospital").is_dir(), "the stages stay on the maintainer's machine")
class Real(Case):
    def test_known_answers(self):
        rows = []
        for path in sorted(STAGES.glob("stage_*")):
            card = reader.read(path)
            rows.append((card["place"], self.facts(card).get("here_remains"), self.facts(card)["deaths"], self.facts(card)["hand_held"]))
            self.assertEqual((self.facts(card)["remains"], self.hats(card)[0], len(self.hats(card)[1])), ("18 / 18", "Hats · 9/9", 10))
        self.assertEqual(rows, [("Transmission", None, "290", "1:31"), ("Wilderness", "4 / 4", "310", "1:31"), ("School", "6 / 6", "336", "3:20"),
                                ("Pale City", "4 / 4", "401", "3:21"), ("Hospital", "4 / 4", "419", "3:59")])

    def test_the_save_itself_says_what_belongs_to_a_chapter(self):
        """The lists the achievements keep in the profile are the lists of the table."""
        profile_file = next(STAGES.glob("stage_01*/MetaData.sav"))
        managers = reader.helios(profile_file.read_bytes())["managers"]
        lists = []
        for boards_of in managers.values():
            for records in boards_of.values():
                for key, record in records.items():
                    if "/AchievementReferences/" in key and isinstance(record, dict) and "raw_hex" in record:
                        lists.append({part.decode("latin-1") for part in bytes.fromhex(record["raw_hex"]).replace(b"\0", b" ").split() if b"_" in part})
        for wanted in [set(REMAINS), *(set(names) for names in tables.REMAINS.values() if names), set(tables.COUNTED)]:
            self.assertIn(wanted, lists)


if __name__ == "__main__":
    unittest.main()
