"""Artificial safety fixtures; none of these tests is gameplay proof."""
import contextlib
import io
import os
from pathlib import Path
import random
import stat
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import zlib

import reader
import tables


def directory_payload(name=b"fixture.landb", content=b"artificial"):
    names = name + b"\0"
    return (b"4ATT" + struct.pack("<II", len(names), 1)
            + struct.pack("<QQIIHH", 123, 0, len(content), 0, 0, 0)
            + names + content)


def plain_archive(payload):
    return b"NCTT" + struct.pack("<Q", len(payload)) + payload


def compressed_archive(payload, trailing=b""):
    payload = payload.ljust(65536, b"\0")
    compressor = zlib.compressobj(wbits=-15)
    block = compressor.compress(payload) + compressor.flush() + trailing
    return b"ZCTT" + struct.pack("<IIQQ", 65536, 1, 28, 28 + len(block)) + block


def changed(info, **updates):
    fields = {name: getattr(info, name) for name in
              ("st_dev", "st_ino", "st_size", "st_mtime_ns")}
    fields.update(updates)
    return SimpleNamespace(**fields)


class ReaderSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="wolf-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "slot.save"
        self.source.write_bytes(b"6VSM" + b"\0" * 20)

    def assert_hidden(self, card):
        for field in ("place", "chapter", "objective"):
            self.assertIsNone(card[field])
        for field in ("progress", "fact_sources"):
            self.assertEqual(card[field], {})
        for field in ("facts", "proven", "unproven"):
            self.assertEqual(card[field], [])
        self.assertEqual(card["status"], "blocked")

    def test_missing_stages_has_empty_contract(self):
        with mock.patch.object(reader, "candidate_directories", return_value=[]), mock.patch.dict(os.environ, {}, clear=True):
            card = reader.read()
        self.assert_hidden(card)
        self.assertEqual(card["reason"], "missing_sequential_save_stages")

    def test_explicit_file_has_only_diagnostics(self):
        card = reader.read(self.source)
        self.assert_hidden(card)
        self.assertEqual(card["diagnostics"]["prefix_hex"], "3656534d")
        self.assertEqual(card["diagnostics"]["size_bytes"], 24)

    def test_empty_file_is_not_a_save_fact(self):
        self.source.write_bytes(b"")
        card = reader.read(self.source)
        self.assert_hidden(card)
        self.assertEqual(card["diagnostics"]["entropy_first_200k"], 0)

    def test_every_short_prefix_is_safe(self):
        for length in range(25):
            with self.subTest(length=length):
                self.source.write_bytes(bytes(range(length)))
                self.assert_hidden(reader.read(self.source))

    def test_all_encrypted_markers_fail_closed(self):
        for marker in (b"\x1bLEn", b"ECTT", b"eCTT"):
            with self.subTest(marker=marker):
                self.source.write_bytes(marker + b"opaque")
                card = reader.read(self.source)
                self.assert_hidden(card)
                self.assertEqual(card["reason"], "blocked_encrypted")

    def test_high_entropy_is_not_claimed_as_encryption(self):
        self.source.write_bytes(bytes(range(256)) * 4)
        card = reader.read(self.source)
        self.assertEqual(card["diagnostics"]["entropy_first_200k"], 8)
        self.assertEqual(card["reason"], "blocked_unverified_save_format")
        self.assert_hidden(card)

    def test_missing_path_fails_without_exception(self):
        card = reader.read(self.root / "missing.save")
        self.assert_hidden(card)
        self.assertEqual(card["reason"], "unreadable_or_unsafe_input")

    def test_invalid_path_type_fails_without_exception(self):
        self.assert_hidden(reader.read(123))

    def test_nul_path_fails_without_exception(self):
        self.assert_hidden(reader.read("bad\0path"))

    def test_permission_failure_fails_without_exception(self):
        with mock.patch.object(reader, "_input", side_effect=PermissionError):
            card = reader.read(self.source)
        self.assertEqual(card["reason"], "unreadable_or_unsafe_input")

    def test_exact_file_bound_accepted(self):
        with mock.patch.object(reader, "MAX_BYTES", 24):
            self.assertIn("diagnostics", reader.read(self.source))

    def test_oversize_rejected_before_copy(self):
        with mock.patch.object(reader, "MAX_BYTES", 23), mock.patch.object(reader.tempfile, "TemporaryDirectory") as copied:
            card = reader.read(self.source)
        copied.assert_not_called()
        self.assertNotIn("diagnostics", card)

    def test_bounded_read_exact_limit(self):
        with mock.patch.object(reader, "MAX_BYTES", 24):
            self.assertEqual(reader.read_bounded(self.source), b"6VSM" + b"\0" * 20)

    def test_bounded_read_rejects_oversize(self):
        with mock.patch.object(reader, "MAX_BYTES", 23):
            with self.assertRaises(ValueError):
                reader.read_bounded(self.source)

    def test_directory_cannot_be_read_as_regular_bytes(self):
        with self.assertRaises(ValueError):
            reader.read_bounded(self.root)

    def test_original_content_and_mtime_preserved(self):
        before = self.source.stat()
        original = self.source.read_bytes()
        reader.read(self.source)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(self.source.stat().st_mtime_ns, before.st_mtime_ns)

    def test_inspection_uses_temporary_copy(self):
        real_read = reader.read_bounded
        seen = []
        def inspect(path):
            seen.append(Path(path))
            self.assertNotEqual(Path(path), self.source)
            self.assertEqual(Path(path).read_bytes(), self.source.read_bytes())
            return real_read(path)
        with mock.patch.object(reader, "read_bounded", side_effect=inspect):
            reader.read(self.source)
        self.assertEqual(len(seen), 1)
        self.assertFalse(seen[0].exists())

    def test_mutation_during_copy_is_rejected(self):
        info = self.source.stat()
        # The two source probes must not replace os.fstat during POSIX cleanup.
        probes = mock.Mock(side_effect=[info, changed(info, st_size=25)])
        with mock.patch.object(reader, "os", SimpleNamespace(**{**vars(os), "fstat": probes})):
            card = reader.read(self.source)
        self.assertNotIn("diagnostics", card)

    def test_replacement_before_copy_is_rejected(self):
        info = self.source.stat()
        with mock.patch.object(reader.os, "fstat", return_value=changed(info, st_ino=info.st_ino + 1)):
            card = reader.read(self.source)
        self.assertNotIn("diagnostics", card)

    def test_mutation_during_read_is_rejected(self):
        info = self.source.stat()
        with mock.patch.object(reader.os, "fstat", side_effect=[info, changed(info, st_mtime_ns=info.st_mtime_ns + 1)]):
            with self.assertRaises(ValueError):
                reader.read_bounded(self.source)

    def test_lexical_parent_components_are_rejected(self):
        for path in (self.root / "child" / ".." / "slot.save", "child/../slot.save", r"child\..\slot.save"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                reader.guarded_path(path)

    def test_ancestor_reparse_point_is_rejected(self):
        real_lstat = Path.lstat
        def lstat(path):
            info = real_lstat(path)
            if path == self.root:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            return info
        with mock.patch.object(Path, "lstat", lstat):
            self.assertEqual(reader.read(self.source)["reason"], "unreadable_or_unsafe_input")

    def test_final_symlink_is_rejected_without_following(self):
        real_lstat = Path.lstat
        def lstat(path):
            if path == self.source:
                return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)
            return real_lstat(path)
        with mock.patch.object(Path, "lstat", lstat):
            with self.assertRaises(ValueError):
                reader.read_bounded(self.source)

    def test_environment_override(self):
        with mock.patch.dict(os.environ, {reader.SAVE_ENV: str(self.source)}):
            card = reader.read()
        self.assertIn("diagnostics", card)

    def test_explicit_path_precedes_environment(self):
        with mock.patch.dict(os.environ, {reader.SAVE_ENV: str(self.root / "missing")}):
            self.assertIn("diagnostics", reader.read(self.source))

    def test_directory_selection_is_shallow_and_extension_filtered(self):
        (self.root / "ignored.txt").write_bytes(b"ECTT")
        nested = self.root / "nested"
        nested.mkdir()
        (nested / "newest.save").write_bytes(b"ECTT")
        self.assertEqual(reader._input(self.root), self.source)

    def test_newest_candidate_selected_by_timestamp_only(self):
        other = self.root / "other.prop"
        other.write_bytes(b"ECTT")
        os.utime(self.source, ns=(1, 1))
        os.utime(other, ns=(2, 2))
        self.assertEqual(reader._input(self.root), other)

    def test_windows_redirected_documents_helper(self):
        redirected = self.root / "redirected"
        candidate = redirected / "Telltale Games" / "The Wolf Among Us Remastered"
        candidate.mkdir(parents=True)
        helpers = SimpleNamespace(documents_dirs=lambda: [redirected], proton_user=lambda app: [], steam_libraries=lambda: [])
        with mock.patch.object(reader, "_common", return_value=helpers):
            self.assertIn(candidate, list(reader.candidate_directories()))

    def test_proton_library_discovery_uses_remastered_appid(self):
        library = self.root / "library"
        prefix = library / "steamapps" / "compatdata" / "3884860" / "pfx" / "drive_c" / "users" / "steamuser"
        candidate = prefix / "Documents" / "Telltale Games" / "ReFables"
        candidate.mkdir(parents=True)
        proton = mock.Mock(return_value=[])
        helpers = SimpleNamespace(documents_dirs=lambda: [], proton_user=proton, steam_libraries=lambda: [library])
        with mock.patch.object(reader, "_common", return_value=helpers):
            self.assertIn(candidate, list(reader.candidate_directories()))
        proton.assert_called_once_with(3884860)

    def test_no_common_package_still_allows_explicit_input(self):
        with mock.patch.object(reader, "_common", side_effect=AssertionError):
            self.assertIn("diagnostics", reader.read(self.source))

    def test_entropy_sample_is_capped(self):
        self.assertEqual(reader.entropy(b"a" * 204800 + bytes(range(256))), 0)


