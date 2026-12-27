"""Celeste: saves made here field by field, the numbers of real saves, and the script that reads the files of the game."""
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
from ddsaves import _common, celeste as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("celeste")


def side(berries=(), checkpoints=(), done=False, heart=False):
    keys = "".join(f'<EntityID Key="{key}" />' for key in berries)
    rooms = "".join(f"<string>{room}</string>" for room in checkpoints)
    return (f'<AreaModeStats TotalStrawberries="{len(berries)}" Completed="{str(done).lower()}" HeartGem="{str(heart).lower()}">'
            f"<Strawberries>{keys}</Strawberries><Checkpoints>{rooms}</Checkpoints></AreaModeStats>")


def area(number, *sides, cassette=False):
    sides += (side(),) * (3 - len(sides))
    return f'<AreaStats ID="{number}" Cassette="{str(cassette).lower()}"><Modes>{"".join(sides)}</Modes></AreaStats>'


def session(number, mode="Normal", rooms=(), inside=True, done_before=False):
    flags = "".join(f"<string>{room}</string>" for room in rooms)
    return (f'<CurrentSession Level="x" InArea="{str(inside).lower()}"><Area ID="{number}" Mode="{mode}" />'
            f"<LevelFlags>{flags}</LevelFlags>"
            f'<OldStats ID="{number}"><Modes>{side(done=done_before)}{side()}{side()}</Modes></OldStats></CurrentSession>')


def save(*areas, berries=7, golden=0, deaths=407, ticks=70_622_590_000, last=(3, "Normal"), open=3, now=""):
    return (f"<SaveData><Name>PRIVATE PLAYER</Name><TheoSisterName>PRIVATE SISTER</TheoSisterName><Time>{ticks}</Time>"
            f"<UnlockedAreas>{open}</UnlockedAreas><TotalDeaths>{deaths}</TotalDeaths><TotalStrawberries>{berries}</TotalStrawberries>"
            f"<TotalGoldenStrawberries>{golden}</TotalGoldenStrawberries>"
            f'<LastArea ID="{last[0]}" Mode="{last[1]}" /><Areas>{"".join(areas)}</Areas>{now}</SaveData>').encode()


PROLOGUE = area(0, side(done=True))


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "0.celeste"
        language = patch.dict(os.environ, CONTINUE_LANG="en", XDG_DATA_HOME="")
        language.start()
        self.addCleanup(language.stop)

    def card(self, *args, **fields):
        self.path.write_bytes(args[0] if args and isinstance(args[0], bytes) else save(*args, **fields))
        return reader.read(self.path)

    def shown(self, card):
        """{id: value} of the single facts and of the cells of the row."""
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def lines(self, card):
        return card["place"], card["chapter"]

    def refused(self, card):
        self.assertEqual((card["facts"], card.get("proven"), card.get("source_path")), ([], None, None))


