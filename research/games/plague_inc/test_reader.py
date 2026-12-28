"""Synthetic safety/format tests; none are proof of Plague Inc: Evolved gameplay values."""
from pathlib import Path
import hashlib
import os
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import reader
import tables


class InspectionTests(unittest.TestCase):
    def test_explicit_blocked_status(self):
        with patch.object(reader, "save_directories", return_value=[]):
            self.assertEqual(reader.read().get("status"), "blocked")

    def test_inspect_empty_bytes(self):
        got = reader.inspect_bytes(b"")
        self.assertEqual(got["byte_count"], 0)
        self.assertEqual(got["sample_entropy"], 0)
        self.assertFalse(got["serialization_verified"])

    def test_inspect_known_digest(self):
        self.assertEqual(
            reader.inspect_bytes(b"abc")["sha256"],
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_inspect_single_symbol_entropy(self):
        self.assertEqual(reader.inspect_bytes(b"x" * 100)["sample_entropy"], 0)

    def test_inspect_uniform_entropy(self):
        self.assertEqual(reader.inspect_bytes(bytes(range(256)))["sample_entropy"], 8)

    def test_inspect_entropy_sample_bounded(self):
        got = reader.inspect_bytes(b"x" * 200_000 + bytes(range(256)))
        self.assertEqual(got["sample_byte_count"], 200_000)
        self.assertEqual(got["sample_entropy"], 0)

    def test_inspect_header_hex_returned(self):
        got = reader.inspect_bytes(b"\x05\x03\x01\x02\x00\x00\x00\x03")
        self.assertEqual(got["header_hex"], "0503010200000003")

    def test_inspect_short_file_header_hex(self):
        got = reader.inspect_bytes(b"\x05\x03")
        self.assertEqual(got["header_hex"], "0503")

    def test_inspect_serialization_never_true(self):
        for data in (b"", bytes(range(256)), reader.SETTINGS_MAGIC + bytes(10)):
            with self.subTest(data=data[:8]):
                self.assertFalse(reader.inspect_bytes(data)["serialization_verified"])

    def test_settings_magic_detected(self):
        data = reader.SETTINGS_MAGIC + b"\x02\x00\x00\x00" + reader.SETTINGS_RECORD_PREFIX
        self.assertTrue(reader.inspect_bytes(data)["is_settings_format"])

    def test_non_settings_magic_not_detected(self):
        self.assertFalse(reader.inspect_bytes(b"\x00\x00\x00\x01\x02\x03")["is_settings_format"])

    def test_inspect_invalid_type_rejected(self):
        for value in (None, "abc", bytearray(b"x"), 42):
            with self.subTest(value=value), self.assertRaises(ValueError):
                reader.inspect_bytes(value)

    def test_inspect_size_limit(self):
        with patch.object(reader, "MAX_BYTES", 3), self.assertRaises(ValueError):
            reader.inspect_bytes(b"four")

    def test_no_progress_facts_or_proven_fields(self):
        with patch.object(reader, "save_directories", return_value=[]):
            card = reader.read()
        self.assertEqual(card["progress"], {})
        self.assertEqual(card["facts"], [])
        self.assertEqual(card["proven"], [])
        self.assertEqual(card["unproven"], [])
        self.assertIsNone(card["place"])
        self.assertIsNone(card["chapter"])
        self.assertIsNone(card["objective"])


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.save = self.root / "save_0.dat"
        self.save.write_bytes(reader.SETTINGS_MAGIC + b"\x00" * 20)

    def assert_blank(self, card):
        self.assertEqual(card["status"], "blocked")
        self.assertEqual(card["facts"], [])
        self.assertEqual(card["progress"], {})
        self.assertEqual(card["proven"], [])
        self.assertEqual(card["unproven"], [])
        for field in ("place", "chapter", "objective"):
            self.assertIsNone(card[field])

    def test_snapshot_preserves_source(self):
        before = self.save.stat()
        result = reader.snapshot_bytes(self.save)
        self.assertEqual(result[:3], reader.SETTINGS_MAGIC)
        self.assertEqual(self.save.stat().st_mtime_ns, before.st_mtime_ns)

    def test_explicit_file_blank_with_diagnostic(self):
        got = reader.read(self.save)
        self.assert_blank(got)
        self.assertEqual(got["diagnostics"]["byte_count"], 23)

    def test_explicit_directory_blank_with_diagnostic(self):
        got = reader.read(self.root)
        self.assert_blank(got)
        self.assertEqual(got["diagnostics"]["byte_count"], 23)

    def test_missing_file_safe(self):
        self.assert_blank(reader.read(self.root / "missing.dat"))

    def test_invalid_path_type_safe(self):
        self.assert_blank(reader.read(999))

    def test_empty_save_not_returned(self):
        empty = self.root / "empty.dat"
        empty.write_bytes(b"")
        self.assertEqual(reader.candidate_files(self.root), [self.save])

    def test_arbitrary_payloads_safe(self):
        for data in (b"\xff" * 30, b"\x00" * 16, bytes(range(256))):
            self.save.write_bytes(data)
            self.assert_blank(reader.read(self.save))

    def test_oversized_save_rejected_before_open(self):
        with patch.object(reader, "MAX_BYTES", 2):
            self.assertEqual(reader.read(self.save)["diagnostics"], {})
            with self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)

    def test_exact_size_limit_allowed(self):
        small = self.root / "small.dat"
        small.write_bytes(b"\x05\x03\x01")
        with patch.object(reader, "MAX_BYTES", 3):
            self.assertEqual(reader.snapshot_bytes(small), b"\x05\x03\x01")

    def test_nonregular_path_rejected(self):
        with self.assertRaises(ValueError):
            reader.snapshot_bytes(self.root)

    def test_scan_accepts_multiple_extensions(self):
        for name in ("a.sav", "b.bin", "c.save"):
            (self.root / name).write_bytes(b"x" * 5)
        candidates = {p.name for p in reader.candidate_files(self.root)}
        self.assertIn("a.sav", candidates)
        self.assertIn("b.bin", candidates)
        self.assertIn("c.save", candidates)

    def test_scan_ignores_irrelevant_extensions(self):
        (self.root / "ignore.log").write_bytes(b"x")
        (self.root / "ignore.txt").write_bytes(b"x")
        (self.root / "ignore.py").write_bytes(b"x")
        candidates = {p.name for p in reader.candidate_files(self.root)}
        self.assertNotIn("ignore.log", candidates)
        self.assertNotIn("ignore.txt", candidates)
        self.assertNotIn("ignore.py", candidates)

    def test_scan_entry_limit(self):
        with patch.object(reader, "MAX_FILES", 0), self.assertRaises(ValueError):
            reader.candidate_files(self.root)

    def test_directory_newest_selection(self):
        older = self.root / "old.dat"
        older.write_bytes(b"old_data!")
        os.utime(older, ns=(1_000_000_000, 1_000_000_000))
        got = reader.read(self.root)
        expected_sha = hashlib.sha256(reader.SETTINGS_MAGIC + b"\x00" * 20).hexdigest()
        self.assertEqual(got["diagnostics"]["sha256"], expected_sha)

    def test_source_changed_before_copy_rejected(self):
        info = self.save.stat()
        fake = SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev,
                               st_ino=info.st_ino + 1, st_size=info.st_size,
                               st_mtime_ns=info.st_mtime_ns)
        # Scope the fake to this reader; POSIX tempfile cleanup also uses os.fstat.
        with patch.object(reader, "os", SimpleNamespace(**{**vars(os), "fstat": lambda fd: fake})):
            with self.assertRaisesRegex(ValueError, "before copy"):
                reader.snapshot_bytes(self.save)

    def test_parent_traversal_rejected(self):
        with self.assertRaises(ValueError):
            reader.checked_path(self.root / "sub/../save_0.dat")

    def test_ancestor_symlink_rejected(self):
        original = Path.lstat
        def fake(path):
            info = original(path)
            if path == self.root:
                return SimpleNamespace(st_mode=stat.S_IFLNK)
            return info
        with patch.object(Path, "lstat", fake), self.assertRaises(ValueError):
            reader.snapshot_bytes(self.save)

    def test_ancestor_junction_rejected(self):
        original = Path.lstat
        def fake(path):
            info = original(path)
            if path == self.root:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            return info
        with patch.object(Path, "lstat", fake), self.assertRaises(ValueError):
            reader.snapshot_bytes(self.save)

    def test_real_symlink_rejected_when_supported(self):
        link = self.root / "linked.dat"
        try:
            link.symlink_to(self.save)
        except (OSError, NotImplementedError):
            self.skipTest("OS did not permit symlink creation")
        with self.assertRaises(ValueError):
            reader.snapshot_bytes(link)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_userprofile_env_produces_local_low_candidate(self):
        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            dirs = reader.save_directories()
        expected = self.root / "AppData/LocalLow/Ndemic Creations/Plague Inc Evolved"
        self.assertIn(expected, dirs)

    def test_explicit_override_is_first(self):
        with patch.dict(os.environ, {"CONTINUE_PLAGUE_INC_SAVES": str(self.root),
                                     "USERPROFILE": str(self.root)}):
            dirs = reader.save_directories()
        self.assertEqual(dirs[0], self.root)

    def test_default_discovery_isolated(self):
        (self.root / "save_1.dat").write_bytes(b"x" * 10)
        with patch.object(reader, "save_directories", return_value=[self.root]):
            got = reader.read()
        self.assertEqual(got["diagnostics"]["byte_count"], 10)

    def test_missing_directory_safe(self):
        with patch.object(reader, "save_directories",
                          return_value=[self.root / "nonexistent"]):
            card = reader.read()
        self.assertEqual(card["diagnostics"], {})


class TablesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_empty_install_blocked(self):
        result = tables.inspect_source(self.root)
        self.assertIn("absent", result)

    def test_data_folder_found_still_blocked(self):
        data_dir = self.root / "PlagueIncEvolved_Data"
        data_dir.mkdir()
        result = tables.inspect_source(self.root)
        self.assertIn("unverified", result)

    def test_missing_root_blocked(self):
        result = tables.inspect_source(self.root / "absent")
        self.assertIn("missing", result)

    def test_main_always_returns_1(self):
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tables.main([str(self.root)]), 1)
        self.assertFalse((self.root / "data").exists())


if __name__ == "__main__":
    unittest.main()
