"""Little Nightmares: slots built here value by value, the generator of the table, and the numbers of real saves."""
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE.parents[1] / "tests"), str(HERE)]
import tables  # noqa: E402
from nightmares_saves import slot, text  # noqa: E402
from ddsaves import little_nightmares as reader, little_nightmares_enhanced as enhanced  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("little_nightmares")
STAGES = HERE / "stages"
LEVEL = {path.rsplit("/", 1)[1]: path for path in TABLE["chapters"]}
PRISON, KITCHEN, DEPTHS, HIDEAWAY = (LEVEL[name] for name in ("PLVL_Tutorial", "PLVL_Kitchen", "PLVL_Depths", "PLVL_Hideaway"))


def lying(level, kind):
    return TABLE["chapters"][level]["holds"][kind]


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

    def write(self, data, name="1638_SaveSlot1_meta.sav", age=0):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (1_600_000_000 - age, 1_600_000_000 - age))
        return path

    def card(self, *args, **fields):
        return reader.read(self.write(slot(*args, **fields)))

    def cells(self, card, group):
        rows = next((fact["groups"][0]["people"] for fact in card["facts"] if fact["id"] == group), [])
        return {cell["key"]: f"{cell['done']}/{cell['total']}" for cell in rows}

    def facts(self, card):
        return {fact["id"]: fact["value"] for fact in card["facts"] if "groups" not in fact}


class Card(Case):
    def test_chapter_and_what_lies_there(self):
        card = self.card(PRISON, lying(PRISON, "nomes")[:1] + lying(PRISON, "statues") + ["Light_TutorialStart"], deaths=18, seconds=1892.02)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Prison", "Prison", None))
        self.assertEqual(self.cells(card, "here"), {"here_nomes": "1/3", "here_statues": "2/2"})
        self.assertEqual(self.cells(card, "collected"), {"nomes": "1/13", "statues": "2/10"})
        self.assertEqual(self.facts(card), {"deaths": "18", "save_time": "32 min"})

    def test_a_chapter_of_the_expansion(self):
        card = self.card(DEPTHS, lying(DEPTHS, "flotsam")[:2] + lying(KITCHEN, "nomes"))
        self.assertEqual(card["place"], "The Depths")
        self.assertEqual(self.cells(card, "here"), {"here_flotsam": "2/5"})
        self.assertEqual(self.cells(card, "collected"), {"nomes": f"{len(lying(KITCHEN, 'nomes'))}/13", "flotsam": "2/15"})

    def test_a_kind_appears_after_its_first_find(self):
        card = self.card(KITCHEN)
        self.assertEqual(self.cells(card, "collected"), {})                       # and the bottles of the expansion stay unnamed
        self.assertEqual(set(self.cells(card, "here")), {"here_nomes", "here_statues"})
        self.assertEqual(self.facts(card), {})

    def test_the_same_find_twice_and_unknown_ones(self):
        nome = lying(PRISON, "nomes")[0]
        card = self.card(PRISON, [nome, nome, "Nome_FromAMod"])
        self.assertEqual(self.cells(card, "collected"), {"nomes": "1/13"})

    def test_an_unknown_level_and_none(self):
        for level in ("/Game/Levels/PLVL_Another", None):
            card = self.card(level, lying(PRISON, "statues"), deaths=3)
            self.assertEqual((card["place"], self.cells(card, "here"), self.cells(card, "collected")), (None, {}, {"statues": "2/10"}))
            self.assertNotIn("place", card["proven"])

    def test_every_shown_number_is_proven(self):
        card = self.card(DEPTHS, [thing for row in TABLE["chapters"].values() for things in row["holds"].values() for thing in things],
                         deaths=1, seconds=60)
        shown = {cell["key"] for fact in card["facts"] for group in fact.get("groups", []) for cell in group["people"]}
        shown |= {fact["id"] for fact in card["facts"] if "groups" not in fact}
        self.assertEqual(shown, {"here_flotsam", "nomes", "statues", "flotsam", "deaths", "save_time"})
        self.assertLessEqual({card["fact_sources"][key] for key in shown}, set(card["proven"]))
        self.assertLessEqual(set(card["proven"]) - {"place", "chapter"}, set(card["progress"]))


