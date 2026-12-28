"""Synthetic safety/format tests; none are proof of DarwinParadox gameplay values."""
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


def footer(*, flag=1, version=11, offset=10, size=20):
    data = bytearray(221)
    data[16] = flag
    struct.pack_into('<IIqq', data, 17, tables.MAGIC, version, offset, size)
    data[61:66] = b'Zlib\0'
    return bytes(data)


class TrackingStream:
    def __init__(self, stream, requests, after_read=None):
        self.stream, self.requests, self.after_read = stream, requests, after_read

    def __enter__(self):
        self.stream.__enter__()
        return self

    def __exit__(self, *args):
        return self.stream.__exit__(*args)

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def read(self, size):
        self.requests.append(size)
        block = self.stream.read(size)
        if self.after_read:
            self.after_read()
        return block


def changed_stat(info, **changes):
    values = {key: getattr(info, key) for key in
              ('st_mode', 'st_dev', 'st_ino', 'st_size', 'st_mtime_ns')}
    values.update(changes)
    return SimpleNamespace(**values)


class InspectionTests(unittest.TestCase):
    def test_explicit_blocked_status(self):
        with patch.object(reader, 'save_directories', return_value=[]):
            self.assertEqual(reader.read().get('status'), 'blocked')

    def test_container_hint_never_establishes_semantics(self):
        for blob, expected in ((b'GVAS' + bytes(64), 'GVAS'), (b'KPKA', 'unknown'),
                               (bytes(range(256)), 'unknown')):
            with self.subTest(expected=expected):
                got = reader.inspect_bytes(blob)
                self.assertEqual(got['container_hint'], expected)
                self.assertFalse(got['serialization_verified'])

    def test_empty_has_zero_entropy(self):
        got = reader.inspect_bytes(b'')
        self.assertEqual(got['byte_count'], 0)
        self.assertEqual(got['sample_entropy'], 0)
        self.assertFalse(got['serialization_verified'])

    def test_independent_known_digest(self):
        self.assertEqual(reader.inspect_bytes(b'abc')['sha256'],
                         'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')

    def test_single_symbol_entropy(self):
        self.assertEqual(reader.inspect_bytes(b'x' * 100)['sample_entropy'], 0)

    def test_uniform_byte_entropy(self):
        self.assertEqual(reader.inspect_bytes(bytes(range(256)))['sample_entropy'], 8)

    def test_entropy_sample_is_bounded(self):
        got = reader.inspect_bytes(b'x' * 200_000 + bytes(range(256)))
        self.assertEqual(got['sample_byte_count'], 200_000)
        self.assertEqual(got['sample_entropy'], 0)

    def test_invalid_payload_type(self):
        for value in (None, 'abc', bytearray(b'x')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                reader.inspect_bytes(value)

    def test_input_size_limit(self):
        with patch.object(reader, 'MAX_BYTES', 3), self.assertRaises(ValueError):
            reader.inspect_bytes(b'four')

    def test_gvas_is_not_assumed_to_be_darwins_paradox(self):
        got = reader.inspect_bytes(b'GVAS' + bytes(64))
        self.assertFalse(got['serialization_verified'])
        self.assertNotIn('chapter', got)


class FileTests(unittest.TestCase):
    def test_non_directory_localonly_does_not_hide_root_save(self):
        (self.root / 'LocalOnly').write_bytes(b'unrelated file')
        card = reader.read(self.root)
        self.assert_blank(card)
        self.assertEqual(card['diagnostics']['byte_count'], 3)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.save = self.root / 'SaveSlot1.sav'
        self.save.write_bytes(b'abc')

    def assert_blank(self, card):
        self.assertEqual(card['status'], 'blocked')
        self.assertEqual(card['facts'], [])
        self.assertEqual(card['progress'], {})
        self.assertEqual(card['proven'], [])
        self.assertEqual(card['unproven'], [])
        for field in ('place', 'chapter', 'objective'):
            self.assertIsNone(card[field])

    def test_snapshot_preserves_source(self):
        before = self.save.stat()
        self.assertEqual(reader.snapshot_bytes(self.save), b'abc')
        self.assertEqual(self.save.read_bytes(), b'abc')
        self.assertEqual(self.save.stat().st_mtime_ns, before.st_mtime_ns)

    def test_explicit_file_is_blank_and_diagnostic(self):
        got = reader.read(self.save)
        self.assert_blank(got)
        self.assertEqual(got['diagnostics']['byte_count'], 3)

    def test_missing_file_safe(self):
        self.assert_blank(reader.read(self.root / 'missing.sav'))

    def test_invalid_path_type_safe(self):
        self.assert_blank(reader.read(123))

    def test_empty_save_safe(self):
        self.save.write_bytes(b'')
        self.assert_blank(reader.read(self.save))

    def test_arbitrary_truncated_payloads_safe(self):
        for data in (b'G', b'GVAS', b'\x78\x9c', b'\xff' * 30):
            self.save.write_bytes(data)
            self.assert_blank(reader.read(self.save))

    def test_oversized_save_rejected_before_open(self):
        with patch.object(reader, 'MAX_BYTES', 2):
            self.assertEqual(reader.read(self.save)['diagnostics'], {})
            with self.assertRaises(ValueError):
                reader.snapshot_bytes(self.save)

    def test_exact_size_limit_allowed(self):
        with patch.object(reader, 'MAX_BYTES', 3):
            self.assertEqual(reader.snapshot_bytes(self.save), b'abc')

    def tracking_open(self, requests, after_read=None):
        original = Path.open
        def tracked(path, mode='r', *args, **kwargs):
            stream = original(path, mode, *args, **kwargs)
            return TrackingStream(stream, requests, after_read) if path == self.save and mode == 'rb' else stream
        return patch.object(Path, 'open', tracked)

    def test_exact_limit_never_requests_an_extra_byte(self):
        requests = []
        with patch.object(reader, 'MAX_BYTES', 3), self.tracking_open(requests):
            self.assertEqual(reader.snapshot_bytes(self.save), b'abc')
        self.assertEqual(requests, [3])

    def test_opened_size_or_mtime_change_rejected_before_read(self):
        info = self.save.stat()
        for change in ({'st_size': 4}, {'st_mtime_ns': info.st_mtime_ns + 1}):
            requests = []
            with self.subTest(change=change), self.tracking_open(requests):
                # Leave os.fstat intact for POSIX tempfile cleanup.
                with patch.object(reader, 'os', SimpleNamespace(**{**vars(os), 'fstat': lambda fd: changed_stat(info, **change)})):
                    with self.assertRaisesRegex(ValueError, 'before copy'):
                        reader.snapshot_bytes(self.save)
            self.assertEqual(requests, [])

    def test_growth_during_copy_rejected_without_extra_read(self):
        requests = []
        original = Path.open
        def grow():
            with original(self.save, 'ab') as stream:
                stream.write(b'x')
        with self.tracking_open(requests, grow), self.assertRaisesRegex(ValueError, 'during copy'):
            reader.snapshot_bytes(self.save)
        self.assertEqual(requests, [3])

    def test_shrink_during_copy_rejected(self):
        requests = []
        def shrink():
            self.save.write_bytes(b'')
        with self.tracking_open(requests, shrink), self.assertRaisesRegex(ValueError, 'during copy'):
            reader.snapshot_bytes(self.save)
        self.assertEqual(requests, [3])

    def test_directory_not_a_save(self):
        with self.assertRaises(ValueError):
            reader.snapshot_bytes(self.root)

    def test_scan_includes_backup_and_localonly(self):
        backup = self.root / 'SaveSlot2.sav.bak'
        backup.write_bytes(b'x')
        local = self.root / 'LocalOnly'
        local.mkdir()
        hidden = local / 'SaveSlot3.sav'
        hidden.write_bytes(b'x')
        (self.root / 'ignored.txt').write_text('x')
        self.assertEqual(set(reader.candidate_files(self.root)), {self.save, backup, hidden})

    def test_scan_does_not_recurse_arbitrary_directories(self):
        nested = self.root / 'other'
        nested.mkdir()
        (nested / 'ignored.sav').write_bytes(b'x')
        self.assertEqual(reader.candidate_files(self.root), [self.save])

    def test_scan_entry_limit(self):
        with patch.object(reader, 'MAX_FILES', 0), self.assertRaises(ValueError):
            reader.candidate_files(self.root)

    def test_directory_newest_selection(self):
        older = self.root / 'SaveSlot0.sav'
        older.write_bytes(b'older')
        os.utime(older, ns=(1_000_000_000, 1_000_000_000))
        got = reader.read(self.root)
        self.assertEqual(got['diagnostics']['sha256'], hashlib.sha256(b'abc').hexdigest())

    def test_environment_save_root(self):
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self.root)}):
            self.assertIn(self.root / 'DarwinParadox/Saved/SaveGames', reader.save_directories())

    def test_default_discovery_is_test_isolated(self):
        with patch.object(reader, 'save_directories', return_value=[self.root]):
            self.assertEqual(reader.read()['diagnostics']['byte_count'], 3)

    def test_parent_traversal_rejected(self):
        with self.assertRaises(ValueError):
            reader.checked_path(self.root / 'anything/../SaveSlot1.sav')

    def test_explicit_environment_override(self):
        with patch.dict(os.environ, {'CONTINUE_DARWINS_PARADOX_SAVE_DIR': str(self.root)}):
            self.assertEqual(reader.save_directories()[0], self.root)

    def test_ancestor_symlink_metadata_rejected(self):
        original = Path.lstat
        def fake(path):
            info = original(path)
            if path == self.root:
                return SimpleNamespace(st_mode=stat.S_IFLNK)
            return info
        with patch.object(Path, 'lstat', fake), self.assertRaises(ValueError):
            reader.snapshot_bytes(self.save)

    def test_ancestor_junction_metadata_rejected(self):
        original = Path.lstat
        def fake(path):
            info = original(path)
            if path == self.root:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            return info
        with patch.object(Path, 'lstat', fake), self.assertRaises(ValueError):
            reader.snapshot_bytes(self.save)

    def test_real_link_rejected_when_supported(self):
        link = self.root / 'linked.sav'
        try:
            link.symlink_to(self.save)
        except (OSError, NotImplementedError):
            self.skipTest('OS did not permit symlink creation')
        with self.assertRaises(ValueError):
            reader.snapshot_bytes(link)


