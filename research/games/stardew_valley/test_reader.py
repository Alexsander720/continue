"""Synthetic XML/XNB/LZX tests; none count as playthrough-stage proof."""
import json
from pathlib import Path
import struct
import unittest
from unittest import mock
from reader import read, decode
from safe_data import SaveFormatError
from test_support import SafetyTests
import tables
from xnb import Bits, Huffman, LZX16, string_dictionary, xnb_body


def varint(number):
    out = bytearray()
    while number >= 128:
        out.append((number & 127) | 128)
        number >>= 7
    return bytes(out) + bytes([number])


def string(value):
    raw = value.encode('utf8')
    return varint(len(raw)) + raw


def dictionary_body(entries):
    readers = ['Microsoft.Xna.Framework.Content.DictionaryReader\x602[[System.String],[System.String]]',
               'Microsoft.Xna.Framework.Content.StringReader']
    body = b'\x02' + b''.join(string(r) + b'\0'*4 for r in readers)
    body += b'\x00\x01' + struct.pack('<I', len(entries))
    for key, value in entries:
        body += b'\x02' + string(key) + b'\x02' + string(value)
    return body


class BitWriter:
    def __init__(self):
        self.bits = ''

    def write(self, value, count):
        self.bits += format(value, '0' + str(count) + 'b')

    def finish(self):
        bits = self.bits + '0' * ((-len(self.bits)) % 16)
        return b''.join(struct.pack('<H', int(bits[i:i+16], 2)) for i in range(0, len(bits), 16))


def lzx_uncompressed(data, first=True):
    bits = BitWriter()
    if first:
        bits.write(0, 1)
    bits.write(3, 3)
    bits.write(len(data) >> 8, 16)
    bits.write(len(data) & 255, 8)
    return bits.finish() + struct.pack('<3I', 1, 1, 1) + data


def lzx_literal_frame(data, kind=1, repeat_last=False):
    bits = BitWriter()
    bits.write(0, 1)
    bits.write(kind, 3)
    size = len(data) + (2 if repeat_last else 0)
    bits.write(size >> 8, 16)
    bits.write(size & 255, 8)
    if kind == 2:
        for _ in range(8):
            bits.write(3, 3)
    for count, delta in [(256,8), (256,8), (249,0)]:
        for _ in range(20):
            bits.write(5,4)
        for _ in range(count):
            bits.write(delta,5)
    for value in data:
        bits.write(value,9)
    if repeat_last:
        bits.write(256,9)
    return bits.finish()


def xnb_fixture(entries, compressed=False):
    body = dictionary_body(entries)
    if compressed:
        frame = lzx_uncompressed(body)
        payload = struct.pack('<I',len(body)) + b'\xff' + len(body).to_bytes(2,'big') + len(frame).to_bytes(2,'big') + frame + b'\0'*5
    else:
        payload = body
    return b'XNBw\x05' + bytes([0x80 if compressed else 0]) + struct.pack('<I',10+len(payload)) + payload


