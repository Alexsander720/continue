"""Synthetic safety/format tests; none are proof of TEKKEN 8 gameplay values."""
from pathlib import Path
import hashlib
import os
import stat
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import reader
import tables


def pak_footer(*, flag=0, version=11, offset=10, size=20):
    data = bytearray(221)
    data[16] = flag
    struct.pack_into("<IIqq", data, 17, tables.MAGIC, version, offset, size)
    data[61:66] = b"Oodle"  # null-terminator already at data[66] from zero-init
    return bytes(data)


def utoc_header(flags=9):
    data = bytearray(144)
    data[:16] = b"-==--==--==--==-"
    data[16] = 5
    struct.pack_into("<I", data, 20, 144)
    data[80] = flags
    return bytes(data)


class TrackingStream:
    def __init__(self, stream, requests):
        self.stream, self.requests = stream, requests

    def __enter__(self):
        self.stream.__enter__()
        return self

    def __exit__(self, *args):
        return self.stream.__exit__(*args)

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def read(self, size):
        self.requests.append(size)
        return self.stream.read(size)


def changed_stat(info, **changes):
    values = {key: getattr(info, key)
              for key in ("st_mode", "st_dev", "st_ino", "st_size", "st_mtime_ns")}
    values.update(changes)
    return SimpleNamespace(**values)


