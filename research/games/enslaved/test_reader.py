"""Construct fictional containers. No game assets or stage fixtures."""
import hashlib
from pathlib import Path
import stat
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import reader
import tables


def words(*values):
    return struct.pack("<" + "i" * len(values), *values)


def sized(data):
    return words(len(data)) + data


def string(value):
    return sized(value + b"\0")


NAMES = (b"None", b"TestField", b"ArrayProperty", b"StrProperty", b"IntProperty",
         b"FloatProperty", b"BoolProperty", b"ByteProperty", b"ObjectProperty", b"Type")


def tag(kind=4, data=words(42), index=0, field=1):
    return words(field, kind, len(data), index) + data


def obj(tags):
    return sized(words(-1) + tags + words(0))


def seal(body):
    return hashlib.sha1(body).digest() + body


def fixture(tags=tag(), *, groups=words(0, 0), names=NAMES, prefix=14, second=22,
            first=None, table=None, padding=bytes(408)):
    preamble = words(prefix) + bytes(56) + words(second) + bytes(298)
    archive = preamble + (obj(tags) if first is None else first) + groups
    if table is None:
        table = words(len(names)) + b"".join(map(string, names))
    return seal(padding + sized(table + sized(archive)))


class ContainerTests(unittest.TestCase):
    def reject(self, data):
        with self.assertRaises(ValueError):
            reader.inspect_bytes(data)

    def test_minimal(self):
        info = reader.inspect_bytes(fixture())
        self.assertTrue(info["checksum_verified"])
        self.assertEqual(info["name_count"], len(NAMES))
        self.assertEqual(info["property_counts"], {"IntProperty": 1})

    def test_multiple_objects(self):
        groups = words(1) + obj(tag(5)) + words(2) + obj(tag()) * 2
        info = reader.inspect_bytes(fixture(groups=groups))
        self.assertEqual(info["object_count"], 4)
        self.assertEqual(info["property_counts"]["FloatProperty"], 1)

    def test_empty_second_group(self):
        self.assertEqual(reader.inspect_bytes(fixture(groups=words(1) + obj(tag()) + words(0)))
                         ["object_count"], 2)

    def test_array_and_string(self):
        data = fixture(tag(2, words(2, 7, 9)) + tag(3, string(b"private")))
        info = reader.inspect_bytes(data)
        self.assertEqual(info["property_counts"], {"ArrayProperty": 1, "StrProperty": 1})
        self.assertNotIn("private", str(info))
        self.assertNotIn("TestField", str(info))

    def test_boolean_inline(self):
        for flag in (0, 1):
            info = reader.inspect_bytes(fixture(tag(6, b"") + bytes([flag]) + tag()))
            self.assertEqual(info["property_counts"]["BoolProperty"], 1)

    def test_enum_extra_word(self):
        info = reader.inspect_bytes(fixture(words(1, 7, 4, 0, 9, 1)))
        self.assertEqual(info["property_counts"], {"ByteProperty": 1})

    def test_opaque_object_reference(self):
        self.assertEqual(reader.inspect_bytes(fixture(tag(8, b"opaque")))["property_counts"],
                         {"ObjectProperty": 1})

    def test_bad_checksum(self):
        self.reject(bytes(20) + fixture()[20:])

    def test_bad_padding_with_new_checksum(self):
        self.reject(fixture(padding=b"!" + bytes(407)))

    def test_all_truncations(self):
        data = fixture()
        for i in range(20, len(data)):
            self.reject(seal(data[20:i]))

    def test_payload_size(self):
        self.reject(seal(fixture()[20:] + b"!"))

    def test_archive_size(self):
        data = fixture()
        i = 436 + sum(len(string(n)) for n in NAMES)
        self.reject(seal(data[20:i] + words(0) + data[i+4:]))

    def test_name_count_limits(self):
        for count in (-1, 0, reader.MAX_NAMES + 1):
            self.reject(fixture(table=words(count)))

    def test_duplicate_names(self):
        self.reject(fixture(names=NAMES + (NAMES[0],)))

    def test_name_syntax(self):
        for name in (b"", b"x\0y", b"../x", b"x" * 256, b"\xff"):
            self.reject(fixture(names=NAMES + (name,)))

    def test_missing_string_terminator(self):
        self.reject(fixture(tag(3, sized(b"oops"))))

    def test_unrecognized_preamble(self):
        self.reject(fixture(prefix=0))
        self.reject(fixture(second=0))

    def test_negative_name_reference(self):
        self.reject(fixture(tag(field=-1)))

    def test_invalid_type_reference(self):
        self.reject(fixture(tag(len(NAMES))))

    def test_unknown_type(self):
        self.reject(fixture(tag(9)))

    def test_invalid_array_index(self):
        self.reject(fixture(tag(index=1)))

    def test_array_extent(self):
        for n in (-1, 1, 100000):
            self.reject(fixture(tag(2, words(n))))

    def test_bad_bool(self):
        self.reject(fixture(tag(6, b"") + b"\2"))
        self.reject(fixture(tag(6)))

    def test_invalid_enum(self):
        self.reject(fixture(words(1, 7, 4, 0, 9, -1)))
        self.reject(fixture(words(1, 7, 4, 0, -1, 1)))

    def test_numeric_width(self):
        for size in (0, 3, 5):
            self.reject(fixture(tag(5, bytes(size))))

    def test_empty_property_list(self):
        self.reject(fixture(b""))

    def test_bad_group_counts(self):
        for n in (-1, 2, reader.MAX_OBJECTS):
            self.reject(fixture(groups=words(n, 0)))

    def test_negative_property_extent(self):
        self.reject(fixture(words(1, 4, -1, 0)))

    def test_bad_object_prefix(self):
        self.reject(fixture(first=sized(words(0) + tag() + words(0))))

    def test_missing_none(self):
        self.reject(fixture(first=sized(words(-1) + tag())))

    def test_trailing_object_data(self):
        self.reject(fixture(first=sized(words(-1) + tag() + words(0, 0))))

    def test_trailing_archive_data(self):
        self.reject(fixture(groups=words(0, 0, 0)))

    def test_tag_budget_across_objects(self):
        with patch.object(reader, "MAX_TAGS", 1):
            self.reject(fixture(groups=words(1) + obj(tag()) + words(0)))

    def test_byte_budget(self):
        with patch.object(reader, "MAX_BYTES", len(fixture()) - 1):
            self.reject(fixture())

    def test_type_guard(self):
        for data in (None, 42, bytearray(fixture())):
            self.reject(data)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.save = self.root / "MAINSAVE"
        self.save.write_bytes(fixture())

    def test_both_files(self):
        (self.root / "DLC1SAVE").write_bytes(fixture())
        self.assertEqual(set(reader.read(self.root)["diagnostics"]), set(reader.SAVE_NAMES))

    def test_no_card_fields(self):
        card = reader.read(self.save)
        self.assertEqual(card["status"], "blocked")
        self.assertIn("MAINSAVE", card["diagnostics"])
        for key in ("facts", "progress", "proven", "unproven", "fact_sources",
                    "place", "chapter", "objective"):
            self.assertFalse(card[key])
        self.assertNotIn(str(self.root), str(card))

    def test_cloud_discovery(self):
        with patch.object(reader, "steam_userdata", return_value=[self.root]) as cloud:
            self.assertTrue(reader.read()["diagnostics"])
            cloud.assert_called_once_with(245280, "remote")

    def test_no_cross_account_pair(self):
        other = self.root / "other"
        other.mkdir()
        (other / "DLC1SAVE").write_bytes(fixture())
        with patch.object(reader, "steam_userdata", return_value=[self.root, other]):
            self.assertEqual(list(reader.read()["diagnostics"]), ["MAINSAVE"])

    def test_bad_sibling(self):
        (self.root / "DLC1SAVE").write_bytes(b"broken")
        self.assertEqual(list(reader.read(self.root)["diagnostics"]), ["MAINSAVE"])

    def test_ignored_name(self):
        path = self.root / "backup"
        path.write_bytes(fixture())
        self.assertFalse(reader.read(path)["diagnostics"])

    def test_missing_and_invalid(self):
        for path in (self.root / "missing", 55, self.root / ".." / "MAINSAVE"):
            self.assertFalse(reader.read(path)["diagnostics"])

    def test_oversized_not_opened(self):
        with patch.object(reader, "MAX_BYTES", 10), patch.object(Path, "open") as opened:
            self.assertFalse(reader.read(self.save)["diagnostics"])
            opened.assert_not_called()

    def test_source_untouched(self):
        before = self.save.stat().st_mtime_ns
        reader.read(self.save)
        self.assertEqual(self.save.read_bytes(), fixture())
        self.assertEqual(self.save.stat().st_mtime_ns, before)

    def test_changed_source(self):
        info = self.save.stat()
        changed = SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev,
                                  st_ino=info.st_ino, st_size=1, st_mtime_ns=info.st_mtime_ns)
        for observations in ([changed], [info, changed]):
            with patch.object(reader.os, "fstat", side_effect=observations):
                self.assertFalse(reader.read(self.save)["diagnostics"])

    def test_link_and_junction(self):
        original = Path.lstat
        for path in (self.root, self.save):
            for fake in (SimpleNamespace(st_mode=stat.S_IFLNK),
                         SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)):
                with patch.object(Path, "lstat", lambda p: fake if p == path else original(p)):
                    self.assertFalse(reader.read(self.save)["diagnostics"])

    def test_cloud_placeholders_and_name_surrogates(self):
        original = Path.lstat
        for path in (self.root, self.save):
            for tag in (0x9000101A, 0xA000001D, 0xA0000003, 0xA000000C):
                info = SimpleNamespace(st_mode=path.stat().st_mode, st_file_attributes=0x400,
                                       st_reparse_tag=tag)
                with self.subTest(path=path.name, tag=hex(tag)), patch.object(
                        Path, "lstat", lambda p: info if p == path else original(p)):
                    if tag == 0x9000101A:
                        self.assertEqual(reader.checked_path(self.save), self.save)
                    else:
                        with self.assertRaises(ValueError):
                            reader.checked_path(self.save)

    def test_hardlink_rejected_before_open_and_during_copy(self):
        info = self.save.stat()
        linked = SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino,
                                 st_size=info.st_size, st_mtime_ns=info.st_mtime_ns, st_nlink=2)
        original = Path.lstat
        with patch.object(Path, "lstat", lambda p: linked if p == self.save else original(p)), \
                patch.object(Path, "open") as opened:
            with self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)
            opened.assert_not_called()
        for observations in ([linked], [info, linked]):
            with patch.object(reader.os, "fstat", side_effect=observations), self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)

    def test_tables_blocked(self):
        with self.assertRaisesRegex(ValueError, "blocked"):
            tables.generate(self.root)
        self.assertEqual(list(self.root.iterdir()), [self.save])


if __name__ == "__main__":
    unittest.main()