class ReaderTests(SafetyTests, unittest.TestCase):
    slug, filename = 'stardew_valley', 'Fixture_100'
    valid = (b'<?xml version="1.0"?><SaveGame><player><name>SYNTHETIC_PRIVATE</name></player>'
             b'<year>2</year><dayOfMonth>13</dayOfMonth><currentSeason>spring</currentSeason>'
             b'<mine_lowestLevelReached>87</mine_lowestLevelReached><goldenWalnutsFound>9</goldenWalnutsFound>'
             b'<miniShippingBinsObtained>2</miniShippingBinsObtained></SaveGame>')
    expected = {'year':2,'dayOfMonth':13,'currentSeason':'spring','mine_lowestLevelReached':87,
                'goldenWalnutsFound':9,'miniShippingBinsObtained':2}

    def test_save_folder_and_saves_root(self):
        self.path.rename(self.root / 'temporary')
        farm = self.root / self.filename
        farm.mkdir()
        (self.root / 'temporary').rename(farm / self.filename)
        self.assertEqual(read(farm)['progress'], self.expected)
        self.assertEqual(read(self.root)['progress'], self.expected)

    def test_multiple_farms_are_ambiguous(self):
        self.path.unlink()
        for name in ('Farm_1','Farm_2'):
            folder = self.root / name
            folder.mkdir()
            (folder / name).write_bytes(self.valid)
        self.assertEqual(read(self.root)['progress'], {})

    def test_invalid_xml_scalars_and_metadata_file(self):
        for element in ('<year>-1</year>', '<dayOfMonth>true</dayOfMonth>',
                        '<year>2147483648</year>', '<year>1</year><year>2</year>',
                        '<currentSeason><x>spring</x></currentSeason>',
                        '<currentSeason>invalid/identifier</currentSeason>'):
            self.path.write_bytes(('<SaveGame>'+element+'</SaveGame>').encode())
            self.assertEqual(read(self.path)['progress'], {})
        self.path.write_bytes(b'<Farmer><year>1</year></Farmer>')
        self.assertEqual(read(self.path)['progress'], {})

    def test_xml_hostile_declarations_and_depth(self):
        for raw in (b'<!DOCTYPE SaveGame [<!ENTITY x "7">]><SaveGame><year>&x;</year></SaveGame>',
                    b'<SaveGame>'+b'<x>'*65+b'</x>'*65+b'</SaveGame>'):
            with self.assertRaises(ValueError):
                decode(raw)

    def test_absent_expat_is_contained(self):
        with mock.patch.dict('sys.modules', {'pyexpat': None}):
            self.assertEqual(read(self.path)['progress'], {})

    def test_proton_roaming_and_native_discovery(self):
        prefix = self.root / 'prefix'
        saves = prefix / 'AppData/Roaming/StardewValley/Saves'
        folder = saves / self.filename
        folder.mkdir(parents=True)
        self.path.rename(folder / self.filename)
        with mock.patch.dict('os.environ', {'APPDATA': ''}), \
             mock.patch('reader._common.proton_user', return_value=[prefix]) as helper, \
             mock.patch('reader._common.deck_home', return_value=self.root / 'unused'):
            self.assertEqual(read()['progress'], self.expected)
            helper.assert_called_once_with(413150)

    def test_xnb_plain_and_lzx_dictionary(self):
        entries = [('fixture','SYNTHETIC-\u0416'),('other','SYNTHETIC-2')]
        for compressed in (False,True):
            raw = xnb_fixture(entries,compressed)
            self.assertEqual(string_dictionary(raw), dict(entries))
            for end in range(len(raw)):
                with self.subTest(compressed=compressed,end=end), self.assertRaises(ValueError):
                    string_dictionary(raw[:end])

    def test_xnb_headers_size_flags_and_duplicate_keys(self):
        raw = xnb_fixture([('a','b')])
        malformed = [raw+b'x', b'bad'+raw[3:], raw[:4]+b'\x04'+raw[5:],
                     raw[:5]+b'\x40'+raw[6:], xnb_fixture([('a','b'),('a','c')])]
        for data in malformed:
            with self.assertRaises(ValueError):
                string_dictionary(data)
        compressed = bytearray(xnb_fixture([('a','b')],True))
        struct.pack_into('<I',compressed,10,64*1024*1024+1)
        with self.assertRaises(ValueError):
            string_dictionary(bytes(compressed))

    def test_lzx_verbatim_aligned_and_repeated_match(self):
        for kind in (1,2):
            frame = lzx_literal_frame(b'SYNTHETIC', kind)
            self.assertEqual(LZX16().frame(frame,9), b'SYNTHETIC')
            frame = lzx_literal_frame(b'abc', kind, repeat_last=True)
            self.assertEqual(LZX16().frame(frame,5), b'abccc')

    def test_lzx_multiple_frames(self):
        decoder = LZX16()
        self.assertEqual(decoder.frame(lzx_uncompressed(b'abcd'),4),b'abcd')
        self.assertEqual(decoder.frame(lzx_uncompressed(b'efgh',first=False),4),b'efgh')

    def test_lzx_invalid_huffman_intel_and_block(self):
        with self.assertRaises(ValueError):
            Huffman([1,1,1])
        with self.assertRaises(ValueError):
            LZX16().frame(b'\0\x80',1)
        with self.assertRaises(ValueError):
            LZX16().frame(b'\0\0'*8,1)
        with self.assertRaises(ValueError):
            LZX16().frame(b'\xff'*8,32769)

    def test_generator_six_languages_and_source_hashes(self):
        game = self.root / 'game'
        sources = game / 'Content/Strings'
        sources.mkdir(parents=True)
        for language, code in tables.SOURCES.items():
            name = 'UI' + ('.'+code if code else '') + '.xnb'
            (sources / name).write_bytes(xnb_fixture([('fixture','SYNTHETIC-'+language)],True))
        output = self.root / 'generated'
        results = tables.generate(game,output)
        self.assertEqual(set(results), set(tables.SOURCES))
        self.assertNotIn('uk', results)
        for language,path in results.items():
            data = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(data['strings']['UI.fixture'],'SYNTHETIC-'+language)
            self.assertEqual(len(data['sources'][0]['sha256']),64)
        with self.assertRaises(ValueError):
            tables.generate(game,game/'forbidden')
        self.assertFalse((game/'forbidden').exists())


if __name__ == '__main__':
    unittest.main()
