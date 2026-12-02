"""Synthetic wire fixtures only; these tests do not constitute playthrough proof."""
import contextlib
import io
import json
import os
from pathlib import Path
import random
import tempfile
import types
import unittest
from unittest.mock import patch

import reader
import tables


def vint(number):
    out = bytearray()
    while number > 127:
        out.append((number & 127) | 128)
        number >>= 7
    out.append(number)
    return bytes(out)


def blob(field, value):
    return vint(field * 8 + 2) + vint(len(value)) + value


def header(value=3):
    # Hand-specified wire records: numeric meaning is deliberately unknown.
    return (blob(1, b'a' * 32) + b'\x20' + vint(value) + b'\x28\x05\x30\x06\x38\x09\x40\x01'
            + blob(9, b'b' * 36) + b'\x50\xf8\x72\x58\xf8\x72'
            + blob(12, b'0' * 17) + blob(13, b'c' * 36))


def archive(value=3, payload=b'abcabc'):
    return blob(1, header(value)) + blob(2, payload)


class WireTests(unittest.TestCase):
    def test_known_varint_bytes(self):
        self.assertEqual(reader.decode_wire(b'\x08\x96\x01'), [(1, 0, 150)])

    def test_all_supported_wire_types(self):
        rows = reader.decode_wire(b'\x08\x01\x11abcdefgh\x1a\x03xyz\x25ABCD')
        self.assertEqual([(f,w,bytes(v) if w else v) for f,w,v in rows],
                         [(1,0,1),(2,1,b'abcdefgh'),(3,2,b'xyz'),(4,5,b'ABCD')])

    def test_repeated_unknown_fields_preserved(self):
        self.assertEqual(reader.decode_wire(b'\x08\x01\x08\x02\xf8\x07\x09'),
                         [(1,0,1),(1,0,2),(127,0,9)])

    def test_max_uint64(self):
        self.assertEqual(reader.decode_wire(b'\x08' + b'\xff'*9 + b'\x01')[0][2], 2**64-1)

    def test_uint64_overflow(self):
        with self.assertRaises(ValueError):
            reader.decode_wire(b'\x08' + b'\xff'*9 + b'\x02')

    def test_noncanonical_varint(self):
        for data in (b'\x88\x00\x01', b'\x08\x80\x00'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                reader.decode_wire(data)

    def test_bad_tags(self):
        for data in (b'\x00',b'\x03',b'\x0b',b'\x0c',b'\x0e',b'\x0f',vint(2**29*8)+b'\x00'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                reader.decode_wire(data)

    def test_truncated_scalars(self):
        for data in (b'\x08',b'\x80',b'\x08\x80',b'\x11abcd',b'\x25ABC',b'\x0a\x05a'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                reader.decode_wire(data)

    def test_length_bomb(self):
        with self.assertRaises(ValueError):
            reader.decode_wire(b'\x0a' + vint(2**63))

    def test_field_count_bound(self):
        with patch.object(reader,'MAX_FIELDS',2), self.assertRaises(ValueError):
            reader.decode_wire(b'\x08\x01'*3)

    def test_buffer_bound_and_type(self):
        with patch.object(reader,'MAX_BYTES',2), self.assertRaises(ValueError):
            reader.decode_wire(b'\x08\x01\x08\x02')
        with self.assertRaises(ValueError):
            reader.decode_wire('not bytes')

    def test_empty_wire_is_valid_but_not_archive(self):
        self.assertEqual(reader.decode_wire(b''),[])
        with self.assertRaises(ValueError):
            reader.decode_archive(b'')

    def test_entropy_known_distribution(self):
        self.assertEqual(reader.entropy(b''),0)
        self.assertEqual(reader.entropy(b'aaaa'),0)
        self.assertAlmostEqual(reader.entropy(bytes(range(256))*4),8)


class ArchiveTests(unittest.TestCase):
    def test_header_golden_values(self):
        p = reader.decode_archive(archive())
        self.assertEqual(p, {'header_field_4':3, 'header_field_5':5, 'header_field_6':6,
                             'header_field_7':9,'header_field_8':1,'header_field_10':14712,
                             'header_field_11':14712,'header_bytes':145,'payload_bytes':6,
                             'payload_entropy':1.584963})

    def test_private_identifiers_not_returned(self):
        value = json.dumps(reader.decode_archive(archive()))
        for identifier in ('a'*32,'b'*36,'0'*17,'c'*36):
            self.assertNotIn(identifier,value)

    def test_duplicate_envelope_field(self):
        with self.assertRaises(ValueError):
            reader.decode_archive(archive()+blob(2,b'abc'))

    def test_duplicate_header_field(self):
        with self.assertRaises(ValueError):
            reader.decode_archive(blob(1,header()+b'\x20\x01')+blob(2,b'abc'))

    def test_missing_or_wrong_header_fields(self):
        for data in (blob(1,b'\x20\x03')+blob(2,b'abc'),
                     blob(1,header().replace(b'\x20\x03',b'\x22\x00'))+blob(2,b'abc'),
                     blob(1,header().replace(b'a'*32,b'a'*31))+blob(2,b'abc')):
            with self.subTest(data=data), self.assertRaises(ValueError):
                reader.decode_archive(data)

    def test_unknown_outer_schema_rejected(self):
        for data in (archive()+b'\x18\x01',blob(1,header()),blob(1,header())+blob(2,b''),b'GVAS'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                reader.decode_archive(data)

    def test_every_truncation_rejected(self):
        data = archive()
        for size in range(len(data)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                reader.decode_archive(data[:size])


class FilesystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self,name='ArchiveSaveFile.1.sav',data=None):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(archive() if data is None else data)
        return p

    def assert_hidden(self,card):
        self.assertEqual(card['proven'],[])
        self.assertEqual(card['facts'],[])
        self.assertEqual(card['fact_sources'],{})
        for name in ('place','chapter','objective'):
            self.assertIsNone(card[name])

    def test_snapshot_read_only_and_hidden(self):
        p=self.write();before=p.read_bytes();mtime=p.stat().st_mtime_ns
        card=reader.read(p)
        self.assertEqual(card['progress']['header_field_4'],3)
        self.assertEqual(set(card['unproven']),set(card['progress']))
        self.assert_hidden(card)
        self.assertEqual(p.read_bytes(),before)
        self.assertEqual(p.stat().st_mtime_ns,mtime)

    def test_missing_empty_invalid_paths(self):
        for path in (self.root/'missing',self.write(data=b''),self.root,self.root/'..'/'outside',object(),'bad\x00path'):
            self.assert_hidden(reader.read(path))
            self.assertEqual(reader.read(path)['progress'],{})

    def test_corrupt_random_files_no_exceptions(self):
        rng=random.Random(2358720);p=self.root/'broken.sav'
        for size in range(256):
            p.write_bytes(rng.randbytes(size))
            self.assert_hidden(reader.read(p))
            self.assertEqual(reader.read(p)['progress'],{})

    def test_oversized_sparse_file(self):
        p=self.write()
        with p.open('r+b') as stream:
            stream.truncate(reader.MAX_BYTES+1)
        with patch.object(Path,'open',side_effect=AssertionError('oversized file opened')):
            self.assertEqual(reader.read(p)['progress'],{})

    def test_newest_valid_slot_only(self):
        a=self.write(data=archive(3));b=self.write('ArchiveSaveFile.2.sav',archive(348))
        os.utime(a,ns=(1_000_000,1_000_000));os.utime(b,ns=(2_000_000,2_000_000))
        card=reader.read(self.root)
        self.assertEqual(card['progress']['header_field_4'],348)
        self.assert_hidden(card)

    def test_corrupt_newest_does_not_hide_older(self):
        a=self.write();b=self.write('ArchiveSaveFile.2.sav',b'bad')
        os.utime(a,ns=(1_000_000,1_000_000));os.utime(b,ns=(2_000_000,2_000_000))
        self.assertEqual(reader.read(self.root)['progress']['header_field_4'],3)

    def test_accounts_only_one_level_and_ignore_settings(self):
        self.write('123/ArchiveSaveFile.1.sav')
        self.write('UserSettingSaveGame.sav',b'bad')
        self.assertEqual(len(reader._archives(self.root)),1)
        self.assertEqual(reader.read(self.root)['progress']['header_field_4'],3)

    def test_installed_and_proton_discovery(self):
        install=self.root/'install';prefix=self.root/'prefix'
        installed=install/'b1/Saved/SaveGames/123';installed.mkdir(parents=True)
        (installed/'ArchiveSaveFile.1.sav').write_bytes(archive())
        deck=prefix/'AppData/Local/b1/Saved/SaveGames';deck.mkdir(parents=True)
        (deck/'ArchiveSaveFile.2.sav').write_bytes(archive())
        with patch.object(reader,'game_dirs',return_value=[install]),patch.object(reader,'proton_user',return_value=[prefix]),patch.dict(os.environ,{},clear=True):
            self.assertEqual(set(reader.candidates()),{installed/'ArchiveSaveFile.1.sav',deck/'ArchiveSaveFile.2.sav'})
            self.assert_hidden(reader.read())

    def test_environment_override_discovery(self):
        p=self.write()
        with patch.object(reader,'game_dirs',return_value=[]),patch.object(reader,'proton_user',return_value=[]),patch.dict(os.environ,{'CONTINUE_WUKONG_SAVES':str(self.root)},clear=True):
            self.assertEqual(reader.candidates(),[p])

    def test_reparse_point_ancestor_rejected(self):
        p=self.write();original=Path.lstat
        def altered(path,*args,**kwargs):
            info=original(path,*args,**kwargs)
            if path==self.root:
                return types.SimpleNamespace(st_mode=info.st_mode,st_file_attributes=0x400)
            return info
        with patch.object(Path,'lstat',altered):
            self.assertEqual(reader.read(p)['progress'],{})
            self.assertEqual(reader._archives(self.root),[])

    def test_symlink_rejected(self):
        p=self.write();alias=self.root/'alias'
        try:
            alias.symlink_to(p)
        except OSError:
            # Exercise the identical guard on hosts lacking symlink privileges.
            original=Path.lstat
            def altered(path,*args,**kwargs):
                if path==alias:
                    return types.SimpleNamespace(st_mode=0o120777,st_file_attributes=0)
                return original(path,*args,**kwargs)
            with patch.object(Path,'lstat',altered):
                self.assertTrue(reader.linked(alias))
        else:
            self.assertEqual(reader.read(alias)['progress'],{})

    def test_tables_always_block_without_verified_source(self):
        self.assertIn('absent',tables.inspect_source(self.root))
        (self.root/'b1/Content').mkdir(parents=True)
        self.assertIn('not verified',tables.inspect_source(self.root))
        self.assertIn('blocked',tables.inspect_source(self.root/'absent'))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tables.main([str(self.root)]),1)
        self.assertFalse((self.root/'data').exists())


if __name__=='__main__':
    unittest.main()
