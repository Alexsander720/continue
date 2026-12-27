"""Stardew Valley: records made here field by field, the answers of the game itself, and the script that reads its files."""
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
from ddsaves import _common, stardew_valley as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402
import tables  # noqa: E402
import xnb  # noqa: E402

TABLE = table("stardew_valley")


def quest(id=None, kind="", **fields):
    inside = "".join(f"<{name}>{value}</{name}>" for name, value in fields.items())
    return f'<Quest xsi:type="{kind}"><completed>false</completed>{f"<id>{id}</id>" if id else ""}{inside}</Quest>'.replace(
        "<completed>false</completed>", "" if "completed" in fields else "<completed>false</completed>")


def letters(name, *values):
    return f"<{name}>" + "".join(f"<string>{value}</string>" for value in values) + f"</{name}>"


def items(name, values, kind="int", box="int"):
    """A dictionary of the save: {key: number or ready XML}."""
    return f"<{name}>" + "".join(
        f"<item><key><{kind}>{key}</{kind}></key><value>{value if str(value).startswith('<') else f'<{box}>{value}</{box}>'}</value></item>"
        for key, value in values.items()) + f"</{name}>"


def record(*parts, day=17, season=0, year=1, gold=1477, ms=12_514_352, mine=0, skills=(2, 1, 1, 4, 1), quests=()):
    levels = "".join(f"<{name}Level>{level}</{name}Level>" for name, level in zip(reader.SKILLS, skills))
    date = "" if day is None else (f"<yearForSaveGame>{year}</yearForSaveGame><seasonForSaveGame>{season}</seasonForSaveGame>"
                                   f"<dayOfMonthForSaveGame>{day}</dayOfMonthForSaveGame>")
    return ('<Farmer xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><name>PRIVATE</name><farmName>PRIVATE</farmName>'
            f"<favoriteThing>PRIVATE</favoriteThing>{date}<money>{gold}</money><millisecondsPlayed>{ms}</millisecondsPlayed>"
            f"<deepestMineLevel>{mine}</deepestMineLevel>{levels}<questLog>{''.join(quests)}</questLog>{''.join(parts)}</Farmer>").encode()


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "SaveGameInfo"
        language = patch.dict(os.environ, CONTINUE_LANG="en", XDG_CONFIG_HOME="")
        language.start()
        self.addCleanup(language.stop)

    def card(self, *args, **fields):
        self.path.write_bytes(args[0] if args and isinstance(args[0], bytes) else record(*args, **fields))
        return reader.read(self.path)

    def shown(self, card):
        """{id: value} of the single facts and of the cells of the rows."""
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["facts"], card.get("proven"), card.get("source_path")), ([], None, None))


class Date(Case):
    def test_the_line_of_the_list_of_saves(self):
        for (day, season, year), text in {
            (17, 0, 1): "Day 17 of Spring, Year 1", (28, 3, 4): "Day 28 of Winter, Year 4",
            # the game writes the record before it opens the next season
            (29, 1, 2): "Day 1 of Fall, Year 2", (29, 3, 2): "Day 1 of Spring, Year 3",
            (0, 0, 1): "First Night", (0, 2, 2): "Day 28 of Summer, Year 2",
        }.items():
            with self.subTest(day=day, season=season, year=year):
                self.assertEqual(self.card(day=day, season=season, year=year)["place"], text)

    def test_a_record_without_a_date_keeps_the_rest(self):
        card = self.card(day=None)
        self.assertIsNone(card["place"])
        self.assertNotIn("place", card["proven"])
        self.assertEqual(self.shown(card)["gold"], "1,477")

    def test_a_day_that_cannot_be(self):
        self.refused(self.card(day=60))