class InspectionTests(unittest.TestCase):
    def test_explicit_blocked_status(self):
        with patch.object(reader, "save_directories", return_value=[]):
            self.assertEqual(reader.read().get("status"), "blocked")

    def test_gvas_container_hint(self):
        got = reader.inspect_bytes(b"GVAS" + bytes(64))
        self.assertEqual(got["container_hint"], "GVAS")
        self.assertFalse(got["serialization_verified"])

    def test_non_gvas_container_hint(self):
        for data in (b"\x00" * 64, b"KPKA" + bytes(60), bytes(range(256))):
            with self.subTest(data=data[:4]):
                self.assertEqual(reader.inspect_bytes(data)["container_hint"], "unknown")

    def test_gvas_does_not_claim_tekken_semantics(self):
        got = reader.inspect_bytes(reader.GVAS_MAGIC + bytes(64))
        self.assertFalse(got["serialization_verified"])
        self.assertNotIn("chapter", got)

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
        self.save = self.root / "ProfileSaveData.sav"
        self.save.write_bytes(reader.GVAS_MAGIC + bytes(60))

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
        self.assertEqual(result[:4], reader.GVAS_MAGIC)
        self.assertEqual(self.save.stat().st_mtime_ns, before.st_mtime_ns)

    def test_explicit_file_blank_with_diagnostic(self):
        got = reader.read(self.save)
        self.assert_blank(got)
        self.assertEqual(got["diagnostics"]["byte_count"], 64)
        self.assertEqual(got["diagnostics"]["container_hint"], "GVAS")

    def test_explicit_directory_blank_with_diagnostic(self):
        got = reader.read(self.root)
        self.assert_blank(got)
        self.assertEqual(got["diagnostics"]["container_hint"], "GVAS")

    def test_missing_file_safe(self):
        self.assert_blank(reader.read(self.root / "missing.sav"))

    def test_invalid_path_type_safe(self):
        self.assert_blank(reader.read(999))

    def test_empty_save_not_returned(self):
        empty = self.root / "empty.sav"
        empty.write_bytes(b"")
        self.assertEqual(reader.candidate_files(self.root), [self.save])

    def test_arbitrary_payloads_safe(self):
        for data in (b"\xff" * 30, b"\x00" * 16, bytes(range(256))):
            self.save.write_bytes(data)
            self.assert_blank(reader.read(self.save))

    def test_oversized_save_rejected_before_open(self):
        with patch.object(reader, "MAX_BYTES", 3):
            self.assertEqual(reader.read(self.save)["diagnostics"], {})
            with self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)

    def test_exact_size_limit_allowed(self):
        with patch.object(reader, "MAX_BYTES", 64):
            self.assertEqual(reader.snapshot_bytes(self.save)[:4], reader.GVAS_MAGIC)

    def test_scan_accepts_sav_and_bak(self):
        bak = self.root / "ProfileSaveData.sav.bak"
        bak.write_bytes(b"x" * 10)
        candidates = {p.name for p in reader.candidate_files(self.root)}
        self.assertIn("ProfileSaveData.sav", candidates)
        self.assertIn("ProfileSaveData.sav.bak", candidates)

    def test_scan_ignores_other_extensions(self):
        (self.root / "ignore.pak").write_bytes(b"x")
        (self.root / "ignore.txt").write_bytes(b"x")
        candidates = {p.name for p in reader.candidate_files(self.root)}
        self.assertNotIn("ignore.pak", candidates)
        self.assertNotIn("ignore.txt", candidates)

    def test_scan_entry_limit(self):
        with patch.object(reader, "MAX_FILES", 0), self.assertRaises(ValueError):
            reader.candidate_files(self.root)

    def test_directory_newest_selection(self):
        older = self.root / "OldSave.sav"
        older.write_bytes(b"old_data!")
        os.utime(older, ns=(1_000_000_000, 1_000_000_000))
        got = reader.read(self.root)
        expected = hashlib.sha256(reader.GVAS_MAGIC + bytes(60)).hexdigest()
        self.assertEqual(got["diagnostics"]["sha256"], expected)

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
            reader.checked_path(self.root / "sub/../ProfileSaveData.sav")

    def test_hardlink_excluded_from_discovery_and_snapshot(self):
        info = self.save.stat()
        linked = changed_stat(info, st_nlink=2)
        original = Path.lstat
        with patch.object(Path, "lstat", lambda p: linked if p == self.save else original(p)), \
                patch.object(Path, "open") as opened:
            self.assertEqual(reader.candidate_files(self.root), [])
            with self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)
            opened.assert_not_called()
        for observations in ([linked], [info, linked]):
            with patch.object(reader.os, "fstat", side_effect=observations), self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)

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
        link = self.root / "linked.sav"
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

    def test_localappdata_env_produces_candidate_path(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}):
            dirs = reader.save_directories()
        expected = self.root / "Polaris/Saved/SaveGames"
        self.assertIn(expected, dirs)

    def test_explicit_override_is_first(self):
        with patch.dict(os.environ, {"CONTINUE_TEKKEN8_SAVES": str(self.root),
                                     "LOCALAPPDATA": str(self.root)}):
            dirs = reader.save_directories()
        self.assertEqual(dirs[0], self.root)

    def test_default_discovery_isolated(self):
        (self.root / "ProfileSaveData.sav").write_bytes(reader.GVAS_MAGIC + bytes(10))
        with patch.object(reader, "save_directories", return_value=[self.root]):
            got = reader.read()
        self.assertEqual(got["diagnostics"]["container_hint"], "GVAS")

    def test_missing_directory_safe(self):
        with patch.object(reader, "save_directories",
                          return_value=[self.root / "nonexistent"]):
            card = reader.read()
        self.assertEqual(card["diagnostics"], {})


