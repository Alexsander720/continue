"""Life is Strange: Double Exposure: slots written here byte by byte, and the numbers of two real ones."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
from ddsaves import life_is_strange_double_exposure as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("life_is_strange_double_exposure")
STAGES = HERE / "stages"
SCENES, PARTS, HINTS = TABLE["scenes"], TABLE["parts"], TABLE["hints"]
CHOICES = {choice["question"]["en"]: key for key, choice in TABLE["choices"].items()}
# The way through the first chapter and into the second, with the scenes that have no title of their own.
WAY = ["EP1_S1_A", "EP1_S2_A", "EP1_S3_A", "EP1_S3_B", "EP1_S3_C", "EP1_S4_A", "EP1_S5_F", "EP1_S5_E", "End_Episode_EP2_S1_A", "EP2_S1_A", "EP2_S2_A"]


def size(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes([*out, value])


def signed(body):
    return hashlib.md5(body).hexdigest().encode() + body


def header(scene, timeline=1):
    chapter, rest = scene.split("_", 1)
    text = json.dumps({"Timeline": timeline}).encode()
    body = (b"\x64\x08\x01\x13" + size(len(chapter)) + chapter.encode() + b"\x1b" + size(len(rest)) + rest.encode() + b"\x20\x04\x2b\x08" + bytes(8)
            + b"\x30\x00\x3b" + size(len(text)) + text + b"\0")
    return signed(b"PBL\xaa" + size(len(body)) + body)


def variable(name, value):
    name = name.encode()
    kind, raw = (1, bytes([value])) if isinstance(value, int) else (20, value.encode() + b"\0")
    row = b"L\x0b" + raw.ljust(38, b"\0") + b"\x13" + bytes(38) + b"\x1b" + bytes(38) + b"\x20\x00(" + bytes([kind]) + b"\x00K\x0b\x00\x00\x11\x0b"
    return b"I\x0b" + size(len(name)) + name + b"\x13" + size(len(row) + 20) + row + size(len(name)) + name + b"#\x003\x01" + bytes(5)


def slot(scenes, variables):
    """`scenes` in the order they were reached; the file keeps them in another one, with twice the number of each."""
    rows = [size(len(name)) + name + size(2 * number) for number, name in
            enumerate((scene if scene.startswith("End") else "Scene_" + scene).encode() for scene in scenes)]
    listing = size(len(rows)) + b"".join(sorted(rows))
    inside = b"\x02\\+" + size(len(listing)) + listing + b"3\x08" + b"".join(variable(*row) for row in variables)
    outside = b"\x63\x08\x02\x13" + size(len(inside) + 9) + b"\x6b\x0b" + size(len(inside)) + inside + b"\0"
    return signed(b"PBL\xaa" + size(len(outside)) + outside)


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

    def write(self, scene, way, photos=(), made=(), more=(), number=1):
        variables = [("ds_unlocked_" + photo, 1) for photo in photos] + [(CHOICES[question], answer) for question, answer in made]
        (self.root / f"SaveSlot_{number}_header.sav").write_bytes(header(scene))
        (self.root / f"SaveSlot_{number}.sav").write_bytes(slot(way, [*variables, *more]))
        return self.root / f"SaveSlot_{number}_header.sav"

    def card(self, scene="EP2_S2_A", way=WAY, **more):
        self.write(scene, way, **more)
        return reader.read(self.root)

    def shown(self, card):
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def answer(self, question, text):
        return question, next(key for key, answer in TABLE["choices"][CHOICES[question]]["answers"].items() if answer["en"] == text)


class Card(Case):
    def test_the_scene_and_what_happens_in_it(self):
        card = self.card()
        self.assertEqual((card["place"], card["chapter"], card["objective"]),
                         ("By the Horns", "Chapter 2: Penumbra", "Max seeks answers about the cow skull."))
        self.assertEqual(card["progress"]["objective_desc"], card["objective"])
        self.assertEqual(self.shown(card)["story"], "stage 7 of 29")
        self.assertLessEqual({"place", "chapter", "objective", "story", "photos", "choices"}, set(card["proven"]))

    def test_a_part_of_a_scene_goes_under_its_title(self):
        card = self.card("EP1_S3_C", WAY[:5])
        self.assertEqual((card["place"], self.shown(card)["story"]), ("Things Are Looking Up", "stage 3 of 29"))
        self.assertEqual(self.card("EP5_S2_J", ["EP5_S2_J"])["place"], "Where Do We Go From Here?")

    def test_a_scene_nobody_knows(self):
        card = self.card("EP2_S9_Z", [*WAY, "EP2_S9_Z"])
        self.assertEqual((card["place"], card["chapter"], card["objective"]), (None, "Chapter 2: Penumbra", None))
        self.assertNotIn("place", card["proven"])
        self.assertEqual(self.shown(card)["story"], "stage 7 of 29")

    def test_the_end(self):
        way = [*WAY, "EP5_S4_A", "EP5_S4_B", "EP5_S5_B", "End_Episode_5"]
        card = self.card("EP5_S5_B", way)
        self.assertEqual((card["place"], self.shown(card)["story"]), ("Back Together Again", "Story completed"))
        again = self.card("EP1_S2_A", way)                          # an older scene is played once more
        self.assertEqual(self.shown(again)["story"], "stage 2 of 29")

    def test_photos_by_chapters(self):
        card = self.card(photos=["Ep1_s2_a_collectible", "Ep1_s3_b_collectible", "Ep1_s4_a_collectible", "ep2_s1_a_td_collectible"])
        shown = self.shown(card)
        self.assertEqual((shown["chapter_1"], shown["chapter_2"], shown["photo_hint"]), ("3/3", "1/5", "N. Quad, Pergola, Dec 6"))
        self.assertNotIn("chapter_3", shown)                        # nobody has been there yet
        self.assertEqual((card["progress"]["photos"], card["progress"]["photos_total"]), (4, 20))

    def test_the_hint_goes_away_with_the_photo(self):
        shown = self.shown(self.card(photos=["Ep2_s2_a_tl_snow_collectible"]))
        self.assertNotIn("photo_hint", shown)
        three = SCENES["EP3_S3_A"]["photos"]
        shown = self.shown(self.card("EP3_S3_B", [*WAY, "EP3_S3_A", "EP3_S3_B"], photos=three[:1]))
        self.assertEqual(shown["photo_hint"], HINTS[three[1]]["en"])

    def test_a_photo_that_was_only_seen_is_not_found(self):
        shown = self.shown(self.card(more=[("ds_seen_Ep1_s2_a_collectible", 1), ("ds_unlocked_Ep1_s3_b_collectible", 0)]))
        self.assertEqual(shown["chapter_1"], "0/3")

    def test_the_last_choice_and_chloe(self):
        chloe = self.answer("What Happened to Chloe?", "Chloe died")
        card = self.card(made=[chloe])
        facts = {fact["id"]: (fact["label"], fact["value"]) for fact in card["facts"] if "value" in fact}
        self.assertEqual(facts["choice"], ("What Happened to Chloe?", "Chloe died"))
        self.assertNotIn("chloe", facts)                            # the same answer is not told twice
        card = self.card(made=[self.answer("Agree to inform Alderman?", "Refuse"), chloe])
        facts = {fact["id"]: (fact["label"], fact["value"]) for fact in card["facts"] if "value" in fact}
        self.assertEqual((facts["choice"], facts["chloe"]), (("Agree to inform Alderman?", "Refuse"), ("What Happened to Chloe?", "Chloe died")))
        self.assertEqual(card["progress"]["choices"], 2)

    def test_an_answer_the_table_does_not_know(self):
        shown = self.shown(self.card(made=[("What Happened to Chloe?", "0" * 32)]))
        self.assertFalse({"choice", "chloe"} & set(shown))

    def test_the_album(self):
        self.write("EP2_S2_A", WAY)
        (self.root / "PhotoSave_1.sav").write_bytes(b"GVAS")
        album = {"PlayerSaveSlotName": "PhotoSave_1", "PhotoData": [["ep1_s1_a_bar", {}], ["ep1_s1_a_lanes", {}]]}
        with patch.object(reader.gvas, "read", return_value={"props": album}):
            self.assertEqual(self.shown(reader.read(self.root))["photos_taken"], "2")
        with patch.object(reader.gvas, "read", return_value={"props": {**album, "PlayerSaveSlotName": "PhotoSave_2"}}):
            card = reader.read(self.root)
        self.assertNotIn("photos_taken", card["progress"])          # the album of another slot
        self.assertEqual(card["place"], "By the Horns")

    def test_every_language(self):
        made = [self.answer("Agree to inform Alderman?", "Refuse"), self.answer("What Happened to Chloe?", "Chloe lived")]
        self.write("EP2_S2_A", WAY, made=made)
        seen = {}
        for language in LANGUAGES:
            self.language(language)
            card = reader.read(self.root)
            facts = {fact["id"]: fact for fact in card["facts"]}
            seen[language] = (card["place"], card["chapter"], card["objective"], facts["choice"]["label"], facts["chloe"]["value"])
        self.assertEqual(seen["ru"], ("Бодливая корова", "Глава 2: Полутень", "Макс пытается выяснить, кто разбил стекло в машине Сафи.",
                                      "Помочь Олдермену со следствием?", "Хлоя выжила"))
        self.assertEqual(seen["zh-cn"][1], "第二章：半影")
        self.assertEqual(seen["uk"], seen["en"])                    # the game has no Ukrainian


class Files(Case):
    def test_damage(self):
        path = self.write("EP2_S2_A", WAY, photos=["Ep1_s2_a_collectible"])
        whole = {name: (self.root / name).read_bytes() for name in ("SaveSlot_1_header.sav", "SaveSlot_1.sav")}
        for name, data in whole.items():
            for broken in (b"", data[:40], data[:-1], data[:60] + bytes([data[60] ^ 1]) + data[61:], signed(data[32:45])):
                (self.root / name).write_bytes(broken)
                self.assertFalse(reader.read(path).get("facts"), (name, len(broken)))
            (self.root / name).write_bytes(data)
        self.assertTrue(reader.read(path)["facts"])
        (self.root / "SaveSlot_1.sav").unlink()
        self.assertFalse(reader.read(path).get("facts"))

    def test_the_newest_slot_and_its_copies(self):
        old, new = self.write("EP1_S2_A", WAY[:2]), self.write("EP2_S1_A", WAY[:10], number=2)
        os.utime(old, (1000, 1000))
        self.assertEqual(reader.find(self.root), new)
        self.assertEqual(reader.find(self.root / "SaveSlot_1.sav"), old)
        for name in ("SaveSlot_2_header.sav", "SaveSlot_2.sav"):    # the game keeps a copy of every slot
            (self.root / name).rename(self.root / name.replace(".sav", "_backup.sav"))
        self.assertEqual(reader.find(self.root), old)
        self.assertEqual(reader.read(self.root / "SaveSlot_2_backup.sav")["place"], "Table for Three")
        (self.root / "Preferences.sav").write_bytes(b"x")
        self.assertIsNone(reader.find(self.root / "Preferences.sav"))
        self.assertIsNone(reader.find(self.root / "SaveSlot_7.sav"))

    def test_where_the_game_keeps_them(self):
        home = self.root / "pfx/drive_c/users/steamuser"
        folder = home / "Documents" / reader.FOLDER
        folder.mkdir(parents=True)
        self.write("EP2_S2_A", WAY)
        for item in list(self.root.glob("*.sav")):
            item.rename(folder / item.name)
        with patch.object(reader, "documents_dirs", return_value=[]), patch.object(reader, "proton_user", return_value=[home]):
            self.assertEqual(reader.read()["place"], "By the Horns")

    def test_the_shipped_table(self):
        self.assertEqual((len(SCENES), len(HINTS), len(TABLE["choices"]), len(TABLE["chapters"])), (29, 20, 14, 5))
        self.assertEqual(sorted(photo for scene in SCENES.values() for photo in scene["photos"]), sorted(HINTS))
        self.assertLessEqual(set(PARTS.values()), set(SCENES))
        self.assertEqual(next(iter(CHOICES)), "What Happened to Chloe?")
        self.assertTrue(all(len(value) == 64 for value in TABLE["_source"]["files"].values()))
        texts = []

        def walk(node):
            if isinstance(node, dict) and node.get("_i18n"):
                texts.append(node)
            elif isinstance(node, dict):
                for item in node.values():
                    walk(item)
        walk(TABLE)
        self.assertGreater(len(texts), 120)
        for text in texts:
            self.assertTrue(set(text) - {"_i18n"} <= set(LANGUAGES) and text["en"] == text["en"].strip(), text)


@unittest.skipUnless(any(STAGES.glob("stage_*")), "the saves stay with the maintainer")
class Stages(Case):
    ANSWERS = {
        "stage_01_ep2_by_the_horns": ("By the Horns", 7, 4, 3, 11),
        "stage_02_ep5_the_end": ("Back Together Again", 29, 17, 14, 33),
    }

    def test_known_answers(self):
        for name, answer in self.ANSWERS.items():
            card = reader.read(STAGES / name)
            now = card["progress"]
            self.assertEqual((card["place"], now["story"], now["photos"], now["choices"], now["photos_taken"]), answer)

    def test_the_saves_are_the_ones_of_the_proof(self):
        for row in json.loads((HERE / "stages.json").read_text(encoding="utf-8"))["stages"]:
            for name, checksum in row["sha256"].items():
                self.assertEqual(hashlib.sha256((HERE / row["path"] / name).read_bytes()).hexdigest(), checksum)


if __name__ == "__main__":
    unittest.main()