class Journal(Case):
    def lines(self, *quests):
        card = self.card(quests=quests)
        return card["chapter"], card["progress"].get("objective_desc")

    def test_the_newest_quest_comes_first(self):
        self.assertEqual(self.lines(quest(9), quest(17), quest(12)), ("Smelting", "Use your furnace to smelt a Copper Bar."))

    def test_board_jobs_mods_and_finished_quests_are_left_out(self):
        self.assertEqual(self.lines(quest(17), quest(kind="ItemDeliveryQuest"), quest("Mod.Quest"), quest(12, completed="true")),
                         ("Deeper In The Mine", "Reach level 40 in the mines."))
        self.assertEqual(self.lines(quest(17), quest(12, destroy="true"))[0], "Deeper In The Mine")
        self.assertEqual(self.lines(quest(kind="ItemDeliveryQuest")), (None, None))
        self.assertEqual(self.lines(), (None, None))

    def test_progress_of_a_quest(self):
        greet = quest(9, "SocializeQuest", whoToGreet="<string>PRIVATE</string>", total=28)
        self.assertEqual(self.lines(greet), ("Introductions", "27/28 people greeted"))
        slimes = [quest(15, "SlayMonsterQuest", monsterName="Green Slime", numberToKill=10, numberKilled=n) for n in (0, 4, 10)]
        self.assertEqual([self.lines(row)[1] for row in slimes],
                         ["0 of 10 slimes slain.", "4/10 Green Slime defeated", "0 of 10 slimes slain."])
        lost = [quest(107, "LostItemQuest", npcName="Linus", itemFound=found) for found in ("false", "true")]
        self.assertEqual([self.lines(row)[1] for row in lost], ["Find Linus' basket and return it to him.", "Return to Linus."])


class Counters(Case):
    def test_the_first_day(self):
        card = self.card(skills=(0,) * 5)
        self.assertEqual(self.shown(card), {
            "gold": "1,477", **dict.fromkeys(reader.SKILLS, "0/10"), "shipped": "0/154", "fish": "0/72", "artifacts": "0/42",
            "minerals": "0/53", "cooking": "0/81", "crafting": "0/149", "friends": "0/34", "stardrops": "0/7"})
        self.assertEqual(card["play_seconds"], 12_514)

    def test_the_mines_and_what_is_below_them(self):
        self.assertEqual(self.shown(self.card(mine=11))["mines"], "11 / 120")
        self.assertNotIn("skull_cavern", self.shown(self.card(mine=120)))
        deep = self.shown(self.card(mine=151))
        self.assertEqual((deep["mines"], deep["skull_cavern"]), ("120 / 120", "31"))

    def test_rooms_of_the_community_center(self):
        self.assertEqual(self.shown(self.card(letters("mailReceived", "ccPantry", "ccVault", "other")))["community_center"], "2 / 6")
        self.assertEqual(self.shown(self.card(letters("mailReceived", *reader.ROOMS)))["community_center"], "6 / 6")
        # a member of Joja turns the house into a warehouse, and the same marks stand for what the money bought
        self.assertNotIn("community_center", self.shown(self.card(letters("mailReceived", "JojaMember", "ccVault"))))

    def test_collections_in_both_forms(self):
        """Before 1.6 a thing is a number; since then a text, for fish with its kind before it."""
        old = [items("basicShipped", {24: 3, 18: 1, 145: 2}), items("fishCaught", {145: "<ArrayOfInt><int>6</int></ArrayOfInt>", 168: 1}),
               items("archaeologyFound", {102: 1, 106: 1}), items("mineralsFound", {66: 1, 80: 3}),
               items("recipesCooked", {194: 2, 195: 1}), items("cookingRecipes", {"Fried Egg": 0}, "string"),
               items("craftingRecipes", {"Chest": 1, "Torch": 0, "Wedding Ring": 1, "Mod Thing": 4}, "string")]
        new = [text.replace("<key><int>", "<key><string>").replace("</int></key>", "</string></key>") for text in old]
        new[1] = new[1].replace("<string>", "<string>(O)")
        # a sunfish is not in the shipping collection, trash is no fish, a book no artifact, and an omelet without its recipe is not counted
        known = {"shipped": "2/154", "fish": "1/72", "artifacts": "1/42", "minerals": "2/53", "cooking": "1/81", "crafting": "1/149"}
        for parts in (old, new):
            shown = self.shown(self.card(*parts))
            self.assertEqual({key: shown[key] for key in known}, known)

    def test_great_friends(self):
        """Ten hearts, or the eight a villager you may marry gives before the wedding."""
        points = {"Robin": 2500, "Linus": 2499, "Abigail": 2000, "Leah": 1999, "Pet of a mod": 9999}
        now = items("friendshipData", {name: f"<Friendship><Points>{n}</Points></Friendship>" for name, n in points.items()}, "string")
        before = items("friendships", {name: f"<ArrayOfInt><int>{n}</int><int>1</int></ArrayOfInt>" for name, n in points.items()}, "string")
        for text in (now, before):
            self.assertEqual(self.shown(self.card(text))["friends"], "2/34")

    def test_stardrops(self):
        def count(*parts):
            return self.shown(self.card(*parts))["stardrops"]
        self.assertEqual(count(letters("mailReceived", "CF_Fair", "museumComplete"), letters("mailForTomorrow", "CF_Fish%&amp;NL&amp;%"),
                               letters("mailbox", "CF_Statue")), "4/7")
        chest = items("chestConsumedLevels", {100: "<boolean>true</boolean>"})
        self.assertEqual(count(chest), "1/7")
        self.assertEqual(count(chest, letters("mailReceived", "CF_Mines")), "1/7")
        self.assertEqual(count(letters("mailReceived", "gotMaxStamina")), "7/7")

    def test_every_fact_names_a_proven_field(self):
        card = self.card(letters("mailReceived", "ccVault"), mine=151, quests=[quest(12)])
        self.assertLessEqual(set(card["fact_sources"].values()), set(card["proven"]))
        self.assertLessEqual(set(self.shown(card)), set(card["fact_sources"]))
        self.assertLessEqual({"place", "chapter", "objective", "skull_cavern", "community_center"}, set(card["proven"]))

    def test_all_languages(self):
        for code in LANGUAGES:
            with self.subTest(code), patch.dict(os.environ, CONTINUE_LANG=code):
                card = self.card(letters("mailReceived", "ccVault"), mine=151, quests=[quest(12)])
                names = [fact.get("label") or fact["groups"][0]["label"] for fact in card["facts"]]
                names += [cell["name"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]]
                self.assertEqual(len(names), len(set(names)))
                self.assertTrue(all(names) and card["place"] and card["chapter"] and card["progress"]["objective_desc"])
                self.assertNotIn("PRIVATE", json.dumps(card, ensure_ascii=False))
                if code not in ("ru", "uk"):
                    self.assertNotRegex(json.dumps(card, ensure_ascii=False), "[Ѐ-ӿ]")
        with patch.dict(os.environ, CONTINUE_LANG="uk"):
            card = self.card(quests=[quest(12)])
            self.assertEqual((card["place"], card["chapter"]), ("День 17, весна, рік 1", "Smelting"))


