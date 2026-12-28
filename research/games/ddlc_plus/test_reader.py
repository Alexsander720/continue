"""Synthetic format/safety tests only; these are not playthrough proof."""
import gzip
import hashlib
import os
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import reader
import tables

# MS-NRBF stream header followed by MessageEnd. This intentionally proves only
# envelope recognition, not validity of a serialized game object graph.
ENVELOPE = bytes((0,)) + struct.pack("<iiii", 1, -1, 1, 0) + bytes((11,))


class ReaderTests(unittest.TestCase):
    def test_corrupt_newer_sibling_does_not_shadow_valid_older_envelope(self):
        for bad in (b"", b"invalid", gzip.compress(ENVELOPE)[:-5]):
            with self.subTest(prefix=bad[:10]):
                old = self.save(name="save_0.sav")
                new = self.save(bad, name="save_1.sav")
                os.utime(old, (10, 10))
                os.utime(new, (20, 20))
                self.assertEqual(reader.discover(self.root), old)
                card = reader.read(self.root)
                self.assertEqual(card["diagnostics"]["expanded_bytes"], 18)
                self.assert_hidden(card)
                self.assertEqual(reader.read(new)["reason"], "unsupported_or_corrupt_save")

    def test_standalone_import_finds_repository_helpers(self):
        result = subprocess.run([sys.executable, "-I", "-B", str(Path(reader.__file__).resolve())],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def save(self, raw=ENVELOPE, name="save_0.sav"):
        path = self.root / name
        path.write_bytes(raw)
        return path

    def assert_hidden(self, card):
        self.assertEqual(card["facts"], [])
        self.assertEqual(card["proven"], [])
        self.assertEqual(card["fact_sources"], {})
        for key in ("place", "chapter", "objective"):
            self.assertIsNone(card[key])
        self.assertEqual(card["status"], "blocked")
        self.assertNotIn("source_path", card)
        self.assertEqual(card["progress"], {})

    def test_missing_path_is_safe(self):
        card = reader.read(self.root / "missing")
        self.assert_hidden(card)
        self.assertEqual(card["reason"], "save_not_found")

    def test_empty_directory_is_safe(self):
        self.assert_hidden(reader.read(self.root))

    def test_empty_file_is_corrupt(self):
        card = reader.read(self.save(b""))
        self.assert_hidden(card)
        self.assertEqual(card["reason"], "unsupported_or_corrupt_save")

    def test_random_content_has_no_fields(self):
        card = reader.read(self.save(bytes(range(256))))
        self.assert_hidden(card)
        self.assertEqual(card["progress"], {})

    def test_plain_nrbf_envelope(self):
        card = reader.read(self.save())
        self.assert_hidden(card)
        self.assertEqual(card["diagnostics"][ "container"], "nrbf")
        self.assertEqual(card["diagnostics"][ "stored_bytes"], 18)
        self.assertEqual(card["diagnostics"][ "expanded_bytes"], 18)
        self.assertEqual(card["unproven"], [])

    def test_gzip_nrbf_envelope(self):
        raw = gzip.compress(ENVELOPE, mtime=0)
        card = reader.read(self.save(raw))
        self.assert_hidden(card)
        self.assertEqual(card["diagnostics"][ "container"], "gzip_nrbf")
        self.assertEqual(card["diagnostics"][ "stored_bytes"], len(raw))
        self.assertEqual(card["diagnostics"][ "expanded_bytes"], 18)

    def test_header_alone_is_rejected(self):
        with self.assertRaises(ValueError):
            reader.inspect_container(ENVELOPE[:17])

    def test_wrong_header_version_is_rejected(self):
        raw = bytearray(ENVELOPE)
        raw[9] = 2
        with self.assertRaises(ValueError):
            reader.inspect_container(bytes(raw))

    def test_nonpositive_root_is_rejected(self):
        for root in (0, -1):
            with self.subTest(root=root), self.assertRaises(ValueError):
                reader.inspect_container(bytes((0,)) + struct.pack("<iiii", root, -1, 1, 0) + bytes((11,)))

    def test_positive_root_identifier_can_vary(self):
        raw = bytes((0,)) + struct.pack("<iiii", 42, -1, 1, 0) + bytes((11,))
        self.assertEqual(reader.inspect_container(raw)["container"], "nrbf")

    def test_truncated_gzip_is_safe(self):
        card = reader.read(self.save(gzip.compress(ENVELOPE)[:-5]))
        self.assert_hidden(card)
        self.assertEqual(card["progress"], {})

    def test_corrupt_gzip_checksum_is_safe(self):
        raw = bytearray(gzip.compress(ENVELOPE))
        raw[-8] ^= 255
        self.assertEqual(reader.read(self.save(raw))["progress"], {})

    def test_corrupt_deflate_is_safe(self):
        raw = bytes.fromhex("1f8b08000000000000ff06ffffffffffffffffffff")
        self.assertEqual(reader.read(self.save(raw))["progress"], {})

    def test_gzip_non_nrbf_is_rejected(self):
        self.assertEqual(reader.read(self.save(gzip.compress(b"not a game save")))["progress"], {})

    def test_expansion_limit_is_enforced(self):
        raw = gzip.compress(ENVELOPE + b"x" * 500)
        with patch.object(reader, "MAX_BYTES", 100), self.assertRaises(ValueError):
            reader.unpack_container(raw)

    def test_concatenated_members_share_expansion_limit(self):
        raw = gzip.compress(ENVELOPE + b"x" * 80) + gzip.compress(b"x" * 80)
        with patch.object(reader, "MAX_BYTES", 100), self.assertRaises(ValueError):
            reader.unpack_container(raw)

    def test_exact_expansion_limit_is_allowed(self):
        raw = gzip.compress(ENVELOPE + b"x" * 82)
        with patch.object(reader, "MAX_BYTES", 100):
            self.assertEqual(len(reader.unpack_container(raw)[1]), 100)

    def test_stored_limit_before_decompression(self):
        with patch.object(reader, "MAX_BYTES", 10), self.assertRaises(ValueError):
            reader.unpack_container(ENVELOPE)

    def test_oversized_file_is_not_read(self):
        path = self.save(b"x" * 100)
        with patch.object(reader, "MAX_BYTES", 50), patch.object(Path, "open") as read:
            with self.assertRaises(ValueError):
                reader.bounded_bytes(path)
            read.assert_not_called()

    def test_file_growth_is_checked_after_read(self):
        path = self.save()
        info = path.stat()
        grown = SimpleNamespace(st_dev=info.st_dev, st_ino=info.st_ino,
                                st_size=51, st_mtime_ns=info.st_mtime_ns,
                                st_mode=info.st_mode)
        with patch.object(reader, "MAX_BYTES", 50), patch.object(reader.os, "fstat", side_effect=[info, grown]):
            with self.assertRaises(ValueError):
                reader.bounded_bytes(path)

    def test_directory_cannot_be_read_as_file(self):
        with self.assertRaises(ValueError):
            reader.bounded_bytes(self.root)

    def test_parent_traversal_is_rejected(self):
        path = self.root / "child" / ".." / "save_0.sav"
        with self.assertRaises(OSError):
            reader.guarded_path(path)

    def test_ancestor_symlink_is_rejected(self):
        self.save()
        original = Path.lstat
        ancestor = self.root
        def mocked(path):
            if path == ancestor:
                return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)
            return original(path)
        with patch.object(Path, "lstat", mocked), self.assertRaises(OSError):
            reader.guarded_path(self.root / "save_0.sav")

    def test_ancestor_windows_junction_is_rejected(self):
        path = self.save()
        original = Path.lstat
        ancestor = self.root
        def mocked(item):
            if item == ancestor:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            return original(item)
        with patch.object(Path, "lstat", mocked), self.assertRaises(OSError):
            reader.guarded_path(path)

    def test_leaf_windows_reparse_point_is_rejected(self):
        path = self.save()
        original = Path.lstat
        def mocked(item):
            if item == path:
                return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
            return original(item)
        with patch.object(Path, "lstat", mocked), self.assertRaises(OSError):
            reader.bounded_bytes(path)

    def test_newest_recognized_save_is_selected(self):
        earlier = self.save(name="save_1.sav")
        later = self.save(name="save_persistent.sav")
        os.utime(earlier, (10, 10))
        os.utime(later, (20, 20))
        self.assertEqual(reader.discover(self.root), later)

    def test_unrelated_newer_file_is_ignored(self):
        path = self.save()
        unrelated = self.save(name="save_screenshot_0.png")
        os.utime(unrelated, (2000000000, 2000000000))
        self.assertEqual(reader.discover(self.root), path)

    def test_lifecycle_filename_is_supported(self):
        path = self.save(name="save_lifecycle.sav")
        self.assertEqual(reader.discover(self.root), path)

    def test_explicit_directory_environment(self):
        self.save()
        with patch.dict(os.environ, {"CONTINUE_DDLC_PLUS_SAVE_DIR": str(self.root)}, clear=True), patch.object(reader, "proton_user", return_value=[]), patch.object(reader, "deck_home", return_value=self.root / "unused"):
            self.assertEqual(reader.read()["diagnostics"][ "expanded_bytes"], 18)

    def test_windows_profile_candidate(self):
        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}, clear=True), patch.object(reader, "proton_user", return_value=[]), patch.object(reader, "deck_home", return_value=self.root):
            self.assertIn(self.root / "AppData/LocalLow" / reader.SAVE_SUBDIR, reader.candidate_directories())

    def test_proton_candidate_uses_appid_helper(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(reader, "proton_user", return_value=[self.root]) as helper, patch.object(reader, "deck_home", return_value=self.root):
            self.assertIn(self.root / "AppData/LocalLow" / reader.SAVE_SUBDIR, reader.candidate_directories())
            helper.assert_called_once_with(1388880)

    def test_snapshot_precedes_inspection_and_source_is_unchanged(self):
        path = self.save()
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        original = reader.inspect_container
        def inspect(raw):
            path.write_bytes(b"changed after snapshot")
            return original(raw)
        with patch.object(reader, "inspect_container", side_effect=inspect):
            self.assertEqual(reader.read(path)["diagnostics"][ "expanded_bytes"], 18)
        # The deliberate mutation above is test code, not a reader write.
        path.write_bytes(before[0])
        source = (path.read_bytes(), path.stat().st_mtime_ns)
        reader.read(path)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), source)

    def test_entropy_known_uniform_distribution(self):
        self.assertEqual(reader.entropy(bytes(range(256)) * 2), 8.0)
        self.assertEqual(reader.entropy(b"x" * 100), 0.0)
        self.assertEqual(reader.entropy(b""), 0.0)

    def test_entropy_only_uses_first_200_kib(self):
        self.assertEqual(reader.entropy(b"x" * 204800 + bytes(range(256))), 0.0)

    def test_no_progress_claim_from_embedded_counter_strings(self):
        card = reader.read(self.save(ENVELOPE + b"chapter=5; gallery=100; act=4"))
        self.assert_hidden(card)
        self.assertNotIn("chapter", card["progress"])
        self.assertNotIn("gallery", card["progress"])

    def test_valid_concatenated_members_are_bounded_together(self):
        raw = gzip.compress(ENVELOPE) + gzip.compress(b"opaque remainder")
        result = reader.inspect_container(raw)
        self.assertEqual(result["expanded_bytes"], 34)

    def test_excessive_empty_gzip_members_fail_closed(self):
        raw = gzip.compress(b"") * 129
        with self.assertRaises(ValueError):
            reader.unpack_container(raw)

    def test_file_replacement_is_checked_before_read(self):
        path = self.save()
        info = path.stat()
        changed = SimpleNamespace(st_dev=info.st_dev, st_ino=info.st_ino + 1,
                                  st_size=info.st_size, st_mtime_ns=info.st_mtime_ns,
                                  st_mode=info.st_mode)
        with patch.object(reader.os, "fstat", return_value=changed), self.assertRaises(ValueError):
            reader.bounded_bytes(path)

    def test_generator_identifies_source_without_transform(self):
        source = self.root / "Doki Doki Literature Club Plus_Data/StreamingAssets/AssetBundles/Windows/langen-us.cy"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"synthetic opaque bundle")
        result = tables.source_inventory(self.root)
        self.assertEqual(result["sha256"], hashlib.sha256(b"synthetic opaque bundle").hexdigest())
        self.assertEqual(result["size"], 23)
        self.assertEqual(result["status"], "blocked")

    def test_generator_blocked_does_not_write_output(self):
        with patch.object(tables, "source_inventory", return_value={}), self.assertRaises(tables.BlockedError):
            tables.generate(self.root, output=self.root / "forbidden.json")
        self.assertFalse((self.root / "forbidden.json").exists())

    def test_generator_missing_source_is_safe(self):
        with self.assertRaises(OSError):
            tables.source_inventory(self.root)

    def test_generator_invalid_language_is_rejected(self):
        with self.assertRaises(ValueError):
            tables.source_inventory(self.root, "../../outside")


if __name__ == "__main__":
    unittest.main()
