"""Synthetic layouts only. No local save or installation required."""
import json
import os
from pathlib import Path
import random
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import reader
import tables

NAME = "SifuSaveGame0.sav"


def sample():
    return bytes(range(256)) * 32


class LayoutTests(unittest.TestCase):
    def test_roles(self):
        for name in reader.SAVE_NAMES:
            info = reader.inspect_bytes(name, sample())
            self.assertEqual(info["role"], "profile" if "Profile" in name else "slot")
            self.assertFalse(info["serialization_verified"])
            self.assertEqual(info["container"], "opaque")

    def test_entropy(self):
        self.assertEqual(reader.inspect_bytes(NAME, sample())["entropy_bits_per_byte"], 8)
        self.assertEqual(reader.inspect_bytes(NAME, bytes(64))["entropy_bits_per_byte"], 0)

    def test_repetition(self):
        data = bytes(range(32)) * 3
        info = reader.inspect_bytes(NAME, data)
        self.assertEqual(info["blocks"], 6)
        self.assertEqual(info["repeated_sample_blocks"], 4)

    def test_prefix_bound(self):
        info = reader.inspect_bytes(NAME, bytes(reader.SAMPLE_BYTES) + sample())
        self.assertEqual(info["sample_bytes"], 204800)
        self.assertEqual(info["entropy_bits_per_byte"], 0)

    def test_alignment(self):
        for length in range(1, 16):
            with self.assertRaises(ValueError):
                reader.inspect_bytes(NAME, sample()[:-length])

    def test_short(self):
        for size in (0, 16):
            with self.assertRaises(ValueError):
                reader.inspect_bytes(NAME, bytes(size))

    def test_cap(self):
        with self.assertRaises(ValueError):
            reader.inspect_bytes(NAME, bytes(reader.MAX_BYTES + 16))

    def test_clear_header_out_of_scope(self):
        with self.assertRaises(ValueError):
            reader.inspect_bytes(NAME, b"GVAS" + bytes(60))

    def test_wrong_name(self):
        with self.assertRaises(ValueError):
            reader.inspect_bytes("other.sav", sample())

    def test_all_four_no_selection_by_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for key in reader.SAVE_NAMES:
                (folder / key).write_bytes(sample())
            result = reader.read(folder)
            self.assertEqual(len(result["diagnostics"]), 4)
            self.assertFalse(result["progress"])
            (folder / NAME).write_bytes(b"bad")
            self.assertFalse(reader.read(folder)["diagnostics"])

    def test_fuzz_aligned_never_claims_validity(self):
        rng = random.Random(58)
        for n in range(2, 100):
            result = reader.inspect_bytes(NAME, rng.randbytes(16 * n))
            self.assertFalse(result["serialization_verified"])
            self.assertEqual(result["blocks"], n)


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