class Files(Case):
    def test_read_only(self):
        raw = record()
        self.card(raw)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_broken_numbers(self):
        for fields in ({"gold": -1}, {"gold": "many"}, {"gold": ""}, {"ms": -1}, {"season": "spring"}, {"mine": 2 ** 70}, {"year": -1},
                       {"skills": (1, 1, "", 1, 1)}):
            with self.subTest(fields):
                self.refused(self.card(**fields))
        self.refused(self.card(record().replace(b"</Farmer>", b"<money>12</money></Farmer>")))
        self.refused(self.card(record().replace(b"<money>1477<", b"<money><nested/>1477<")))

    def test_a_cut_file_and_noise(self):
        raw = record(quests=[quest(12)])
        for end in range(0, len(raw), 7):
            self.refused(self.card(raw[:end]))
        noise = random.Random(413150)
        for _ in range(300):
            broken = bytearray(raw)
            for _ in range(noise.randint(1, 6)):
                broken[noise.randrange(len(broken))] = noise.randrange(256)
            self.assertIn("facts", self.card(bytes(broken)))
        self.refused(self.card(b"<SaveGame></SaveGame>"))

    def test_entities_and_depth(self):
        self.refused(self.card(b'<!DOCTYPE Farmer [<!ENTITY x "1">]>' + record().replace(b"1477", b"&x;")))
        self.refused(self.card(record("<a>" * 80 + "</a>" * 80)))

    def test_a_huge_file(self):
        self.path.write_bytes(record())
        with patch.object(reader, "MAX_BYTES", 100):
            self.refused(reader.read(self.path))

    def farm(self, folder, name, **fields):
        path = folder / name / "SaveGameInfo"
        path.parent.mkdir(parents=True)
        path.write_bytes(record(**fields))
        return path

    def test_the_newest_farm(self):
        old, new = self.farm(self.root, "One_1", day=3), self.farm(self.root, "Two_2", day=5)
        (self.root / "Empty_3").mkdir()
        os.utime(old, (1_700_000_000,) * 2)
        os.utime(new, (1_600_000_000,) * 2)
        self.assertEqual(reader.read(self.root)["place"], "Day 3 of Spring, Year 1")
        self.assertEqual(reader.read(new.parent)["place"], "Day 5 of Spring, Year 1")

    def test_where_the_game_keeps_them(self):
        nowhere = self.root / "nowhere"
        for name, sub in (("windows", "StardewValley/Saves"), ("proton", "AppData/Roaming/StardewValley/Saves"),
                          ("linux", ".config/StardewValley/Saves")):
            home = self.root / name
            self.farm(home / sub, "Farm_1", gold=len(name))
            with self.subTest(name), patch.dict(os.environ, APPDATA=str(home if name == "windows" else nowhere)), \
                    patch.object(reader, "proton_user", return_value=[home] if name == "proton" else []), \
                    patch.object(_common, "deck_home", return_value=home if name == "linux" else nowhere):
                self.assertEqual(reader.read()["progress"]["gold"], len(name))
        with patch.dict(os.environ, APPDATA=str(nowhere)), patch.object(reader, "proton_user", return_value=[]), \
                patch.object(_common, "deck_home", return_value=nowhere):
            self.refused(reader.read())

    def test_the_sandbox_lets_the_reader_see_the_native_folder(self):
        import reader_sandbox
        folder = self.root / ".config/StardewValley/Saves"
        folder.mkdir(parents=True)
        with patch.object(reader_sandbox._common, "deck_home", return_value=self.root):
            self.assertEqual(reader_sandbox.reader_native_dirs("stardew_valley"), [folder])

    def test_links_and_missing_paths(self):
        self.refused(reader.read(self.root / "absent"))
        self.refused(reader.read(42))
        real = self.farm(self.root / "real", "Farm_1")
        link = self.root / "link"
        try:
            link.symlink_to(real.parent, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            import _winapi
            _winapi.CreateJunction(str(real.parent), str(link))
            self.addCleanup(link.rmdir)
        self.refused(reader.read(link))
        self.refused(reader.read(link / "SaveGameInfo"))


# What the game itself says about the same records. A small program loads "Stardew Valley.dll" of version 1.6.15, lets it read a
# record and asks Utility.getDateStringFor, the journal, getFarmerItemsShippedPercent and its neighbours (see proof.md).
SAID = {
    "stage_01_8185606_SaveGameInfo_old": {
        "en": ("Day 17 of Spring, Year 1", "Deeper In The Mine", "Reach level 40 in the mines."),
        "skills": (2, 1, 1, 4, 1), "counts": (13, 16, 0, 5, 0, 0)},
    "stage_02_8185606_SaveGameInfo": {
        "en": ("Day 18 of Spring, Year 1", "Smelting", "Use your furnace to smelt a Copper Bar."),
        "ru": ("День 18, Весна, Год 1", "Слитки", "Отлейте медный слиток."),
        "de": ("18. Tag im Frühling, Jahr 1", "Schmelzen", "Nutze deinen Schmelzofen, um einen Kupferbarren zu schmelzen."),
        "es": ("Día 18 de primavera, año 1", "Fundición de metales", "Usa tu horno para producir un lingote de cobre."),
        "pt-br": ("Dia 18 de Primavera, Ano 1", "Fusão", "Utilize sua fornalha para derreter uma barra de cobre."),
        "zh-cn": ("第 1 年春季 18 日", "打铁", "使用熔炉打出一个铜锭。"),
        "skills": (2, 1, 1, 4, 1), "counts": (13, 16, 0, 6, 0, 0)},
    "stage_03_lab_fall_1": {
        "en": ("Day 1 of Fall, Year 1", "Blackberry Basket", "Find Linus' basket and return it to him."),
        "ru": ("День 1, Осень, Год 1", "Ежевичная корзинка", "Найдите корзинку Линуса и верните ее ему."),
        "skills": (6, 5, 5, 7, 7), "counts": (59, 45, 17, 42, 3, 4)},
    "crosscheck_cylon/Cylon_154554063_SaveGameInfo_old": {
        "en": ("Day 1 of Fall, Year 2", "A Soldier's Star", "Bring Kent a Starfruit."),
        "skills": (10, 9, 8, 9, 8), "counts": (68, 34, 1, 17, 0, 3)},
    "crosscheck_cylon/Cylon_154554063_SaveGameInfo": {
        "en": ("Day 2 of Fall, Year 2", "A Soldier's Star", "Bring Kent a Starfruit."),
        "skills": (10, 9, 8, 9, 8), "counts": (69, 34, 1, 17, 0, 3)},
}


class RealSaves(unittest.TestCase):
    def test_the_game_says_the_same(self):
        found = {name: HERE / "stages" / name / "SaveGameInfo" for name in SAID}
        if not all(path.is_file() for path in found.values()):
            self.skipTest("the saves are not on this machine")
        for name, said in SAID.items():
            for code in LANGUAGES:
                with self.subTest(name, language=code), patch.dict(os.environ, CONTINUE_LANG=code):
                    card = reader.read(found[name])
                    if code in said:
                        self.assertEqual((card["place"], card["chapter"], card["progress"]["objective_desc"]), said[code])
                    self.assertEqual(tuple(card["progress"][key] for key in reader.SKILLS), said["skills"])
                    counts = ("shipped", "fish", "cooking", "crafting", "friends", "stardrops")
                    self.assertEqual(tuple(card["progress"][key] for key in counts), said["counts"])

    def test_hashes(self):
        rows = json.loads((HERE / "stages.json").read_text(encoding="utf-8"))
        for row in rows["stages"] + rows["cross_checks"]:
            for name, digest in row["sha256"].items():
                path = HERE / row["path"] / name
                if not path.is_file():
                    self.skipTest("the saves are not on this machine")
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)


