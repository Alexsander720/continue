"""Synthetic layouts only. No local save or installation required."""
import json
import os
from pathlib import Path
import random
import stat
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import reader
import tables

NAME = "Avocado"
ARRAYS = "DrPierceARealDr"
SCENE = "ExitSignPerson"
SLOTS = "LoagieSonic"
LIST = "SaturdayBeans"


def encode(data):
    return bytes(x ^ 129 for x in data)


def word(n):
    return struct.pack("<I", n)


def text(value):
    return bytes([len(value)]) + value.encode("ascii")


def sample():
    return encode(word(3) + text("Test Room") + bytes([1]) + struct.pack("<10f", *range(10)))


def arrays():
    data = bytearray(word(3) + word(7))
    for key, size in (("PullFireAlarm", 67), ("ClickFireExtinguisher", 94),
                      ("SeeConstellation", 7), ("CollectChessPieces", 15),
                      ("ClickBlueprint", 15), ("SodaTypes", 7), ("ActualEggs", 8)):
        data.extend(text(key) + word(size) + bytes(i % 2 for i in range(size)))
    return encode(data + word(0) + bytes([0]))


def fixtures():
    slots = b"".join(word(i) + text("Test" + str(i)) for i in range(3))
    return {NAME: sample(), ARRAYS: arrays(), SLOTS: encode(word(2) + bytes(8) + word(3) + slots),
            SCENE: encode(word(1) + word(33) + text("Test Room") + bytes([0])),
            LIST: encode(word(1) + word(2) + text("Alpha") + text("Beta"))}


