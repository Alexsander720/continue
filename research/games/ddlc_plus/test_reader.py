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

    def test_hardlink_rejected_before_open_and_during_copy(self):
        path = self.save()
        info = path.stat()
        linked = SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino,
                                 st_size=info.st_size, st_mtime_ns=info.st_mtime_ns, st_nlink=2)
        original = Path.stat

        def mocked(item, **kwargs):
            return linked if item == path else original(item, **kwargs)

        with patch.object(Path, "stat", mocked), patch.object(Path, "open") as opened:
            with self.assertRaises(ValueError):
                reader.bounded_bytes(path)
            opened.assert_not_called()
        for observations in ([linked], [info, linked]):
            with patch.object(reader.os, "fstat", side_effect=observations), self.assertRaises(ValueError):
                reader.bounded_bytes(path)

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

    def test_truncated_version_cannot_shadow_complete_launcher(self):
        old = self.save(launcher(), name="save_launcher.sav")
        os.utime(old, (10, 10))
        version = boxed(1)
        for length in range(18, 35):
            with self.subTest(length=length):
                new = self.save(version[:length], name="save_persistent.sav")
                os.utime(new, (20, 20))
                self.assertEqual(reader.discover(self.root), old)
        self.assertEqual(reader.read(self.root)["diagnostics"]["schema"], "launcher")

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


def integer(value):
    return struct.pack("<i", value)


def text(value):
    raw = value.encode("utf-8")
    n = len(raw)
    prefix = bytearray()
    while n >= 128:
        prefix.append(128 | (n & 127))
        n >>= 7
    prefix.append(n)
    return bytes(prefix) + raw


def message(root):
    return ENVELOPE[:-1] + root + bytes([11])


def typed(name, fields, values, *, system=False, index=1):
    header = (bytes([4 if system else 5]) + integer(index) + text(name)
              + integer(len(fields)) + b"".join(text(key) for key, _, _ in fields)
              + bytes(k for _, k, _ in fields))
    for _, k, info in fields:
        if k in (0, 7):
            header += bytes([info])
        if k in (3, 4):
            header += text(info)
            if k == 4:
                header += integer(2)
    return header + (b"" if system else integer(2)) + values


def boxed(n):
    return message(typed("System.Int32", [("m_value", 0, 8)], integer(n), system=True))


def persistent(key="type", kind="System.String", extra=b""):
    name = "SimpleExpressionEngine.DataValue"
    dictionary = "System.Collections.Generic.Dictionary" + chr(96) + "2[[" + kind + ", T],[" + name + ", T]]"
    fields = [(key, 4, "SimpleExpressionEngine.DataType"), ("value", 3, dictionary)]
    library = bytes([12]) + integer(2) + text("Synthetic")
    root = typed(name, fields, bytes([10, 9]) + integer(3))
    child = typed(dictionary, [], b"", system=True, index=3)
    return boxed(1) + message(library + root + child + extra)


def launcher(entries='{"Entries":[]}', mails='{"Mails":[]}', suffix=bytes(8),
             app_count=13, final_app=13, unlock_key="Progress", array_kind=15):
    result = boxed(3) + boxed(app_count)
    long_value = message(typed("System.Int64", [("m_value", 0, 9)], bytes(8), system=True))
    string = message(bytes([6]) + integer(1) + text("private"))
    for app in [*range(1, 13), final_app]:
        result += message(typed("RenpyLauncher.LauncherAppId",
                                [("value__", 0, 8)], integer(app)))
        if app == 6:
            result += text(entries)
        if app in (7, 8, 12):
            result += long_value
            if app == 7:
                result += string
        if app == 10:
            result += text(mails) + suffix
    kind = "UnlockSystem+UnlockProgress"
    dictionary = "System.Collections.Generic.Dictionary" + chr(96) + "2[[System.UInt32, T],[" + kind + ", T]]"
    fields = [("Completed", 0, 1), ("CompletionTime", 0, 9),
              (unlock_key, 7, 1), ("LastProgress", 0, 11)]
    record = typed(kind, fields, bytes(9) + bytes([10]) + bytes(4), index=3)
    result += boxed(1) + message(typed(dictionary, [], b"", system=True) + record)
    result += boxed(0) * 2 + message(bytes([15]) + integer(1) + integer(0) + bytes([array_kind]))
    return result + string * 3