class Files(Case):
    def test_the_newest_slot_wins(self):
        self.write(slot(KITCHEN), "1638_SaveSlot1_meta.sav", age=90)
        self.write(slot(PRISON), "1638_SaveSlot2_meta.sav")
        self.write(b"another file", "1638_UserMeta.sav")
        self.assertEqual(reader.read(self.root)["place"], "Prison")

    def test_the_big_file_of_a_slot_leads_to_the_small_one(self):
        self.write(slot(KITCHEN), "1638_SaveSlot3_meta.sav")
        self.assertEqual(reader.read(self.write(b"the world", "1638_SaveSlot3.sav"))["place"], "Kitchen")

    def places(self, installed=(), local="", proton=()):
        """The card of each of the two games, when these folders exist."""
        with patch.dict(os.environ, LOCALAPPDATA=str(local)), patch.object(reader, "game_dirs", return_value=list(installed)), \
                patch.object(reader, "proton_user", return_value=list(proton)), patch.object(enhanced, "proton_user", return_value=list(proton)):
            return reader.read()["place"], enhanced.read()["place"]

    def test_where_the_two_games_keep_them(self):
        self.write(slot(PRISON), "Little Nightmares/Atlas/Saved/SaveGames/1_SaveSlot0_meta.sav", age=5)
        self.write(slot(KITCHEN), "Local/Little Nightmares Enhanced Edition/Saved/SaveGames/1_SaveSlot0_meta.sav")
        installed, local = [self.root / "Little Nightmares"], self.root / "Local"
        self.assertEqual(self.places(installed, local), ("Prison", "Kitchen"))    # each only its own, whichever is newer
        self.assertEqual(self.places(installed), ("Prison", None))
        self.assertEqual(self.places(local=local), (None, "Kitchen"))
        self.write(slot(DEPTHS), "pfx/AppData/Local/Little Nightmares Enhanced Edition/Saved/SaveGames/1_SaveSlot0_meta.sav")
        self.assertEqual(self.places(installed, proton=[self.root / "pfx"]), ("Prison", "The Depths"))
        self.write(slot(HIDEAWAY), "Local/Atlas/Saved/SaveGames/1_SaveSlot0_meta.sav")
        self.assertEqual(self.places(local=local), ("The Hideaway", "Kitchen"))

    def test_a_cut_file_and_noise(self):
        whole = slot(PRISON, lying(PRISON, "nomes"), deaths=2, seconds=99)
        for size in range(0, len(whole), 5):
            self.assertEqual(reader.read(self.write(whole[:size]))["facts"], [])
        for at in range(0, len(whole), 3):
            self.assertIsInstance(reader.read(self.write(whole[:at] + b"\xff\xff\xff" + whole[at + 3:]))["facts"], list)
        self.assertEqual(reader.read(self.write(whole + b"\0"))["facts"], [])

    def test_impossible_numbers(self):
        for field in ("TD", "TPT"):
            for value in ("-1", "nan", "inf", "many", "1e999"):
                self.assertEqual(self.card(PRISON, **{field: [value]})["facts"], [], (field, value))
        self.assertEqual(self.facts(self.card(PRISON, TD=[], TPT=[])), {})

    def test_missing_paths(self):
        for path in (self.root / "none", self.root / "none_meta.sav", self.root):
            card = reader.read(path)
            self.assertEqual((card["place"], card["facts"]), (None, []))


class Words(Case):
    def test_every_language(self):
        things = [thing for row in TABLE["chapters"].values() for kind in row["holds"].values() for thing in kind]
        seen = {}
        for code in LANGUAGES:
            self.language(code)
            card = self.card(PRISON, things, deaths=1, seconds=60)
            seen[code] = [card["place"]] + [fact.get("label") or fact["groups"][0]["label"] for fact in card["facts"]]
            seen[code] += [cell["name"] for fact in card["facts"] for cell in fact.get("groups", [{"people": []}])[0]["people"]]
            self.assertTrue(all(seen[code]), code)
        self.assertEqual(len({json.dumps(words) for words in seen.values()}), len(LANGUAGES))
        self.assertEqual([seen[code][0] for code in ("en", "ru", "uk")], ["Prison", "Тюрьма", "Prison"])
        self.assertEqual(seen["zh-cn"][0], "监牢")                                 # only the Enhanced Edition says it

    def test_the_shipped_table(self):
        total = {kind: sum(len(row["holds"].get(kind, ())) for row in TABLE["chapters"].values()) for kind in tables.EXPECTED}
        self.assertEqual(total, tables.EXPECTED)
        self.assertEqual(len(TABLE["chapters"]), 9)
        sums = [*TABLE["_source"]["files"].values(), *TABLE["_source"]["enhanced_edition"].values()]
        self.assertEqual((len(sums), {len(digest) for digest in sums}), (10, {64}))
        for words in TABLE["words"].values():
            self.assertEqual(set(words), set(LANGUAGES))


