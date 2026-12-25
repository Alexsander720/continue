"""Synthetic saves in the game's own container, safety checks and the recorded stages (local only)."""
import base64
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import tempfile
import unittest
from unittest.mock import patch

from ddsaves import fran_bow as reader
from ddsaves._common import LANGUAGES, table
import tables

ROOT = Path(__file__).parent


def _text(value):
    raw, size = value.encode("utf-8"), bytearray()
    left = len(raw)
    while left > 127:
        size.append(left & 127 | 128)
        left >>= 7
    return bytes(size) + bytes([left]) + raw


class Stream:
    """Writes the few BinaryFormatter records an Adventure Creator save is made of."""

    def __init__(self, name, fields):
        self.last = 0
        self.raw = b"\0" + struct.pack("<iiii", 1, -1, 1, 0) + self.record(name, fields) + b"\x0b"

    def number(self):
        self.last += 1
        return struct.pack("<i", self.last)

    def record(self, name, fields):
        head = b"\4" + self.number() + _text(name) + struct.pack("<i", len(fields)) + b"".join(map(_text, fields))
        kinds, infos, values = bytearray(), b"", b""
        for value in fields.values():
            if isinstance(value, int):
                kinds.append(0); infos += b"\x08"; values += struct.pack("<i", value)
            elif isinstance(value, str):
                kinds.append(1); values += b"\6" + self.number() + _text(value)
            elif isinstance(value, tuple):
                kinds.append(2); values += self.record(*value)
            else:
                kinds.append(5); values += b"\x10" + self.number() + struct.pack("<i", len(value))
                values += b"".join(self.record(*item) for item in value)
        return head + bytes(kinds) + infos + values


def _list(kind, items):
    name = f"System.Collections.Generic.List`1[[{kind}, Assembly-CSharp, Version=0.0.0.0]]"
    return name, {"_items": items, "_size": len(items), "_version": 1}


def save(room="Franroom", inventory="4:1|10:1", main_class="AC.SaveData"):
    player = ("AC.PlayerData", {"playerID": 0, "currentScene": 34, "previousScene": 47, "currentSceneName": room,
                                "previousSceneName": "window1", "inventoryData": inventory})
    main = ("AC.MainData", {"currentPlayerID": 0, "runtimeVariablesData": "10:0|32:1"})
    first = Stream(main_class, {"mainData": main, "playerData": _list("AC.PlayerData", [player])}).raw
    second = Stream(*_list("AC.SingleLevelData", [("AC.SingleLevelData", {"sceneNumber": 34})])).raw
    return b"Binary" + base64.b64encode(first) + b"||" + base64.b64encode(second)


class ReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "FranBow_0.save"
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, {"CONTINUE_LANG": code})
        change.start()
        self.addCleanup(change.stop)

    def card(self, raw=None, **fields):
        self.path.write_bytes(save(**fields) if raw is None else raw)
        return reader.read(self.path)

    @staticmethod
    def group(card, field="purse"):
        """(heading, [names]) of one row of pictures."""
        [fact] = [fact for fact in card["facts"] if fact["id"] == field]
        [group] = fact["groups"]
        return group["label"], [person["name"] for person in group["people"]]

    def assert_empty(self, card):
        self.assertEqual((card["facts"], card["proven"], card["progress"]), ([], [], {}))
        self.assertFalse(card.get("source_path"))
        self.assertIsNone(card["place"])

    def test_chapter_and_purse(self):
        card = self.card()
        self.assertEqual((card["chapter"], card["place"], card["objective"]), ("Chapter 1", "My Sober Day", None))
        self.assertEqual([fact["id"] for fact in card["facts"]], ["purse", "chapter_achievements"])
        self.assertEqual(self.group(card), ("In the purse · 2", ["cinnamon bun", "golden hook"]))
        self.assertEqual(self.group(card, "chapter_achievements"),
                         ("Achievements of the chapter", ["Sleepy Princess", "I found my way out"]))
        self.assertEqual(card["progress"], {"room": "Franroom", "purse": [4, 10]})
        self.assertEqual(card["fact_sources"], {"item:10": "purse", "item:4": "purse", "ACH_DRUGGER": "chapter",
                                                "ACH_MINI1": "chapter"})
        self.assertEqual(card["proven"], ["place", "chapter", "purse"])
        self.assertEqual(card["source_path"], str(self.path))

    def test_seven_languages(self):
        expected = {"ru": ("Глава 2, часть вторая", "Раздвоение личности", "В сумочке", "окровавленный нож"),
                    "en": ("Chapter 2: Part II", "Double Personality", "In the purse", "bloody knife"),
                    "de": ("Kapitel 2: Teil II", "Doppelte Persönlichkeit", "In der Handtasche", "blutiges Messer"),
                    "es": ("Capítulo 2 (parte 2)", "Personalidad doble", "En el bolso", "cuchillo ensangrentado"),
                    "pt-br": ("Capítulo 2: parte II", "Dupla personalidade", "Na bolsa", "faca com sangue"),
                    # The game has no Ukrainian and no Chinese text: its English is shown, not our own translation.
                    "uk": ("Chapter 2: Part II", "Double Personality", "У сумочці", "bloody knife"),
                    "zh-cn": ("Chapter 2: Part II", "Double Personality", "手提包里", "bloody knife")}
        self.assertEqual(set(expected), set(LANGUAGES))
        for code, words in expected.items():
            with self.subTest(language=code):
                self.language(code)
                card = self.card(room="catbed", inventory="30:1")
                heading, [thing] = self.group(card)
                self.assertEqual((card["chapter"], card["place"], heading, thing), (*words[:2], words[2] + " · 1", words[3]))

    def test_purse_is_newest_first(self):
        purse = lambda ids: self.group(self.card(inventory="|".join(f"{i}:1" for i in ids)))
        self.assertEqual(purse([49, 7, 65, 66, 30])[1], ["bloody knife", "worn ticket", "the book", "green crayon", "matches"])
        heading, shown = purse(range(11, 26))
        self.assertEqual((heading, len(shown)), ("In the purse · 15", reader.SHOWN))   # the heading counts all of them
        self.assertEqual(self.group(self.card(inventory="10:3"))[1], ["cinnamon bun ×3"])

    def test_empty_purse_unknown_and_unused_things(self):
        for inventory in ("", "99999:1"):
            self.assertEqual([fact["id"] for fact in self.card(inventory=inventory)["facts"]], ["chapter_achievements"])
        self.assertEqual(self.card(inventory="")["progress"]["purse"], [])
        self.assertEqual(self.group(self.card(inventory="113:1|8:1|162:1")), ("In the purse · 1", ["hair clip"]))

    def test_every_thing_has_its_picture(self):
        folder = Path(reader.__file__).parent / "data/fran_bow_icons"
        items = table("fran_bow")["items"]
        self.assertEqual({path.name for path in folder.iterdir()}, {f"item_{number}.png" for number in items})
        self.assertTrue(all(path.read_bytes().startswith(b"\x89PNG") for path in folder.iterdir()))
        [fact, _] = self.card()["facts"]
        self.assertEqual([person["icon_rel"] for person in fact["groups"][0]["people"]],
                         [f"ddsaves/data/fran_bow_icons/item_{number}.png" for number in (10, 4)])

    def test_achievements_belong_to_one_chapter(self):
        goals = table("fran_bow")["achievements"]
        keys = [key for rows in goals.values() for key, _ in rows]
        self.assertEqual((len(keys), len(set(keys))), (18, 18))
        self.assertTrue(goals.keys() <= table("fran_bow")["chapters"].keys())
        # The save does not say which are unlocked, so the card says nothing about it: the page asks Steam.
        [_, fact] = self.card()["facts"]
        self.assertEqual([set(person) for person in fact["groups"][0]["people"]], [{"key", "name", "ach_key"}] * 2)
        self.assertEqual([fact["id"] for fact in self.card(room="forestentry")["facts"]], ["purse"])   # none in 2, part I

    def test_room_without_a_chapter_is_not_guessed(self):
        for room in ("mainmenu", "credits", "room from an update", "franroom"):
            card = self.card(room=room)
            self.assertEqual((card["place"], card["chapter"]), (None, None))
            self.assertEqual(card["proven"], ["purse"])
            self.assertEqual(len(card["facts"]), 1)

    def test_every_room_belongs_to_a_named_chapter(self):
        data = table("fran_bow")
        self.assertEqual((len(data["scenes"]), len(data["chapters"])), (138, 7))
        self.assertEqual(set(data["scenes"].values()), set(data["chapters"]))
        for row in data["chapters"].values():
            for part in ("number", "title"):
                self.assertEqual(set(row[part]), {"en", "ru", "de", "es", "pt-br"})
        # The well under the twins' house opens only from their rooms, before the title card of chapter 3.
        self.assertEqual([data["scenes"][room] for room in ("forestentry", "hole", "hangbridge", "boatroom")],
                         ["2a", "2b", "2b", "3"])

    def test_newest_slot_wins_and_other_files_are_ignored(self):
        self.path.write_bytes(save())
        later = self.root / "FranBow_12.save"
        later.write_bytes(save(room="kingroom"))
        for name in ("FranBow_0.jpg", "FranBow_new.save", "FranBow_1.save.bak", "options.save"):
            (self.root / name).write_bytes(b"not a slot")
        os.utime(self.path, (10, 10))
        os.utime(later, (20, 20))
        self.assertEqual(reader.find(self.root), later)
        self.assertEqual(reader.read(self.root)["place"], "Vegetative State")
        self.assertIsNone(reader.find(self.root / "FranBow_0.jpg"))

    def test_windows_linux_and_proton_folders(self):
        for case in ("windows", "linux", "proton"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                home = Path(temporary)
                folder = home / (reader.NATIVE_DIRS[0] if case == "linux" else reader.SUB)
                folder.mkdir(parents=True)
                (folder / "FranBow_0.save").write_bytes(save(room="crashsite"))
                nowhere = home / "absent"
                with patch.dict(os.environ, {"USERPROFILE": str(home if case == "windows" else nowhere)}), \
                        patch.object(reader, "deck_home", return_value=home if case == "linux" else nowhere), \
                        patch.object(reader, "proton_user", return_value=[home] if case == "proton" else []):
                    self.assertEqual(reader.read()["place"], "Doctor's Prescription")

    def test_picture_of_the_same_slot(self):
        self.assertNotIn("save_picture", self.card())
        (self.root / "FranBow_1.jpg").write_bytes(b"another slot")
        self.assertNotIn("save_picture", self.card())
        (self.root / "FranBow_0.jpg").write_bytes(b"named here, checked by save_picture.py")
        self.assertEqual(self.card()["save_picture"], str(self.root / "FranBow_0.jpg"))

    def test_nothing_is_written(self):
        self.path.write_bytes(save())
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns, sorted(self.root.iterdir())
        reader.read(self.path)
        self.assertEqual(before, (self.path.read_bytes(), self.path.stat().st_mtime_ns, sorted(self.root.iterdir())))

    def test_unfinished_and_foreign_files(self):
        raw = save()
        for end in (0, 5, 6, 40, len(raw) // 3, raw.index(b"||"), raw.index(b"||") + 2, len(raw) // 2 * 2 - 400):
            self.assert_empty(self.card(raw[:end]))
        for other in (raw + b"||", raw.replace(b"||", b"|"), b"Binary||", save(main_class="AC.OptionsData"),
                      save(inventory="4"), save(inventory="-4:1"), save(inventory="4:0"), save(room="")):
            self.assert_empty(self.card(other))
        rng = random.Random(362680)
        for _ in range(60):
            broken = bytearray(raw)
            for _ in range(rng.randrange(1, 9)):
                broken[rng.randrange(len(broken))] = rng.randrange(256)
            card = self.card(bytes(broken))
            self.assertIsInstance(card["facts"], list)

    def test_oversized_and_missing(self):
        with self.path.open("wb") as stream:
            stream.truncate(17 * 1024 * 1024)
        self.assert_empty(reader.read(self.path))
        self.assert_empty(reader.read(self.root / "FranBow_7.save"))
        self.assert_empty(reader.read(self.root / "x/../FranBow_0.save"))

    def test_linked_save(self):
        self.path.write_bytes(save())
        slot = self.root / "link"
        slot.mkdir()
        try:
            (slot / "FranBow_0.save").symlink_to(self.path)
        except OSError:
            self.skipTest("host cannot create file symlinks")
        self.assert_empty(reader.read(slot))
        self.assert_empty(reader.read(slot / "FranBow_0.save"))


class TableTests(unittest.TestCase):
    """The generator, on blobs laid out like the game's files but with invented contents."""

    @staticmethod
    def pack(*values):
        out = b""
        for value in values:
            if isinstance(value, bool):
                out += struct.pack("<i", value)
            elif isinstance(value, int):
                out += struct.pack("<i", value)
            elif isinstance(value, float):
                out += struct.pack("<f", value)
            elif value is None:
                out += struct.pack("<iq", 0, 0)
            else:
                raw = value.encode("utf-8")
                out += struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)
        return out

    def test_scene_list(self):
        names = ["Assets/Rooms/SplashScreen.unity", "Assets/Rooms/Ch1/Rooms/Franroom.unity", "Assets/Test/x.unity"]
        blob = b"\0" * 16 + self.pack(3, *names) + b"\xff" * 8
        self.assertEqual(tables.read_scenes(blob), ["SplashScreen", "Ch1/Rooms/Franroom"])
        with self.assertRaises(ValueError):
            tables.read_scenes(b"\0" * 64)

    def test_item_layout(self):
        cursor = (None, False, 0, 0, 0, 1.0, 1.0, False, False, 0.0, 0.0, 0, False, False, "", 0, 0)
        def item(name, number, shown, line):
            return self.pack(name, number, shown, False, False, 0, 0, False, 1, False, False, None, None, None, None,
                             *cursor, line, 0, 0, False, 0, 0, False, "", 0, "", 0, None, None, 0, 0, 0, None, None, False)
        blob = b"\0" * 28 + self.pack("Fran Bow_InventoryManager", 2) + item("rope", 3, "", 9) + item("x", 5, "shown", 10)
        self.assertEqual([(i["name"], i["id"], i["shown"], i["line"]) for i in tables.read_items(blob)],
                         [("rope", 3, "", 9), ("x", 5, "shown", 10)])

    def test_names_follow_the_game(self):
        words = ["corda", "la corde", "Seil", "«верёвка»", "cuerda", ""]
        self.assertEqual(tables.localized("rope", words),
                         {"en": "rope", "ru": "верёвка", "de": "Seil", "es": "cuerda", "pt-br": "corda"})
        self.assertEqual(tables.localized("rope", []), {"en": "rope"})

    def test_a_new_scene_stops_the_generator(self):
        lines = {n: {"text": "Chapter 5:", "translations": []} for pair in tables.CHAPTERS.values() for n in pair if n}
        built = tables.build(["mainmenu", "Ch3/baari"], [], lines)
        self.assertEqual((built["scenes"], built["chapters"]["3"]["number"]), ({"baari": "3"}, {"en": "Chapter 3"}))
        with self.assertRaisesRegex(ValueError, "without a known chapter"):
            tables.build(["Extra/attic2"], [], lines)

    def test_achievement_names(self):
        texts = ["I burn you!", "how"] + [word for number in range(16) for word in (f" name {number}", "how")]
        texts += ["Last", "Find the picture behind the door"]
        def entry(text):
            raw = text.encode("utf-16-le") + b"\0"
            return (bytes([len(raw)]) if len(raw) < 128 else struct.pack(">H", 0x8000 | len(raw))) + raw
        blob = b"\0" * 9 + b"".join(map(entry, texts))
        names = tables.read_achievement_names(blob)
        self.assertEqual((len(names), names["BURNER"], names["DRUGGER"], names["SECRET"]), (18, "I burn you!", "name 0", "Last"))
        with self.assertRaisesRegex(ValueError, "has changed"):
            tables.read_achievement_names(blob.replace("door".encode("utf-16-le"), "wall".encode("utf-16-le")))
        with self.assertRaisesRegex(ValueError, "not found"):
            tables.read_achievement_names(b"\0" * 64)

    def test_unlocking_actions(self):
        def action(number, enabled=True, last=1):
            return self.pack("Triggers an achivement", False, False, "", False, 0, False, False, 0, 0, None, None, None,
                             0, 0, None, None, None, enabled, False, False, False, 0.0, 0.0, 0.0, 0.0, 0.0, number, last)
        blob = b"\1" * 12 + action(3) + b"\2" * 40 + action(16, enabled=False) + action(0)
        self.assertEqual(tables.read_unlocks(blob), {"BURNER", "DRUGGER"})
        self.assertEqual(tables.read_unlocks(b"\0" * 64), set())
        for broken in (action(18), action(2, last=7)):
            with self.assertRaisesRegex(ValueError, "unlock expected"):
                tables.read_unlocks(broken)

    def test_achievements_by_chapter(self):
        scenes = ["Ch1/Rooms/Franroom", "Ch5/House/attic"]
        unlocks = {0: set(tables.BY_NUMBER[:2]), 1: set(tables.BY_NUMBER[2:])}
        rows = tables.achievements(scenes, unlocks, {key: key.title() for key in tables.KEYS})
        self.assertEqual(rows["1"], [["ACH_DRUGGER", "Drugger"], ["ACH_MINI1", "Mini1"]])
        self.assertEqual((list(rows), len(rows["5"])), (["1", "5"], 16))
        unlocks[1].add("DRUGGER")
        with self.assertRaisesRegex(ValueError, "without one chapter: DRUGGER"):
            tables.achievements(scenes, unlocks, dict.fromkeys(tables.KEYS, ""))


@unittest.skipUnless((ROOT / "stages/stage_01_ch1_01_bedroom/FranBow_0.save").exists(), "local stages absent")
class RealStages(unittest.TestCase):
    def test_all_seven_title_cards(self):
        expected = [("Chapter 1", "My Sober Day", []),
                    ("Chapter 1", "My Sober Day", [4]),
                    ("Chapter 1", "My Sober Day", [4, 10]),
                    ("Chapter 2: Part I", "Curiosity Symptoms", [7]),
                    ("Chapter 2: Part II", "Double Personality", [49, 7, 65, 66, 30]),
                    ("Chapter 3", "Vegetative State", [49, 7, 65, 66, 30]),
                    ("Chapter 4: Part I", "My Imaginary Friend", [6, 49, 7, 30, 65, 96]),
                    ("Chapter 4: Part II", "Doctor's Prescription", [49, 7, 65, 66, 30]),
                    ("Chapter 5", "The House of Madness", [])]
        stages = json.loads((ROOT / "stages.json").read_text("utf-8"))["stages"]
        self.assertEqual(len(stages), len(expected))
        with patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
            for stage, (number, title, purse) in zip(stages, expected):
                path = ROOT / stage["path"] / "FranBow_0.save"
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), stage["sha256"]["FranBow_0.save"])
                card = reader.read(path)
                self.assertEqual((card["chapter"], card["place"], card["progress"]["purse"]), (number, title, purse))


if __name__ == "__main__":
    unittest.main()