class Place(Case):
    def test_the_last_checkpoint_of_the_climb(self):
        visited = ["a-00", "b-00", "c-00", "c-01"]
        stats = area(5, side(checkpoints=["b-00", "c-00", "d-00"]))   # Search was reached in an earlier climb
        card = self.card(PROLOGUE, stats, last=(5, "Normal"), now=session(5, rooms=visited))
        self.assertEqual(self.lines(card), ("Mirror Temple", "Chapter 5 - Unravelling"))
        card = self.card(PROLOGUE, stats, last=(5, "Normal"), now=session(5, rooms=["a-00"]))
        self.assertEqual(self.lines(card), ("Mirror Temple", "Chapter 5"))

    def test_checkpoints_follow_the_climb_not_the_alphabet(self):
        rooms = ["08-a", "09-d", "00-d"]
        card = self.card(PROLOGUE, area(3, side(checkpoints=rooms)), now=session(3, rooms=rooms))
        self.assertEqual(self.lines(card), ("Celestial Resort", "Chapter 3 - Presidential Suite"))

    def test_the_other_sides(self):
        stats = area(1, side(done=True), side(checkpoints=["04"]))
        card = self.card(PROLOGUE, stats, last=(1, "BSide"), now=session(1, "BSide", ["04"]))
        self.assertEqual(self.lines(card), ("Forsaken City", "Chapter 1 - B-Side - Contraption"))
        self.assertEqual(self.lines(self.card(PROLOGUE, stats, last=(1, "CSide"))), ("Forsaken City", "Chapter 1 - C-Side"))

    def test_chapters_without_a_number_and_after_them(self):
        self.assertEqual(self.lines(self.card(PROLOGUE, last=(8, "Normal"))), ("Epilogue", None))
        self.assertEqual(self.lines(self.card(PROLOGUE, last=(9, "Normal"))), ("Core", "Chapter 8"))
        self.assertEqual(self.lines(self.card(PROLOGUE, last=(10, "Normal"))), ("Farewell", "Chapter 9"))

    def test_the_prologue_comes_first(self):
        self.assertEqual(self.lines(self.card(area(0), last=(0, "Normal"), open=0)), ("Prologue", None))
        self.assertEqual(self.lines(self.card(area(1), last=(1, "Normal"))), ("Prologue", None))

    def test_a_finished_chapter_leads_to_the_next_one(self):
        """The map has not moved on yet when the game is closed right after the end of a chapter."""
        left = dict(last=(3, "Normal"), open=4)
        card = self.card(PROLOGUE, now=session(3, inside=False), **left)
        self.assertEqual(self.lines(card), ("Golden Ridge", "Chapter 4"))
        for closed in (session(3, inside=False, done_before=True), session(3, "BSide", inside=False)):
            self.assertEqual(self.lines(self.card(PROLOGUE, now=closed, **left)), ("Celestial Resort", "Chapter 3"))
        farewell = session(10, inside=False)
        self.assertEqual(self.lines(self.card(PROLOGUE, last=(10, "Normal"), open=4, now=farewell)), ("Farewell", "Chapter 9"))

    def test_unknown_area_and_side(self):
        for last in ((999, "Normal"), ("PRIVATE", "Normal")):
            card = self.card(PROLOGUE, last=last)
            self.assertEqual(self.lines(card), (None, None))
            self.assertNotIn("place", card["proven"])
            self.assertEqual(self.shown(card)["deaths"], "407")
        self.assertEqual(self.lines(self.card(PROLOGUE, last=(7, "PRIVATE"))), ("The Summit", "Chapter 7"))


