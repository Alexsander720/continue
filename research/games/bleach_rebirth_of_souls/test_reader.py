"""Synthetic layouts only. No local save or installation required."""
from functools import lru_cache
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

NAME = "savedata.bin"


@lru_cache(maxsize=1)
def sample():
    """Generate a shape-compatible tree with artificial tags, keys and leaves."""
    data = bytearray()
    tags = {}
    keys = {}

    def emit(kind):
        groups = tables.CHILDREN[kind]
        data.extend(struct.pack("<I", sum(size for _, size in groups)))
        for group, (child, size) in enumerate(groups):
            tag = tags.setdefault(child, len(tags) + 1)
            field = keys.setdefault((kind, group), len(keys) + 100)
            for index in range(size):
                data.extend(struct.pack("<III", tag, field, index))
                if child in tables.WIDTHS:
                    data.extend(bytes([index % 251]) * tables.WIDTHS[child])
                else:
                    emit(child)
    emit("root")
    return bytes(data)


class LayoutTests(unittest.TestCase):
    def reject(self, raw):
        with self.assertRaises(ValueError):
            reader.inspect_bytes(NAME, raw)

    def corrupt(self, offset, number):
        data = bytearray(sample())
        struct.pack_into("<I", data, offset, number)
        self.reject(bytes(data))

    def test_totals(self):
        info = reader.inspect_bytes(NAME, sample())
        self.assertEqual(info["root_records"], 91)
        self.assertEqual(info["stored_bytes"], 1_800_787)
        self.assertEqual(info["records"], 137419)
        self.assertEqual(info["distinct_tags"], 33)
        self.assertEqual(info["leaf_counts_by_width"], {1: 131619, 2: 1540, 4: 2806, 8: 4})

    def test_boundaries(self):
        for size in (0, 3, 20, 276, 964, 2884, 2916, 1723220, 1800409, 1800786):
            self.reject(sample()[:size])

    def test_trailing(self):
        self.reject(sample() + b"x")

    def test_zero_tree(self):
        self.reject(bytes(reader.MAX_BYTES))

    def test_root_count(self):
        for count in (0, 90, 92, 0xffffffff):
            self.corrupt(0, count)

    def test_nested_counts(self):
        for pos in (16, 288, 2896, 2912, 1723248, 1743053, 1800629):
            self.corrupt(pos, 0xffffffff)

    def test_field_zero(self):
        self.corrupt(8, 0)

    def test_tag_zero(self):
        self.corrupt(4, 0)

    def test_tag_collision(self):
        self.corrupt(20, 1)

    def test_noncontiguous_index(self):
        self.corrupt(44, 2)

    def test_aliased_fields(self):
        self.corrupt(56, struct.unpack_from("<I", sample(), 24)[0])

    def test_changed_field(self):
        self.corrupt(40, 9876)

    def test_inconsistent_type(self):
        self.corrupt(36, 9876)

    def test_changed_key_across_parents(self):
        self.corrupt(2916 + 1680 + 4, 9876)

    def test_last_index(self):
        self.corrupt(1800774 + 8, 1)

    def test_opaque_leaf_never_displayed(self):
        mutated = bytearray(sample())
        for pos in (32, 304, 2928, 1746685, len(mutated) - 1):
            mutated[pos] ^= 255
        self.assertEqual(reader.inspect_bytes(NAME, bytes(mutated)),
                         reader.inspect_bytes(NAME, sample()))

    def test_fuzz_subtree(self):
        rng = random.Random(58)
        for _ in range(24):
            row = rng.randrange(16)
            column = rng.randrange(128)
            self.corrupt(2916 + 1680 * row + 13 * column + 8, rng.randrange(128, 65536))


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

    def test_numeric_child(self):
        account = self.folder / "12"
        account.mkdir()
        self.path.rename(account / NAME)
        self.assertEqual(reader.discover(self.folder), [account / NAME])
        self.assertNotIn("12/", str(reader.read(self.folder)))

    def test_no_account_guess(self):
        for key in ("12", "34"):
            directory = self.folder / key
            directory.mkdir()
            (directory / NAME).write_bytes(sample())
        self.path.unlink()
        self.empty(self.folder)

    def test_ignore_nonnumeric_folder(self):
        folder = self.folder / "not_an_account"
        folder.mkdir()
        self.path.rename(folder / NAME)
        self.empty(self.folder)

    def test_directory_limit(self):
        self.path.unlink()
        for index in range(129):
            (self.folder / ("dummy" + str(index))).touch()
        with self.assertRaises(ValueError):
            reader.discover(self.folder)


if __name__ == "__main__":
    unittest.main()
