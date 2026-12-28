"""Synthetic safety/format tests; none are proof of OnimushaWotS gameplay values."""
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

    def test_gvas_is_not_assumed_to_be_onimusha_way_of_the_sword(self):
        got = reader.inspect_bytes(b'GVAS' + bytes(64))
        self.assertFalse(got['serialization_verified'])
        self.assertNotIn('chapter', got)


class FileTests(unittest.TestCase):
    def test_non_directory_optional_children_do_not_hide_root_save(self):
        for name in ('LocalOnly', 'win64_save'):
            with self.subTest(child=name):
                (self.root / name).write_bytes(b'unrelated file')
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

    def test_default_discovery_is_test_isolated(self):
        with patch.object(reader, 'save_directories', return_value=[self.root]):
            self.assertEqual(reader.read()['diagnostics']['byte_count'], 3)

    def test_parent_traversal_rejected(self):
        with self.assertRaises(ValueError):
            reader.checked_path(self.root / 'anything/../SaveSlot1.sav')

    def test_explicit_environment_override(self):
        with patch.dict(os.environ, {'CONTINUE_ONIMUSHA_WAY_OF_THE_SWORD_SAVE_DIR': str(self.root)}):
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
    def test_header_fields(self):
        data = struct.pack('<4sBBHII', b'KPKA', 4, 2, 0x28, 7, 99)
        got = tables.parse_header(data, 1000)
        self.assertEqual(got['flags'], 0x28)
        self.assertEqual(got['entry_count'], 7)
        self.assertEqual(got['version'], [4, 2])
        self.assertFalse(got['extraction_supported'])

    def test_truncated_and_unknown_header(self):
        for data in (b'', b'KPKA', bytes(16), b'KPKA'+bytes(12)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                tables.parse_header(data, 1000)

    def test_generator_never_extracts(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'sample.pak'
            package.write_bytes(struct.pack('<4sBBHII', b'KPKA', 4, 2, 0x28, 7, 99))
            before = package.read_bytes()
            with self.assertRaisesRegex(ValueError, 'blocked'):
                tables.generate(package)
            self.assertEqual(package.read_bytes(), before)
            self.assertEqual(list(Path(temporary).iterdir()), [package])

    def test_plain_header_still_does_not_prove_localization(self):
        data = struct.pack('<4sBBHII', b'KPKA', 4, 2, 0, 7, 99)
        self.assertFalse(tables.parse_header(data, 1000)['extraction_supported'])

    def test_inspect_reads_only_header(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / 'sample.pak'
            package.write_bytes(struct.pack('<4sBBHII', b'KPKA', 4, 2, 0x28, 7, 99) + bytes(1000))
            original = Path.open
            requests = []
            def tracked(path, mode='r', *args, **kwargs):
                stream = original(path, mode, *args, **kwargs)
                return TrackingStream(stream, requests) if path == package and mode == 'rb' else stream
            with patch.object(Path, 'open', tracked):
                tables.inspect_package(package)
            self.assertEqual(requests, [16])

if __name__ == '__main__':
    unittest.main()