class Counters(Case):
    def test_the_smallest_save(self):
        card = self.card(b"<SaveData><TotalStrawberries>7</TotalStrawberries><TotalDeaths>407</TotalDeaths>"
                         b'<Time>70622590000</Time><LastArea ID="3" Mode="Normal"/></SaveData>')
        self.assertEqual(self.shown(card), {"deaths": "407", "strawberries": "7/175"})
        self.assertEqual((self.lines(card), card["play_seconds"]), (("Celestial Resort", "Chapter 3"), 7062))

    def test_berries_of_the_chapter(self):
        red = ["2:11", "3:9"]
        climbing, finished = area(1, side(red)), area(1, side(red + ["1:12", "end:4"], done=True))
        at = dict(last=(1, "Normal"))
        self.assertEqual(self.shown(self.card(PROLOGUE, climbing, **at))["chapter_berries"], "2")
        card = self.card(PROLOGUE, finished, **at)
        self.assertEqual(self.shown(card)["chapter_berries"], "2 / 20")   # the golden ones are counted apart
        self.assertNotIn("chapter_berries", self.shown(self.card(PROLOGUE, area(1, side()), **at)))
        self.assertNotIn("chapter_berries", self.shown(self.card(PROLOGUE, area(6, side(done=True)), last=(6, "Normal"))))
        self.assertNotIn("chapter_berries", self.shown(self.card(PROLOGUE, finished, last=(1, "BSide"))))

    def test_red_golden_and_the_one_on_the_moon(self):
        farewell = area(10, side(["j-19:9", "a-00:449"]))
        shown = self.shown(self.card(PROLOGUE, farewell, berries=202, golden=26))
        self.assertEqual((shown["strawberries"], shown["golden_berries"]), ("175/175", "26/26"))
        self.assertNotIn("golden_berries", self.shown(self.card(PROLOGUE)))

    def test_cassettes_and_hearts_appear_as_the_game_opens_them(self):
        self.assertEqual(set(self.shown(self.card(PROLOGUE))), {"deaths", "strawberries"})
        shown = self.shown(self.card(PROLOGUE, area(1, side(heart=True), cassette=True)))
        self.assertEqual({key: shown.get(key) for key in ("cassettes", "hearts", "hearts_b", "hearts_c")},
                         {"cassettes": "1/8", "hearts": "1/8", "hearts_b": "0/8", "hearts_c": None})
        both = [area(number, side(heart=True), side(heart=True), cassette=True) for number in (1, 2, 3, 4, 5, 6, 7, 9)]
        shown = self.shown(self.card(PROLOGUE, *both))
        self.assertEqual((shown["hearts"], shown["hearts_b"], shown["hearts_c"]), ("8/8", "8/8", "0/8"))

    def test_every_fact_names_a_proven_field(self):
        card = self.card(PROLOGUE, area(3, side(["x:1"], done=True, heart=True), cassette=True), golden=1)
        self.assertEqual(set(card["fact_sources"]), set(self.shown(card)))
        self.assertLessEqual(set(card["fact_sources"].values()), set(card["proven"]))
        self.assertNotIn("PRIVATE", json.dumps(card))

    def test_all_languages(self):
        cyrillic = {"ru", "uk"}
        for code in LANGUAGES:
            with self.subTest(code), patch.dict(os.environ, CONTINUE_LANG=code):
                stats = area(5, side(["x:1"], done=True, heart=True), side(checkpoints=["b-00"]), cassette=True)
                card = self.card(PROLOGUE, stats, golden=1, last=(5, "BSide"), now=session(5, "BSide", ["b-00"]))
                self.assertEqual(card["place"], TABLE["area"]["5"][code])
                room = TABLE["checkpoints"]["5"]["BSide"][0][1][code]
                self.assertEqual(card["chapter"], " - ".join((TABLE["chapter"][code].format(x=5), TABLE["mode"]["BSide"][code], room)))
                text = json.dumps(card["facts"], ensure_ascii=False)
                self.assertEqual(any("а" <= letter <= "я" for letter in text), code in cyrillic)