class LayoutTests(unittest.TestCase):
    def reject(self, name, data):
        with self.assertRaises(ValueError):
            reader.decode(name, data)

    def corrupt(self, name, offset, replacement):
        data = bytearray(encode(fixtures()[name]))
        data[offset:offset + len(replacement)] = replacement
        self.reject(name, encode(data))

    def test_components(self):
        result = reader.decode(NAME, sample())
        self.assertEqual(result["identifier"], "Test Room")
        self.assertEqual(result["flag"], 1)
        self.assertEqual(result["components"], tuple(range(10)))

    def test_groups(self):
        data = arrays()
        self.assertEqual(len(data), 362)
        groups = reader.decode(ARRAYS, data)["groups"]
        self.assertEqual(len(groups), 7)
        self.assertEqual(len(groups["PullFireAlarm"]), 67)
        self.assertEqual(sum(groups["ClickFireExtinguisher"]), 47)
        self.assertEqual(groups["SodaTypes"], (0, 1, 0, 1, 0, 1, 0))

    def test_scene(self):
        result = reader.decode(SCENE, fixtures()[SCENE])
        self.assertEqual((result["number"], result["identifier"], result["flag"]),
                         (33, "Test Room", 0))

    def test_slots(self):
        result = reader.decode(SLOTS, fixtures()[SLOTS])
        self.assertEqual(result["entries"], {0: "Test0", 1: "Test1", 2: "Test2"})

    def test_list(self):
        self.assertEqual(reader.decode(LIST, fixtures()[LIST])["entries"], ("Alpha", "Beta"))

    def test_full_folder_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for key, raw in fixtures().items():
                (folder / key).write_bytes(raw)
            card = reader.read(folder)
            self.assertEqual(set(card["diagnostics"]), set(fixtures()))
            self.assertNotIn("Test Room", repr(card))
            self.assertNotIn("Alpha", repr(card))
            (folder / LIST).write_bytes(b"bad")
            self.assertFalse(reader.read(folder)["diagnostics"])

    def test_every_truncation(self):
        for key, raw in fixtures().items():
            for end in range(len(raw)):
                self.reject(key, raw[:end])

    def test_trailing(self):
        for key, raw in fixtures().items():
            self.reject(key, raw + bytes(1))

    def test_wrong_mask(self):
        for key, raw in fixtures().items():
            self.reject(key, encode(raw))

    def test_version(self):
        for key in fixtures():
            self.corrupt(key, 0, word(99))

    def test_unknown_stream(self):
        self.reject("unknown", sample())

    def test_input_cap(self):
        self.reject(NAME, bytes(reader.MAX_BYTES + 1))

    def test_non_bytes(self):
        self.reject(NAME, bytearray(sample()))

    def test_nonfinite(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            self.corrupt(NAME, 15, struct.pack("<f", value))

    def test_component_flag(self):
        self.corrupt(NAME, 14, bytes([2]))

    def test_scene_flag(self):
        self.corrupt(SCENE, 18, bytes([2]))

    def test_missing_identifier(self):
        self.corrupt(NAME, 4, bytes(1))

    def test_long_identifier(self):
        self.reject(LIST, encode(word(1) + word(1) + text("a" * 128)))

    def test_max_identifier(self):
        data = encode(word(1) + word(1) + text("a" * 127))
        self.assertEqual(len(reader.decode(LIST, data)["entries"][0]), 127)

    def test_invalid_characters(self):
        for value in (0, 10, 32, 127, 255):
            self.corrupt(NAME, 5, bytes([value]))

    def test_group_count(self):
        self.corrupt(ARRAYS, 4, word(8))

    def test_group_name(self):
        self.corrupt(ARRAYS, 9, b"X")

    def test_group_width(self):
        self.corrupt(ARRAYS, 22, word(0xffffffff))

    def test_group_flags(self):
        self.corrupt(ARRAYS, 26, bytes([3]))

    def test_group_tail(self):
        self.corrupt(ARRAYS, 357, word(1))
        self.corrupt(ARRAYS, 361, bytes([2]))

    def test_reserved_slots(self):
        for pos in (4, 8):
            self.corrupt(SLOTS, pos, word(1))

    def test_slot_count(self):
        self.corrupt(SLOTS, 12, word(4))

    def test_duplicate_slot(self):
        self.corrupt(SLOTS, 26, word(0))

    def test_duplicate_list_values(self):
        self.reject(LIST, encode(word(1) + word(2) + text("Item") * 2))

    def test_list_limit(self):
        data = b"".join(text(str(i)) for i in range(129))
        self.reject(LIST, encode(word(1) + word(129) + data))

    def test_fuzz(self):
        rng = random.Random(58)
        for _ in range(500):
            key = rng.choice(tuple(reader.SAVE_NAMES))
            self.reject(key, rng.randbytes(rng.randrange(512)))
        for key, raw in fixtures().items():
            for _ in range(100):
                changed = bytearray(raw)
                changed[rng.randrange(len(raw))] ^= rng.randrange(1, 256)
                try:
                    result = reader.inspect_bytes(key, bytes(changed))
                except ValueError:
                    continue
                self.assertEqual(result["stored_bytes"], len(raw))


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.path = self.folder / NAME
        self.path.write_bytes(sample())

    def empty(self, path):
        card = reader.read(path)
        self.assertEqual(card["status"], "blocked")
        self.assertFalse(card["diagnostics"])
        self.assertFalse(card["facts"])

    def test_snapshot_unchanged(self):
        before = self.path.read_bytes()
        self.assertEqual(reader.snapshot(self.path), before)
        self.assertEqual(self.path.read_bytes(), before)

    def test_direct_file(self):
        card = reader.read(self.path)
        self.assertEqual(list(card["diagnostics"]), [NAME])
        self.assertEqual(card["status"], "blocked")
        for key in ("progress", "facts", "proven", "unproven", "fact_sources"):
            self.assertFalse(card[key])
        for key in ("place", "chapter", "objective"):
            self.assertIsNone(card[key])
        self.assertNotIn(self.folder.name, repr(card))

    def test_folder_ignores_unrelated(self):
        (self.folder / "other").write_bytes(b"junk")
        self.assertEqual(reader.discover(self.folder), [self.path])

    def test_override_only(self):
        with patch.dict(os.environ, {reader.OVERRIDE: str(self.folder)}):
            self.assertEqual(reader.candidate_directories(), [self.folder])
            self.assertEqual(reader.discover(), [self.path])

    def test_windows_candidate(self):
        with patch.dict(os.environ, {reader.OVERRIDE: "", reader.WINDOWS_ENV: str(self.folder)}):
            with patch("ddsaves._common.proton_user", return_value=[]):
                self.assertIn(self.folder / reader.WINDOWS_SUBDIR, reader.candidate_directories())

    def test_proton_candidate(self):
        with patch.dict(os.environ, {reader.OVERRIDE: ""}):
            with patch("ddsaves._common.proton_user", return_value=[self.folder]) as prefix:
                self.assertIn(self.folder / reader.PROTON_SUBDIR, reader.candidate_directories())
                prefix.assert_called_once_with(reader.APPID)

    def test_missing(self):
        self.empty(self.folder / "absent")

    def test_unknown_filename(self):
        other = self.folder / "other"
        self.path.rename(other)
        self.empty(other)
        self.empty(self.folder)

    def test_empty_file(self):
        self.path.write_bytes(b"")
        self.empty(self.path)

    def test_oversized_file(self):
        with self.path.open("wb") as handle:
            handle.truncate(reader.MAX_BYTES + 1)
        with patch.object(Path, "open", side_effect=AssertionError):
            self.empty(self.path)

    def test_traversal(self):
        self.empty(self.folder / ".." / self.folder.name / NAME)

    def test_directory_as_save(self):
        self.path.unlink()
        self.path.mkdir()
        self.empty(self.folder)

    def test_hardlink(self):
        try:
            os.link(self.path, self.folder / "alias")
        except PermissionError:
            original = Path.lstat
            def metadata(path):
                if path == self.path:
                    return SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=2)
                return original(path)
            with patch.object(Path, "lstat", metadata):
                self.empty(self.path)
                self.empty(self.folder)
        else:
            self.empty(self.path)
            self.empty(self.folder)

    def test_symlink(self):
        source = self.folder / "other"
        self.path.rename(source)
        try:
            self.path.symlink_to(source)
        except OSError:
            self.mock_link(self.path, stat.S_IFLNK, 0)
        else:
            self.empty(self.path)

    def mock_link(self, target, mode, attributes):
        original = Path.lstat
        def metadata(path):
            if path == target:
                return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
            return original(path)
        with patch.object(Path, "lstat", metadata):
            self.empty(self.path)

    def test_linked_ancestor(self):
        self.mock_link(self.folder, stat.S_IFLNK, 0)

    def test_reparse_ancestor(self):
        self.mock_link(self.folder, stat.S_IFDIR, 0x400)

    def test_reparse_file(self):
        self.mock_link(self.path, stat.S_IFREG, 0x400)

    def test_changed_identity(self):
        info = self.path.stat()
        fake = SimpleNamespace(st_mode=info.st_mode, st_nlink=1, st_dev=info.st_dev,
                               st_ino=info.st_ino + 1, st_size=info.st_size,
                               st_mtime_ns=info.st_mtime_ns)
        with patch.object(os, "fstat", return_value=fake):
            self.empty(self.path)
        with patch.object(os, "fstat", side_effect=[info, fake]):
            self.empty(self.path)

    def test_generator_blocked(self):
        output = self.folder / "generated"
        with self.assertRaises(tables.BlockedError):
            tables.generate(self.folder, output=output)
        self.assertFalse(output.exists())

    def test_no_stages_or_icons(self):
        pack = Path(__file__).parent
        manifest = json.loads((pack / "stages.json").read_text())
        self.assertEqual(manifest["appid"], reader.APPID)
        self.assertFalse(manifest["stages"])
        self.assertEqual(json.loads((pack / "icons.json").read_text()), {})


if __name__ == "__main__":
    unittest.main()