def varint(number):
    out = bytearray()
    while number >= 128:
        out.append(number & 127 | 128)
        number >>= 7
    return bytes(out) + bytes([number])


def text(value):
    return varint(len(value.encode())) + value.encode()


def pack(body, compressed=False):
    """A file of the game around `body`; compressed: one frame of LZX with a stored block."""
    if compressed:
        frame = stored(body)
        body = struct.pack("<I", len(body)) + b"\xff" + len(body).to_bytes(2, "big") + len(frame).to_bytes(2, "big") + frame + bytes(5)
    return b"XNBw\x05" + bytes([0x80 if compressed else 0]) + struct.pack("<I", 10 + len(body)) + body


def content(names, body):
    prefix = "Microsoft.Xna.Framework.Content."
    return varint(len(names)) + b"".join(text(prefix + name) + bytes(4) for name in names) + b"\0" + body


def texts(entries, compressed=False):
    body = b"\x01" + struct.pack("<I", len(entries)) + b"".join(b"\x02" + text(key) + b"\x02" + text(value) for key, value in entries)
    return pack(content(["DictionaryReader`2[[System.String, mscorlib],[System.String, mscorlib]]", "StringReader"], body), compressed)


class Bits:
    def __init__(self):
        self.bits = ""

    def write(self, value, count):
        self.bits += format(value, f"0{count}b")

    def finish(self):
        bits = self.bits + "0" * (-len(self.bits) % 16)
        return b"".join(struct.pack("<H", int(bits[at:at + 16], 2)) for at in range(0, len(bits), 16))