class Files(Case):
    def test_read_only(self):
        self.card(PROLOGUE)
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        reader.read(self.path)
        self.assertEqual(before, (self.path.read_bytes(), self.path.stat().st_mtime_ns))

    def test_broken_numbers(self):
        for value in (-1, "true", "NaN", "1.5", "9" * 30, "<x/>"):
            self.refused(self.card(save(PROLOGUE, berries=value)))
        good = save(PROLOGUE)
        for old, new in ((b"<Time>", b"<Time>0</Time><Time>"), (b"<TotalDeaths>407</TotalDeaths>", b""), (b"<LastArea ", b"<LastArea/><LastArea ")):
            self.refused(self.card(good.replace(old, new)))
        for raw in (b"<SaveData/>", b"<Other/>", b"{}", b""):
            self.refused(self.card(raw))

    def test_a_cut_file_and_noise(self):
        raw = save(PROLOGUE, area(1, side(["1:12"])), now=session(1))
        for end in range(0, len(raw), 7):
            self.refused(self.card(raw[:end]))
        noise = random.Random(504230)
        for size in (1, 16, 1024, 4096):
            self.refused(self.card(noise.randbytes(size)))

    def test_entities_and_depth(self):
        for raw in (b'<!DOCTYPE SaveData [<!ENTITY x "boom">]>' + save(), b'<!DOCTYPE SaveData SYSTEM "file:///private">' + save(),
                    b"<SaveData>" + b"<x>" * 65 + b"</x>" * 65 + b"</SaveData>"):
            self.refused(self.card(raw))

    def test_a_huge_file(self):
        with self.path.open("wb") as stream:
            stream.truncate(reader.MAX_BYTES + 1)
        self.refused(reader.read(self.path))

    def test_the_newest_slot(self):
        self.card(PROLOGUE)
        folder = self.root / "Saves"
        folder.mkdir()
        (folder / "1.celeste").write_bytes(save(PROLOGUE, berries=9))
        (folder / "settings.celeste").write_bytes(save(PROLOGUE, berries=99))
        os.utime(self.path, (10, 10))
        os.utime(folder / "1.celeste", (20, 20))
        os.utime(folder / "settings.celeste", (30, 30))
        self.assertEqual(reader.find(self.root), folder / "1.celeste")
        self.assertEqual(reader.find(folder), folder / "1.celeste")

    def test_where_the_game_keeps_them(self):
        native = self.root / ".local/share/Celeste/Saves"
        native.mkdir(parents=True)
        (native / "0.celeste").write_bytes(save(PROLOGUE, berries=12))
        with patch.object(reader, "game_dirs", return_value=[]), patch.object(_common, "deck_home", return_value=self.root):
            self.assertEqual(reader.read()["progress"]["strawberries"], 12)
        with patch.object(reader, "game_dirs", return_value=[self.root]), patch.object(_common, "deck_home", return_value=Path("relative")):
            (self.root / "Saves").mkdir()
            (self.root / "Saves/0.celeste").write_bytes(save(PROLOGUE, berries=13))
            self.assertEqual(reader.read()["progress"]["strawberries"], 13)

    def test_the_sandbox_lets_the_reader_see_the_native_folder(self):
        import reader_sandbox
        native = self.root / ".local/share/Celeste/Saves"
        native.mkdir(parents=True)
        with patch.object(reader_sandbox._common, "deck_home", return_value=self.root):
            self.assertIn(native, reader_sandbox.reader_native_dirs("celeste"))

    def test_links_and_missing_paths(self):
        self.card(PROLOGUE)
        self.refused(reader.read(self.root / "x/../0.celeste"))
        self.refused(reader.read(self.root / "missing"))
        target, link = self.root / "real", self.root / "link"
        target.mkdir()
        (target / "0.celeste").write_bytes(save(PROLOGUE))
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                self.skipTest("no links on this machine")
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        self.refused(reader.read(link))
        self.refused(reader.read(link / "0.celeste"))


def text(value):
    raw = value.encode("utf-8")
    size, head = len(raw), b""
    while size > 127:
        head, size = head + bytes([size & 127 | 128]), size >> 7
    return head + bytes([size]) + raw


