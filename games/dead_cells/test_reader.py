"""Synthetic PAK/gettext tests and an explicit unverified-save refusal boundary."""
import hashlib
import json
from pathlib import Path
import struct
import unittest
from unittest import mock
from pak_data import mo_strings, pak_index, selected_members
from reader import read
from safe_data import SaveFormatError
from test_support import SafetyTests
import tables


def mo_fixture(entries, endian='<'):
    count = len(entries)
    original_offset, translated_offset = 28, 28+8*count
    strings_offset = 28+16*count
    payload, originals, translated = bytearray(), [], []
    for key,value in entries:
        raw = key.encode('utf8')
        originals.append((len(raw),strings_offset+len(payload)))
        payload.extend(raw+b'\0')
    for key,value in entries:
        raw = value.encode('utf8')
        translated.append((len(raw),strings_offset+len(payload)))
        payload.extend(raw+b'\0')
    raw = struct.pack(endian+'7I',0x950412de,0,count,original_offset,translated_offset,0,0)
    raw += b''.join(struct.pack(endian+'2I',*v) for v in originals+translated)
    return raw + payload


def pak_fixture(members, cdb=None):
    data, files = bytearray(), bytearray()
    for name,value in members.items():
        raw = name.encode('utf8')
        files.extend(bytes([len(raw)])+raw+b'\0'+struct.pack('<iiI',len(data),len(value),0))
        data.extend(value)
    # Root directory contains one lang directory; no arbitrary output extraction.
    tree = b'\0\x01'+struct.pack('<i',1 if cdb is None else 2)
    tree += b'\x04lang\x01'+struct.pack('<i',len(members))+files
    if cdb is not None:
        name = b'data.cdb'
        tree += bytes([len(name)]) + name + b'\0' + struct.pack('<iiI',len(data),len(cdb),0)
        data.extend(cdb)
    header_size = 76+len(tree)+4
    return b'PAK\x01'+struct.pack('<ii',header_size,len(data))+b'0'*64+tree+b'DATA'+data


class BlockedReaderTests(SafetyTests, unittest.TestCase):
    slug, filename = 'dead_cells', 'user_0.dat'
    valid = b'SYNTHETIC_UNKNOWN_SAVE'
    expected = {}

    def test_no_assumed_json_or_deflate_save_schema(self):
        with mock.patch('safe_data.snapshot',side_effect=AssertionError('must not open unverified save')):
            for source in (None,self.path,self.root,42):
                self.assertEqual(read(source)['blocked'],'save_schema_unverified')

    def test_mo_utf8_both_endiannesses_and_metadata(self):
        entries = [('', 'Content-Type: text/plain; charset=UTF-8\n'),
                   ('fixture','SYNTHETIC-\u0416'),('context\x04fixture','SYNTHETIC-2')]
        for endian in ('<','>'):
            result = mo_strings(mo_fixture(entries,endian))
            self.assertEqual(result, dict(entries[1:]))

    def test_mo_truncation_magic_offsets_and_duplicates(self):
        raw = mo_fixture([('fixture','SYNTHETIC')])
        for cut in range(len(raw)):
            with self.subTest(cut=cut), self.assertRaises(ValueError):
                mo_strings(raw[:cut])
        bad = bytearray(raw)
        struct.pack_into('<I',bad,12,len(raw)+1)
        for malformed in (b'bad!'+raw[4:], bytes(bad),
                          mo_fixture([('a','b'),('a','c')])):
            with self.assertRaises(ValueError):
                mo_strings(malformed)

    def test_pak_tree_and_selected_member_snapshot(self):
        member = mo_fixture([('fixture','SYNTHETIC')])
        raw = pak_fixture({'main.en.mo':member})
        path = self.root / 'res.pak'
        path.write_bytes(raw)
        size = struct.unpack_from('<i',raw,4)[0]
        index = pak_index(raw[:size],len(raw))
        self.assertEqual(set(index),{'lang/main.en.mo'})
        digest,copied = selected_members(path,['lang/main.en.mo','absent'])
        self.assertEqual(digest,hashlib.sha256(raw).hexdigest())
        self.assertEqual(copied,{'lang/main.en.mo':member})
        self.assertEqual(path.read_bytes(),raw)

    def test_pak_rejects_truncation_traversal_offsets_and_marker(self):
        raw = pak_fixture({'main.en.mo':b'x'})
        size = struct.unpack_from('<i',raw,4)[0]
        for cut in (0,11,75,size-1,len(raw)-1):
            self.path.write_bytes(raw[:cut])
            with self.assertRaises(ValueError):
                selected_members(self.path,['lang/main.en.mo'])
        for name in ('../bad','..','x/y','x\\y'):
            unsafe = pak_fixture({name:b'x'})
            size = struct.unpack_from('<i',unsafe,4)[0]
            with self.assertRaises(ValueError):
                pak_index(unsafe[:size],len(unsafe))
        bad = bytearray(raw)
        bad[size-4:size] = b'FAIL'
        with self.assertRaises(ValueError):
            pak_index(bytes(bad[:size]),len(bad))

    def test_pak_symlink_guard_and_size_cap(self):
        path = self.root/'res.pak'
        path.write_bytes(pak_fixture({'main.en.mo':b'x'*2048}))
        with mock.patch('ddsaves._engines._linked',return_value=True), self.assertRaises(ValueError):
            selected_members(path,['lang/main.en.mo'])
        with mock.patch('pak_data.LIMIT',1024), self.assertRaises(ValueError):
            selected_members(path,['lang/main.en.mo'])

    def test_generator_languages_verbatim_source_codes_and_hashes(self):
        game = self.root/'game'
        game.mkdir()
        members = {'main.'+code+'.mo':mo_fixture([('fixture','SYNTHETIC-'+language)])
                   for language,code in tables.SOURCES.items()}
        cdb = json.dumps({'sheets':[{'name':'level','lines':[{'id':'Fixture','name':'fixture'}]}]}).encode()
        raw = pak_fixture(members,cdb)
        (game/'res.pak').write_bytes(raw)
        output = self.root/'generated'
        results = tables.generate(game,output)
        self.assertEqual(set(results),set(tables.SOURCES))
        self.assertNotIn('uk',results)
        for language,path in results.items():
            data = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(data['strings']['level.Fixture.name'],'SYNTHETIC-'+language)
            self.assertEqual(data['sources'][0]['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(data['sources'][1]['path'],'lang/main.'+tables.SOURCES[language]+'.mo')
        with self.assertRaises(ValueError):
            tables.generate(game,game/'forbidden')
        self.assertFalse((game/'forbidden').exists())


if __name__ == '__main__':
    unittest.main()
