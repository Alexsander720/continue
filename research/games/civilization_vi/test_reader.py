"""Synthetic safety/format tests; none are proof of Civilization VI gameplay values."""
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

    def test_inspect_uniform_byte_entropy(self):
        self.assertEqual(reader.inspect_bytes(bytes(range(256)))["sample_entropy"], 8)

    def test_inspect_entropy_sample_bounded(self):
        got = reader.inspect_bytes(b"x" * 200_000 + bytes(range(256)))
        self.assertEqual(got["sample_byte_count"], 200_000)
        self.assertEqual(got["sample_entropy"], 0)

    def test_inspect_header_hex_returned(self):
        got = reader.inspect_bytes(b"\x01\x02\x03\x04\x05\x06\x07\x08")
        self.assertEqual(got["header_hex"], "0102030405060708")

    def test_inspect_short_file_header_hex(self):
        got = reader.inspect_bytes(b"\xab\xcd")
        self.assertEqual(got["header_hex"], "abcd")

    def test_inspect_serialization_never_true(self):
        for data in (b"", b"x" * 64, bytes(range(256))):
            with self.subTest(data=data[:8]):
                self.assertFalse(reader.inspect_bytes(data)["serialization_verified"])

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
        self.save = self.root / "AutoSave_0.Civ6Save"
        self.save.write_bytes(b"\x01\x02\x03\x04\x05\x06\x07\x08")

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
        self.assertEqual(result, b"\x01\x02\x03\x04\x05\x06\x07\x08")
        self.assertEqual(self.save.read_bytes(), b"\x01\x02\x03\x04\x05\x06\x07\x08")
        self.assertEqual(self.save.stat().st_mtime_ns, before.st_mtime_ns)

    def test_explicit_file_blank_with_diagnostic(self):
        got = reader.read(self.save)
        self.assert_blank(got)
        self.assertEqual(got["diagnostics"]["byte_count"], 8)
        self.assertEqual(got["diagnostics"]["header_hex"], "0102030405060708")

    def test_explicit_directory_blank_with_diagnostic(self):
        got = reader.read(self.root)
        self.assert_blank(got)
        self.assertEqual(got["diagnostics"]["byte_count"], 8)

    def test_missing_file_safe(self):
        self.assert_blank(reader.read(self.root / "missing.Civ6Save"))

    def test_invalid_path_type_safe(self):
        self.assert_blank(reader.read(123))

    def test_empty_save_not_returned(self):
        empty = self.root / "Empty.Civ6Save"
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
        with patch.object(reader, "MAX_BYTES", 8):
            self.assertEqual(reader.snapshot_bytes(self.save),
                             b"\x01\x02\x03\x04\x05\x06\x07\x08")

    def test_nonregular_path_rejected(self):
        with self.assertRaises(ValueError):
            reader.snapshot_bytes(self.root)

    def test_scan_ignores_non_civ6save(self):
        (self.root / "ignore.sav").write_bytes(b"x")
        (self.root / "ignore.txt").write_bytes(b"x")
        (self.root / "ignore.Civ6Save.bak").write_bytes(b"x")
        self.assertEqual(reader.candidate_files(self.root), [self.save])

    def test_scan_accepts_case_insensitive_extension(self):
        lower = self.root / "game.civ6save"
        lower.write_bytes(b"x" * 10)
        candidates = reader.candidate_files(self.root)
        self.assertIn(lower, candidates)

    def test_scan_entry_limit(self):
        with patch.object(reader, "MAX_FILES", 0), self.assertRaises(ValueError):
            reader.candidate_files(self.root)

    def test_directory_newest_selection(self):
        older = self.root / "OlderSave.Civ6Save"
        older.write_bytes(b"old_data_")
        os.utime(older, ns=(1_000_000_000, 1_000_000_000))
        got = reader.read(self.root)
        self.assertEqual(got["diagnostics"]["sha256"],
                         hashlib.sha256(b"\x01\x02\x03\x04\x05\x06\x07\x08").hexdigest())

    def test_source_changed_before_copy_rejected(self):
        info = self.save.stat()
        fake = SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev,
                               st_ino=info.st_ino + 1, st_size=info.st_size,
                               st_mtime_ns=info.st_mtime_ns)
        # Scope the fake to this reader; POSIX tempfile cleanup also uses os.fstat.
        with patch.object(reader, "os", SimpleNamespace(**{**vars(os), "fstat": lambda fd: fake})):
            with self.assertRaisesRegex(ValueError, "before copy"):
                reader.snapshot_bytes(self.save)

    def test_source_changed_during_copy_rejected(self):
        original = Path.open
        def grow(path, mode="r", *args, **kwargs):
            stream = original(path, mode, *args, **kwargs)
            if path == self.save and mode == "rb":
                class GrowStream:
                    def __enter__(self_):
                        stream.__enter__(); return self_
                    def __exit__(self_, *a):
                        return stream.__exit__(*a)
                    def __getattr__(self_, name):
                        return getattr(stream, name)
                    def read(self_, size):
                        block = stream.read(size)
                        with original(self.save, "ab") as f:
                            f.write(b"x")
                        return block
                return GrowStream()
            return stream
        with patch.object(Path, "open", grow):
            with self.assertRaisesRegex(ValueError, "during copy"):
                reader.snapshot_bytes(self.save)

    def test_parent_traversal_rejected(self):
        with self.assertRaises(ValueError):
            reader.checked_path(self.root / "sub/../AutoSave_0.Civ6Save")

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
        link = self.root / "linked.Civ6Save"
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

    def test_userprofile_env_produces_candidate_path(self):
        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            dirs = reader.save_directories()
        expected = self.root / "Documents/My Games/Sid Meier's Civilization VI/Saves"
        self.assertIn(expected, dirs)

    def test_explicit_override_is_first(self):
        with patch.dict(os.environ, {"CONTINUE_CIV6_SAVES": str(self.root),
                                     "USERPROFILE": str(self.root)}):
            dirs = reader.save_directories()
        self.assertEqual(dirs[0], self.root)

    def test_autosave_subdir_included(self):
        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            dirs = reader.save_directories()
        autosave = self.root / "Documents/My Games/Sid Meier's Civilization VI/Saves/Autosave"
        self.assertIn(autosave, dirs)

    def test_default_discovery_isolated(self):
        (self.root / "game.Civ6Save").write_bytes(b"x" * 10)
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

    def test_base_assets_text_found_still_blocked(self):
        base = self.root / "Base/Assets/Text"
        base.mkdir(parents=True)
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