class Tables(unittest.TestCase):
    """The script of the maintainer: the formats it reads, on files made here."""

    def setUp(self):
        import tables
        self.tables = tables

    def test_texts(self):
        raw = b"".join(map(text, ("en", "English", "icon"))) + struct.pack("<i", 1) + text("font") + struct.pack("<i", 12)
        raw += text("") * 3 + struct.pack("<iii", 0, 0, 1) + text("AREA_CHAPTER") + text("Chapter {x}") + text("x" * 200)
        self.assertEqual(self.tables.dialog(raw), {"AREA_CHAPTER": ("Chapter {x}", "x" * 200)})
        for end in (0, 5, len(raw) - 1):
            with self.assertRaises(ValueError):
                self.tables.dialog(raw[:end])
        with self.assertRaises(ValueError):
            self.tables.dialog(raw + b"more")

    def test_a_map(self):
        names = ["Map", "levels", "level", "entities", "strawberry", "name", "id", "moon"]
        def element(name, attributes=b"", count=0, children=()):
            return struct.pack("<hB", names.index(name), count) + attributes + struct.pack("<h", len(children)) + b"".join(children)
        berry = element("strawberry", struct.pack("<hBh", 6, 2, 449) + struct.pack("<hB?", 7, 0, True), 2)
        room = element("level", struct.pack("<hB", 5, 6) + text("lvl_a-00"), 1, [element("entities", children=[berry])])
        raw = text("CELESTE MAP") + text("1-Test") + struct.pack("<h", len(names)) + b"".join(map(text, names))
        root = self.tables.level_map(raw + element("Map", children=[element("levels", children=[room])]))
        self.assertEqual(list(self.tables.entities(root)), [("a-00", "strawberry", {"id": 449, "moon": True})])
        with self.assertRaises(ValueError):
            self.tables.level_map(text("OTHER"))

    def test_literals_of_the_program(self):
        heap, at = b"\0", {}
        for value in ("6", "checkpoint_1_0", "long " * 40):
            at[value] = len(heap)
            body = value.encode("utf-16-le") + b"\0"
            heap += (bytes([len(body)]) if len(body) < 128 else struct.pack(">H", 0x8000 | len(body))) + body
        load = lambda value: b"\x72" + at[value].to_bytes(3, "little") + b"\x70"
        code = b"\x17" + load("6") + load("checkpoint_1_0") + b"\x14" + load("long " * 40) + load("6")
        version = b"v4.0.30319\0\0"
        head = b"BSJB" + struct.pack("<HHII", 1, 1, 0, len(version)) + version + struct.pack("<HH", 0, 2)
        size = len(head) + 8 + 4 + 8 + 4
        head += struct.pack("<II", size, 0) + b"#~\0\0" + struct.pack("<II", size, len(heap)) + b"#US\0"
        self.assertEqual(list(self.tables.literal_pairs(code + head + heap)), [("6", "checkpoint_1_0"), ("long " * 40, "6")])

    def test_the_shipped_table(self):
        self.assertEqual(TABLE["total"], {"strawberries": 175, "golden_berries": 26, "cassettes": 8, "hearts": 8, "hearts_b": 8, "hearts_c": 8})
        self.assertEqual(sum(TABLE["berries"].values()), 175)
        self.assertEqual({key: len(sides["Normal"]) for key, sides in TABLE["checkpoints"].items()},
                         {"1": 2, "2": 2, "3": 3, "4": 3, "5": 4, "6": 5, "7": 6, "9": 3, "10": 8})
        texts = [TABLE["chapter"], *TABLE["area"].values(), *TABLE["mode"].values(), *TABLE["word"].values()]
        texts += [name for sides in TABLE["checkpoints"].values() for rooms in sides.values() for _, name in rooms]
        for names in texts:
            self.assertEqual(set(names), set(LANGUAGES))
            self.assertTrue(all(value.strip() for value in names.values()))


@unittest.skipUnless((HERE / "stages/stage_01_a1d73c4/0.celeste").exists(), "the real saves are not on this machine")
class RealSaves(unittest.TestCase):
    ANSWERS = {   # read from the XML by hand: red, golden, cassettes, hearts of the three sides, deaths, seconds
        "stage_01_a1d73c4": ("Celestial Resort", "Chapter 3", 7, 0, 0, 0, 0, 0, 407, 7062),
        "stage_02_c2f9a09": ("The Summit", "Chapter 7 - C-Side", 175, 2, 8, 8, 8, 6, 16281, 213638),
        "crosscheck_keysmash/stage_01_65a2cfa": ("Farewell", "Chapter 9 - Power Source", 104, 0, 8, 8, 8, 4, 13983, 183659),
        "crosscheck_keysmash/stage_02_7de0dcb": ("Mirror Temple", "Chapter 5 - C-Side", 104, 0, 8, 8, 8, 4, 14557, 189171),
        "crosscheck_keysmash/stage_03_b1603fc": ("Farewell", "Chapter 9 - Event Horizon", 104, 0, 8, 8, 8, 4, 15455, 197350)}

    def test_known_answers(self):
        record = json.loads((HERE / "stages.json").read_text("utf-8"))
        self.assertEqual({row["path"].removeprefix("stages/") for row in record["stages"] + record["cross_checks"]}, set(self.ANSWERS))
        keys = ("strawberries", "golden_berries", "cassettes", "hearts", "hearts_b", "hearts_c", "deaths", "play_seconds")
        for row in record["stages"] + record["cross_checks"]:
            path = HERE / row["path"] / "0.celeste"
            with self.subTest(row["path"]), patch.dict(os.environ, CONTINUE_LANG="en"):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), row["sha256"]["0.celeste"])
                card = reader.read(path)
                self.assertEqual((card["place"], card["chapter"], *(card["progress"][key] for key in keys)),
                                 self.ANSWERS[row["path"].removeprefix("stages/")])


if __name__ == "__main__":
    unittest.main()