class PackageTests(unittest.TestCase):
    def test_observed_pak_footer_golden(self):
        got = tables.parse_footer(pak_footer(), 251)
        self.assertEqual(got["pak_version"], 11)
        self.assertFalse(got["encrypted_index"])
        self.assertEqual(got["index_offset"], 10)
        self.assertEqual(got["index_size"], 20)
        self.assertEqual(got["footer_offset"], 30)
        self.assertEqual(got["compression_methods"], ["Oodle"])

    def test_encrypted_pak_flag(self):
        self.assertTrue(tables.parse_footer(pak_footer(flag=1), 251)["encrypted_index"])

    def test_every_truncated_footer_rejected(self):
        for length in range(221):
            with self.subTest(length=length), self.assertRaises(ValueError):
                tables.parse_footer(pak_footer()[:length], 251)

    def test_wrong_pak_magic_rejected(self):
        data = bytearray(pak_footer())
        data[17] ^= 1
        with self.assertRaises(ValueError):
            tables.parse_footer(bytes(data), 251)

    def test_unsupported_pak_versions_rejected(self):
        for version in (0, 10, 12, 0xFFFFFFFF):
            with self.subTest(version=version), self.assertRaises(ValueError):
                tables.parse_footer(pak_footer(version=version), 251)

    def test_invalid_encryption_flag(self):
        with self.assertRaises(ValueError):
            tables.parse_footer(pak_footer(flag=2), 251)

    def test_negative_and_out_of_file_pak_indexes(self):
        for offset, size in ((-1, 20), (10, -1), (10, 0), (20, 20)):
            with self.subTest(offset=offset, size=size), self.assertRaises(ValueError):
                tables.parse_footer(pak_footer(offset=offset, size=size), 251)

    def test_pak_index_size_cap(self):
        with patch.object(tables, "MAX_INDEX_BYTES", 19), self.assertRaises(ValueError):
            tables.parse_footer(pak_footer(), 251)

    def test_invalid_compression_field(self):
        data = bytearray(pak_footer())
        data[61:93] = b"x" * 32
        with self.assertRaises(ValueError):
            tables.parse_footer(bytes(data), 251)

    def test_generator_stops_at_pak_encryption(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "test.pak"
            package.write_bytes(bytes(30) + pak_footer(flag=1))
            with self.assertRaisesRegex(ValueError, "encrypted"):
                tables.generate(package)
            self.assertEqual(list(Path(temporary).iterdir()), [package])

    def test_unencrypted_pak_still_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "test.pak"
            package.write_bytes(bytes(30) + pak_footer(flag=0))
            with self.assertRaisesRegex(ValueError, "not been verified"):
                tables.generate(package)

    def test_package_identity_revalidated_before_read(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "test.pak"
            package.write_bytes(bytes(30) + pak_footer())
            info = package.stat()
            for change in ({"st_ino": info.st_ino + 1}, {"st_size": 252},
                           {"st_mtime_ns": info.st_mtime_ns + 1}, {"st_mode": stat.S_IFDIR}):
                with self.subTest(change=change):
                    with patch.object(tables.os, "fstat",
                                      return_value=changed_stat(info, **change)):
                        with self.assertRaisesRegex(ValueError, "before inspection"):
                            tables.inspect_package(package)

    def test_short_package_safe(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "bad.pak"
            package.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                tables.inspect_package(package)


class IoStoreTests(unittest.TestCase):
    def test_observed_utoc_v5_golden(self):
        got = tables.parse_utoc(utoc_header(), 144)
        self.assertEqual(got["toc_version"], 5)
        self.assertEqual(got["container_flags"], 9)
        self.assertFalse(got["encrypted"])

    def test_encryption_bit_v5(self):
        self.assertTrue(tables.parse_utoc(utoc_header(11), 144)["encrypted"])

    def test_truncated_utoc_header_rejected(self):
        for length in range(144):
            with self.subTest(length=length), self.assertRaises(ValueError):
                tables.parse_utoc(utoc_header()[:length], 144)

    def test_wrong_magic_and_version_rejected(self):
        for at in (0, 16, 20, 80):
            data = bytearray(utoc_header())
            data[at] = 255
            with self.subTest(at=at), self.assertRaises(ValueError):
                tables.parse_utoc(bytes(data), 144)

    def test_v6_not_accepted_as_v5(self):
        data = bytearray(utoc_header())
        data[16] = 6
        with self.assertRaises(ValueError):
            tables.parse_utoc(bytes(data), 144)

    def test_inspect_utoc_reads_header_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "sample.utoc"
            package.write_bytes(utoc_header() + bytes(1000))
            self.assertEqual(tables.inspect_package(package)["container_flags"], 9)

    def test_encrypted_utoc_stops_generator(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "sample.utoc"
            package.write_bytes(utoc_header(11))
            with self.assertRaisesRegex(ValueError, "encrypted"):
                tables.generate(package)


class LocalLayoutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.account = self.root / "7"
        self.account.mkdir()

    def test_all_observed_families(self):
        for name, family in (("global1", "global"), ("avatar_customize_save_data1", "avatar_customize_save_data"),
                             ("customize_save_data_2_3", "customize_save_data"),
                             ("ghost_1_2", "ghost"), ("replay_game_no3", "replay_game"),
                             ("replay_sys1", "replay_sys"), ("storage1", "storage")):
            path = self.account / (name + ".sav")
            path.write_bytes(b"opaque")
            self.assertEqual(reader.save_family(path), family)
        self.assertEqual(set(reader.candidate_files(self.root)), set(self.account.iterdir()))

    def test_windows_real_folder(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}, clear=True), \
                patch.object(reader, "proton_user", return_value=[]):
            self.assertEqual(reader.save_directories()[0], self.root / "TEKKEN 8/Saved/SaveGames")

    def test_both_proton_roots(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(reader, "proton_user", return_value=[self.root]) as helper:
            self.assertEqual(reader.save_directories(), [
                self.root / "AppData/Local" / folder / "Saved/SaveGames"
                for folder in ("TEKKEN 8", "Polaris")])
            helper.assert_called_once_with(1778820)

    def test_global_precedes_newer_replay(self):
        save = self.account / "global1.sav"
        save.write_bytes(bytes(range(256)) * 32)
        os.utime(save, (5, 5))
        (self.account / "replay_game_no1.sav").write_bytes(b"GVAS")
        with patch.object(reader, "save_directories", return_value=[self.root]):
            card = reader.read()
        self.assertEqual(card["diagnostics"]["family"], "global")
        self.assertEqual(card["diagnostics"]["container_hint"], "opaque_aligned")
        self.assertNotIn(str(self.root), str(card))
        self.assertFalse(card["facts"])

    def test_depth_limit(self):
        for folder in (self.account / "1", self.root / "backup"):
            folder.mkdir()
            (folder / "global1.sav").write_bytes(b"x")
        self.assertFalse(reader.candidate_files(self.root))

    def test_account_budget_shared(self):
        (self.account / "global1.sav").write_bytes(b"x")
        with patch.object(reader, "MAX_FILES", 1), self.assertRaises(ValueError):
            reader.candidate_files(self.root)

    def test_account_junction_ignored(self):
        (self.account / "global1.sav").write_bytes(b"x")
        original = Path.lstat
        info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
        with patch.object(Path, "lstat", lambda p: info if p == self.account else original(p)):
            self.assertFalse(reader.candidate_files(self.root))

    def test_opaque_hint_never_proves_encryption(self):
        got = reader.inspect_bytes(bytes(range(256)) * 16)
        self.assertTrue(got["aligned_16"])
        self.assertEqual(got["container_hint"], "opaque_aligned")
        self.assertFalse(got["encryption_verified"])
        self.assertFalse(got["serialization_verified"])

    def test_alignment_alone_insufficient(self):
        for raw in (bytes(4096), bytes(range(256)) * 15, bytes(range(256)) * 16 + b"x"):
            self.assertEqual(reader.inspect_bytes(raw)["container_hint"], "unknown")

    def test_known_magic_precedes_entropy(self):
        data = bytes(range(256)) * 32
        for header, label in ((b"GVAS", "GVAS"), (b"\x78\x9c", "zlib"),
                              (b"\x1f\x8b", "gzip"), (b"\x28\xb5\x2f\xfd", "zstd"),
                              (b"\x04\x22\x4d\x18", "lz4")):
            self.assertEqual(reader.inspect_bytes(header + data[len(header):])["container_hint"], label)


if __name__ == "__main__":
    unittest.main()