class ArchiveSafetyTests(unittest.TestCase):
    def setUp(self):
        self.payload = directory_payload()

    def test_plain_wrapper_and_independent_entry_range(self):
        payload = tables.unpack_archive(plain_archive(self.payload))
        entries = tables.archive_entries(payload)
        self.assertEqual(entries, {"fixture.landb": {"hash": 123, "offset": 54, "size": 10, "record_offset": 12}})
        self.assertEqual(payload[54:64], b"artificial")

    def test_compressed_wrapper_uses_raw_deflate(self):
        decoded = tables.unpack_archive(compressed_archive(self.payload))
        self.assertEqual(len(decoded), 65536)
        self.assertEqual(decoded[:len(self.payload)], self.payload)
        self.assertEqual(set(tables.archive_entries(decoded)), {"fixture.landb"})

    def test_encrypted_wrappers_are_rejected(self):
        for marker in (b"ECTT", b"eCTT"):
            with self.subTest(marker=marker), self.assertRaises(tables.Blocked):
                tables.unpack_archive(marker + b"\0" * 20)

    def test_unknown_wrapper_rejected(self):
        with self.assertRaises(ValueError):
            tables.unpack_archive(b"WHAT" + b"\0" * 30)

    def test_wrong_plain_length_rejected(self):
        with self.assertRaises(ValueError):
            tables.unpack_archive(b"NCTT" + struct.pack("<Q", 999) + self.payload)

    def test_truncated_wrappers_never_leak_struct_error(self):
        for original in (plain_archive(self.payload), compressed_archive(self.payload)):
            for size in range(len(original)):
                with self.subTest(size=size), self.assertRaises((ValueError, zlib.error)):
                    tables.unpack_archive(original[:size])

    def test_all_directory_truncations_rejected(self):
        for size in range(len(self.payload)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                tables.archive_entries(self.payload[:size])

    def test_decompression_bomb_rejected(self):
        bomb = compressed_archive(b"a" * 65537)
        with self.assertRaises(ValueError):
            tables.unpack_archive(bomb)

    def test_decompressed_total_bound_checked_before_inflate(self):
        header = b"ZCTT" + struct.pack("<II", 65536, 1025)
        with self.assertRaisesRegex(ValueError, "decompressed_size_limit"):
            tables.unpack_archive(header)

    def test_compressed_trailing_data_rejected(self):
        with self.assertRaises(ValueError):
            tables.unpack_archive(compressed_archive(self.payload, trailing=b"extra"))

    def test_nonstandard_chunk_size_rejected(self):
        data = bytearray(compressed_archive(self.payload))
        struct.pack_into("<I", data, 4, 65535)
        with self.assertRaises(ValueError):
            tables.unpack_archive(bytes(data))

    def test_chunk_offsets_cannot_escape_input(self):
        for start, end in ((0, 80), (28, 1), (28, 2**63)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                tables.unpack_archive(b"ZCTT" + struct.pack("<IIQQ", 65536, 1, start, end) + b"x" * 52)

    def test_chunk_inflate_is_bounded_by_declared_size(self):
        with mock.patch.object(tables, "MAX_BYTES", 65535):
            with self.assertRaises(ValueError):
                tables.unpack_archive(compressed_archive(self.payload))

    def test_unterminated_name_rejected(self):
        data = bytearray(self.payload)
        data[53] = 65
        with self.assertRaises(ValueError):
            tables.archive_entries(data)

    def test_name_page_outside_table_rejected(self):
        data = bytearray(self.payload)
        struct.pack_into("<H", data, 36, 1)
        with self.assertRaises(ValueError):
            tables.archive_entries(data)

    def test_member_offset_cannot_escape_payload(self):
        data = bytearray(self.payload)
        struct.pack_into("<Q", data, 20, 2**63)
        with self.assertRaises(ValueError):
            tables.archive_entries(data)

    def test_member_size_cannot_escape_payload(self):
        data = bytearray(self.payload)
        struct.pack_into("<I", data, 28, 2**32 - 1)
        with self.assertRaises(ValueError):
            tables.archive_entries(data)

    def test_reserved_field_rejected(self):
        data = bytearray(self.payload)
        struct.pack_into("<I", data, 32, 1)
        with self.assertRaises(ValueError):
            tables.archive_entries(data)

    def test_invalid_utf8_is_rejected(self):
        with self.assertRaises(ValueError):
            tables.archive_entries(directory_payload(name=b"\xff"))

    def test_oversize_input_rejected(self):
        with mock.patch.object(tables, "MAX_BYTES", 12):
            with self.assertRaises(ValueError):
                tables.unpack_archive(plain_archive(self.payload))

    def test_random_bytes_do_not_escape_expected_errors(self):
        rng = random.Random(3884860)
        for _ in range(100):
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(100)))
            for parse in (tables.unpack_archive, tables.archive_entries):
                with self.assertRaises((ValueError, zlib.error)):
                    parse(data)

    def test_generator_stays_blocked_and_creates_no_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archives = root / "Archives"
            archives.mkdir()
            (archives / "Fables_pc_Menu_ar_data.ttarch2").write_bytes(plain_archive(self.payload))
            output = root / "data" / "wolf_among_us.en.json"
            with self.assertRaisesRegex(tables.Blocked, "encrypted_control_scripts"):
                tables.generate(root, output=output)
            self.assertFalse(output.exists())
            self.assertFalse(output.parent.exists())

    def test_generator_unknown_language_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported_language"):
            tables.generate("irrelevant", language="xx")

    def test_cli_corrupt_input_is_concise_blocker(self):
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch("sys.argv", ["tables.py", temp]), contextlib.redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as raised:
                    tables.main()
            self.assertEqual(raised.exception.code, 2)
            self.assertIn("blocked:", stderr.getvalue())
            self.assertNotIn("Traceback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