class SchemaTests(unittest.TestCase):
    def test_persistent_schema(self):
        info = reader.inspect_container(persistent())
        self.assertEqual((info["schema"], info["version"]), ("persistent", 1))
        self.assertEqual(info["root_type"], "SimpleExpressionEngine.DataValue")
        self.assertEqual(info["value_type"], "dictionary")

    def test_persistent_wrong_fields(self):
        for raw in (persistent(key="other"), persistent(kind="System.Int32")):
            with self.assertRaises(ValueError):
                reader.inspect_container(raw)

    def test_object_array_and_metadata_reference(self):
        extra = bytes([16]) + integer(4) + integer(1) + bytes([1]) + integer(5) + integer(3)
        self.assertEqual(reader.inspect_container(persistent(extra=extra))["schema"], "persistent")

    def test_unknown_reference_and_oversized_array(self):
        for extra in (bytes([1]) + integer(3) + integer(99),
                      bytes([16]) + integer(4) + integer(65537)):
            with self.assertRaises(ValueError):
                reader.inspect_container(persistent(extra=extra))

    def test_dangling_reference_and_duplicate_id(self):
        for extra in (bytes([9]) + integer(42), bytes([6]) + integer(3) + text("duplicate")):
            with self.assertRaises(ValueError):
                reader.inspect_container(persistent(extra=extra))

    def test_record_budget(self):
        stream = reader._Records(boxed(1))
        stream.budget = 1
        with self.assertRaises(ValueError):
            stream.message()

    def test_binary_array_of_typed_objects(self):
        extra = (bytes([7]) + integer(4) + bytes([0]) + integer(1) + integer(1)
                 + bytes([3]) + text("Synthetic") + bytes([9]) + integer(3))
        self.assertEqual(reader.inspect_container(persistent(extra=extra))["schema"], "persistent")

    def test_truncated_streams(self):
        for data in (boxed(1), persistent()[:-1], launcher()[:-1], launcher()[:200]):
            with self.assertRaises(ValueError):
                reader.inspect_container(data)

    def test_incomplete_boxed_version_never_falls_back_to_header(self):
        version = boxed(3)
        for length in range(18, len(version)):
            prefix = version[:length]
            for raw in (prefix, gzip.compress(prefix)):
                with self.subTest(length=length, gzip=raw != prefix), self.assertRaises(ValueError):
                    reader.inspect_container(raw)

    def test_other_boxed_class_keeps_header_only_diagnostics(self):
        raw = message(typed("System.Int64", [("m_value", 0, 9)], bytes(8), system=True))
        self.assertNotIn("schema", reader.inspect_container(raw))

    def test_packed_elements_count_toward_record_budget(self):
        binary = bytes([7]) + integer(1) + bytes([0]) + integer(1) + integer(2)
        stream = reader._Records(message(binary + bytes([0, 8]) + integer(1) + integer(2)))
        stream.budget = 2  # one array record and only one of its two elements
        with self.assertRaisesRegex(ValueError, "primitive array limit"):
            stream.message()

    def test_primitive_arrays_use_packed_values(self):
        binary = bytes([7]) + integer(4) + bytes([0]) + integer(1)
        single = bytes([15]) + integer(4)
        for header, kind_prefix in ((binary, b"\x00"), (single, b"")):
            for count, kind, data in ((0, 8, b""), (1, 8, integer(10)), (2, 7, bytes(4))):
                extra = header + integer(count) + kind_prefix + bytes([kind]) + data
                with self.subTest(tag=header[0], count=count):
                    self.assertEqual(reader.inspect_container(persistent(extra=extra))["schema"],
                                     "persistent")

    def test_malformed_primitive_arrays_rejected(self):
        binary = bytes([7]) + integer(4) + bytes([0]) + integer(1)
        single = bytes([15]) + integer(4)
        for extra in (binary + integer(1) + bytes([0, 8, 10]),  # Null tag, not an Int32
                      binary + integer(0) + bytes([0, 255]),
                      binary + integer(0) + bytes([7, 255]),
                      single + integer(0) + bytes([255]),
                      single + integer(1) + bytes([8, 10])):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                reader.inspect_container(persistent(extra=extra))

    def test_launcher_schema(self):
        info = reader.inspect_container(launcher())
        self.assertEqual((info["schema"], info["version"]), ("launcher", 3))
        self.assertEqual(info["application_count"], 13)
        self.assertEqual(info["json_sections"], ["Entries", "Mails"])
        self.assertTrue(info["unlock_schema"])
        self.assertNotIn("private", str(info))

    def test_multibyte_json_sizes_and_no_disclosure(self):
        entries = '{"Entries":[{"Path":"' + "x" * 20000 + '"}]}'
        mails = '{"Mails":[{"Body":"' + "z" * 240 + '"}]}'
        info = reader.inspect_container(launcher(entries=entries, mails=mails))
        self.assertEqual(info["schema"], "launcher")
        for label in ("Path", "Body", "xxx", "zzz"):
            self.assertNotIn(label, str(info))

    def test_json_schema(self):
        for raw in (launcher(entries="{"), launcher(mails='{"Mails":false}'),
                    launcher(entries='{"Entries":[2]}'), launcher(mails='{"Entries":[]}')):
            with self.assertRaises(ValueError):
                reader.inspect_container(raw)

    def test_unexpected_mail_suffix(self):
        with self.assertRaises(ValueError):
            reader.inspect_container(launcher(suffix=bytes([1]) * 8))

    def test_unknown_unlock_fields(self):
        with self.assertRaises(ValueError):
            reader.inspect_container(launcher(unlock_key="different"))

    def test_bad_array_kind(self):
        with self.assertRaises(ValueError):
            reader.inspect_container(launcher(array_kind=8))

    def test_app_identity_and_count(self):
        for data in (launcher(app_count=-1), launcher(final_app=1), launcher(final_app=14)):
            with self.assertRaises(ValueError):
                reader.inspect_container(data)

    def test_invalid_lengths(self):
        for prefix in (b"\xff" * 5, b"\x80\x00", b"\x7f", b"\x01\xff"):
            with self.assertRaises(ValueError):
                reader._Records(prefix).string()

    def test_overdeep_graph(self):
        nested = b"".join(bytes([16]) + integer(i) + integer(1) for i in range(4, 44)) + bytes([10])
        with self.assertRaises(ValueError):
            reader.inspect_container(persistent(extra=nested))

    def test_unknown_version_and_trailing_bytes(self):
        for data in (boxed(7), persistent() + b"more", launcher() + b"more"):
            with self.assertRaises(ValueError):
                reader.inspect_container(data)

    def test_compressed_slot_version_does_not_imply_persistent(self):
        info = reader.inspect_container(gzip.compress(boxed(1) + ENVELOPE))
        self.assertNotIn("schema", info)

    def test_empty_text_sibling(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "save_text.sav"
            path.write_bytes(b"")
            self.assertEqual(reader.read(path)["reason"], "empty_text_file")
            (Path(tmp) / "save_persistent.sav").write_bytes(persistent())
            card = reader.read(tmp)
            self.assertEqual(card["diagnostics"]["schema"], "persistent")
            self.assertFalse(card["progress"])
            self.assertFalse(card["facts"])


if __name__ == "__main__":
    unittest.main()