def package(names, rows):
    """A data table of Unreal Engine 4 in one file: rows of name fields, a text key and a list of structures."""
    index = {name: at for at, name in enumerate(names)}

    def name(value):
        return struct.pack("<ii", index[value], 0)

    def field(key, kind, raw, inner=None):
        return name(key) + name(kind) + struct.pack("<ii", len(raw), 0) + (name(inner) if inner else b"") + b"\0" + raw

    body = name("None") + bytes(4) + struct.pack("<i", len(rows)) + b"".join(name(key) + row(name, field) + name("None") for key, row in rows)
    head = struct.pack("<I", 0x9E2A83C1) + bytes(16) + struct.pack("<i", 0) + bytes(4) + text("None") + bytes(4)
    listed = b"".join(text(value) + bytes(4) for value in names)
    at = len(head) + 8 + 8 + 8
    place = at + len(listed)
    start = place + 40
    return (head + struct.pack("<ii", len(names), at) + bytes(8) + struct.pack("<ii", 1, place) + listed
            + bytes(28) + struct.pack("<i", start) + bytes(8) + body)


class Generator(unittest.TestCase):
    def test_a_table_of_the_game(self):
        names = ["None", "Row", "CollectibleGroup", "NameProperty", "ECollectible::Nome", "LocalizedName", "TextProperty"]

        def row(name, field):
            return (field("CollectibleGroup", "NameProperty", name("ECollectible::Nome"))
                    + field("LocalizedName", "TextProperty", bytes(5) + text("Menus") + text("Level_Prison") + text("remark")))

        self.assertEqual(tables.Table(package(names, [("Row", row)])).rows,
                         {"Row": {"CollectibleGroup": "ECollectible::Nome", "LocalizedName": "Level_Prison"}})
        with self.assertRaisesRegex(ValueError, "not a package"):
            tables.Table(bytes(200))

    def test_the_lists_must_fit_the_levels(self):
        def group(kind, *things):
            return {"CollectibleGroup": f"E::{kind}", "CollectiblesInGroup": [{"Level": f"E::{level}", "UniqueName": name} for level, name in things]}

        names = {language: {"Level_Prison": "Prison", "a": "Hugged Nomes", "b": "Smashed Statues", "c": "Recovered  Flotsam"}
                 for language in (*tables.LANGUAGES, "zh-cn")}
        names["de"] = {**names["en"], "Level_Prison": "Das Gefängnis"}
        levels = {"1": {"Level": "/Game/PLVL_Tutorial.PLVL_Tutorial", "LocalizedName": "Level_Prison"},
                  "0": {"Level": "/Game/PLVL_MainMenu.PLVL_MainMenu", "LocalizedName": "Level_Prison"}}
        listed = {"1": group("Nome", ("Prison", "Nome_A"))}
        with patch.object(tables, "EXPECTED", {"nomes": 1}), patch.object(tables, "COUNTERS", {"nomes": tables.COUNTERS["nomes"]}):
            built = tables.build(levels, listed, names)
            self.assertEqual(built["chapters"], {"/Game/PLVL_Tutorial": {"name": {"en": "Prison", "de": "Das Gefängnis"}, "holds": {"nomes": ["Nome_A"]}}})
            self.assertEqual(built["words"]["nomes"]["en"], "Hugged Nomes")
            for wrong in ({"1": group("Nome", ("Prison", "Nome_A"), ("Prison", "Nome_B"))}, {"1": group("Nome", ("Kitchen", "Nome_A"))}):
                with self.assertRaisesRegex(ValueError, "the game has changed"):
                    tables.build(levels, wrong, names)


@unittest.skipUnless((STAGES / "crosscheck_prison").is_dir(), "the stages stay on the maintainer's machine")
class Real(Case):
    def test_known_answers(self):
        def row(name):
            card = reader.read(STAGES / name)
            return card["place"], self.cells(card, "here"), self.cells(card, "collected"), self.facts(card)["deaths"]

        self.assertEqual(row("crosscheck_prison"), ("Prison", {"here_nomes": "1/3", "here_statues": "2/2"}, {"nomes": "1/13", "statues": "2/10"}, "18"))
        self.assertEqual(row("stage_01_the_depths"),
                         ("The Depths", {"here_flotsam": "5/5"}, {"nomes": "13/13", "statues": "10/10", "flotsam": "5/15"}, "82"))
        self.assertEqual(row("stage_02_the_residence"),
                         ("The Residence", {"here_flotsam": "5/5"}, {"nomes": "13/13", "statues": "10/10", "flotsam": "15/15"}, "150"))


if __name__ == "__main__":
    unittest.main()