def stored(data, first=True):
    bits = Bits()
    if first:
        bits.write(0, 1)
    bits.write(3, 3)
    bits.write(len(data), 24)
    return bits.finish() + struct.pack("<3I", 1, 1, 1) + data


def packed(data, kind, repeat=False):
    """A block with trees in which every symbol has the same length."""
    bits = Bits()
    bits.write(0, 1)
    bits.write(kind, 3)
    bits.write(len(data) + 2 * repeat, 24)
    if kind == 2:
        for _ in range(8):
            bits.write(3, 3)
    for count, delta in ((256, 8), (256, 8), (249, 0)):
        for _ in range(20):
            bits.write(5, 4)
        for _ in range(count):
            bits.write(delta, 5)
    for value in data:
        bits.write(value, 9)
    if repeat:
        bits.write(256, 9)
    return bits.finish()


class FilesOfTheGame(unittest.TestCase):
    def test_texts(self):
        for compressed in (False, True):
            raw = texts([("a", "Ж"), ("b", "two")], compressed)
            self.assertEqual(xnb.load(raw), {"a": "Ж", "b": "two"})
            for end in range(len(raw)):
                with self.assertRaises(ValueError):
                    xnb.load(raw[:end])

    def test_a_class_of_the_game(self):
        known = tables.classes("Child < Parent: Price:int Names Size:Point Best:enum? Worst:enum?\nParent: Name Ready:bool")
        names = ["DictionaryReader`2[[System.String, mscorlib],[Game.Child, Game]]", "StringReader", "ReflectiveReader`1[[Game.Child, Game]]",
                 "ListReader`1[[System.Int32, mscorlib]]"]
        body = (b"\x01" + struct.pack("<I", 1) + b"\x02" + text("key") + b"\x03"
                + b"\x02" + text("Parsnip") + b"\x01"                       # the parent first
                + struct.pack("<i", 35) + b"\x04" + struct.pack("<I2i", 2, 7, 8) + struct.pack("<2i", 3, 4) + b"\x01" + struct.pack("<i", 2) + b"\x00")
        self.assertEqual(xnb.load(pack(content(names, body)), known), {
            "key": {"Name": "Parsnip", "Ready": True, "Price": 35, "Names": [7, 8], "Size": [3, 4], "Best": 2, "Worst": None}})

    def test_what_is_refused(self):
        raw = texts([("a", "b")])
        for broken in (raw + b"x", b"bad" + raw[3:], raw[:4] + b"\x04" + raw[5:], raw[:5] + b"\x40" + raw[6:], texts([("a", "b"), ("a", "c")]),
                       pack(content(["Texture2DReader"], b"\x01")), pack(content(["StringReader"], b"\x02"))):
            with self.assertRaises(ValueError):
                xnb.load(broken)
        with self.assertRaises(ValueError):
            xnb.Huffman([1, 1, 1])
        for frame, size in ((b"\0\x80", 1), (bytes(16), 1), (b"\xff" * 8, 32769)):
            with self.assertRaises(ValueError):
                xnb.LZX16().frame(frame, size)

    def test_compression(self):
        for kind in (1, 2):
            self.assertEqual(xnb.LZX16().frame(packed(b"SYNTHETIC", kind), 9), b"SYNTHETIC")
            self.assertEqual(xnb.LZX16().frame(packed(b"abc", kind, repeat=True), 5), b"abccc")
        decoder = xnb.LZX16()
        self.assertEqual([decoder.frame(stored(b"abcd"), 4), decoder.frame(stored(b"efgh", first=False), 4)], [b"abcd", b"efgh"])

    def test_the_shipped_table(self):
        self.assertEqual({key: len(value) for key, value in TABLE["lists"].items()}, {
            "shipped": 154, "fish": 72, "artifacts": 42, "minerals": 53, "cooking": 81, "crafting": 149, "friends": 34})
        self.assertEqual(sorted(set(TABLE["lists"]["friends"].values())), [2000, 2500])
        for id, texts_of in TABLE["quests"].items():
            for part in ("title", "objective"):
                self.assertEqual(set(texts_of[part]), set(LANGUAGES) - {"uk"}, id)
        for name, words in TABLE["word"].items():
            self.assertEqual(set(words), set(LANGUAGES), name)


if __name__ == "__main__":
    unittest.main()