class PackageTests(unittest.TestCase):
    def test_observed_version_footer_offsets(self):
        got = tables.parse_footer(footer(), 251)
        self.assertEqual(got['pak_version'], 11)
        self.assertTrue(got['encrypted_index'])
        self.assertEqual(got['index_offset'], 10)
        self.assertEqual(got['index_size'], 20)
        self.assertEqual(got['footer_offset'], 30)
        self.assertEqual(got['compression_methods'], ['Zlib'])

    def test_plaintext_flag(self):
        self.assertFalse(tables.parse_footer(footer(flag=0), 251)['encrypted_index'])

    def test_every_truncated_footer_rejected(self):
        for length in range(221):
            with self.subTest(length=length), self.assertRaises(ValueError):
                tables.parse_footer(footer()[:length], 251)

    def test_wrong_magic_rejected(self):
        data = bytearray(footer())
        data[17] ^= 1
        with self.assertRaises(ValueError):
            tables.parse_footer(bytes(data), 251)

    def test_unknown_versions_rejected(self):
        for version in (0, 10, 13, 0xffffffff):
            with self.subTest(version=version), self.assertRaises(ValueError):
                tables.parse_footer(footer(version=version), 251)

    def test_invalid_encryption_flag(self):
        with self.assertRaises(ValueError):
            tables.parse_footer(footer(flag=2), 251)

    def test_negative_and_out_of_file_indexes(self):
        for offset, size in ((-1, 20), (10, -1), (10, 0), (20, 20)):
            with self.subTest(offset=offset, size=size), self.assertRaises(ValueError):
                tables.parse_footer(footer(offset=offset, size=size), 251)

    def test_index_size_cap(self):
        with patch.object(tables, 'MAX_INDEX_BYTES', 19), self.assertRaises(ValueError):
            tables.parse_footer(footer(), 251)

    def test_invalid_compression_field(self):
        data = bytearray(footer())
        data[61:93] = b'x' * 32
        with self.assertRaises(ValueError):
            tables.parse_footer(bytes(data), 251)

    def test_generator_stops_at_encryption(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'test.pak'
            package.write_bytes(bytes(30) + footer())
            before = package.read_bytes()
            with self.assertRaisesRegex(ValueError, 'encrypted package index'):
                tables.generate(package)
            self.assertEqual(package.read_bytes(), before)
            self.assertEqual(list(Path(temporary).iterdir()), [package])

    def test_unencrypted_unknown_layout_still_blocks(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'test.pak'
            package.write_bytes(bytes(30) + footer(flag=0))
            with self.assertRaisesRegex(ValueError, 'layout has not been verified'):
                tables.generate(package)

    def test_package_handle_identity_size_mtime_revalidated(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'test.pak'
            package.write_bytes(bytes(30) + footer())
            info = package.stat()
            for change in ({'st_ino': info.st_ino + 1}, {'st_size': 252},
                           {'st_mtime_ns': info.st_mtime_ns + 1}, {'st_mode': stat.S_IFDIR}):
                with self.subTest(change=change):
                    with patch.object(tables.os, 'fstat', return_value=changed_stat(info, **change)):
                        with self.assertRaisesRegex(ValueError, 'before inspection'):
                            tables.inspect_package(package)

    def test_package_growth_during_inspection_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'test.pak'
            package.write_bytes(bytes(30) + footer())
            info = package.stat()
            with patch.object(tables.os, 'fstat', side_effect=[info, changed_stat(info, st_size=252)]):
                with self.assertRaisesRegex(ValueError, 'during inspection'):
                    tables.inspect_package(package)

    def test_package_read_is_exact_footer_size(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'test.pak'
            package.write_bytes(bytes(30) + footer())
            original = Path.open
            requests = []
            def tracked(path, mode='r', *args, **kwargs):
                stream = original(path, mode, *args, **kwargs)
                return TrackingStream(stream, requests) if path == package and mode == 'rb' else stream
            with patch.object(Path, 'open', tracked):
                tables.inspect_package(package)
            self.assertEqual(requests, [221])

    def test_short_package_safe(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'test.pak'
            package.write_bytes(b'bad')
            with self.assertRaises(ValueError):
                tables.inspect_package(package)


class IoStoreTests(unittest.TestCase):
    def header(self, flags=9):
        data = bytearray(144)
        data[:16] = b'-==--==--==--==-'
        data[16] = 6
        struct.pack_into('<I', data, 20, 144)
        data[80] = flags
        return bytes(data)

    def test_plain_compressed_indexed_header(self):
        got = tables.parse_utoc(self.header(), 144)
        self.assertEqual(got['toc_version'], 6)
        self.assertEqual(got['container_flags'], 9)
        self.assertFalse(got['encrypted'])

    def test_encryption_bit(self):
        self.assertTrue(tables.parse_utoc(self.header(11), 144)['encrypted'])

    def test_truncated_header_rejected(self):
        for length in range(144):
            with self.subTest(length=length), self.assertRaises(ValueError):
                tables.parse_utoc(self.header()[:length], 144)

    def test_unsupported_version_and_magic(self):
        for at in (0, 16, 20, 80):
            data = bytearray(self.header())
            data[at] = 255
            with self.subTest(at=at), self.assertRaises(ValueError):
                tables.parse_utoc(bytes(data), 144)

    def test_directory_index_bound(self):
        data = bytearray(self.header())
        struct.pack_into('<I', data, 48, 65 * 1024 * 1024)
        with self.assertRaises(ValueError):
            tables.parse_utoc(bytes(data), 100 * 1024 * 1024)

    def test_inspect_utoc_reads_header_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'sample.utoc'
            package.write_bytes(self.header() + bytes(1000))
            self.assertEqual(tables.inspect_package(package)['container_flags'], 9)

    def test_encrypted_utoc_stops_generator(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'sample.utoc'
            package.write_bytes(self.header(11))
            with self.assertRaisesRegex(ValueError, 'encrypted'):
                tables.generate(package)

if __name__ == '__main__':
    unittest.main()
