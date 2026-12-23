"""Synthetic format, safety and real sequential proof tests."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from ddsaves import stardew_valley as reader
HERE = Path(__file__).parent
LANGUAGES = ('en','ru','uk','de','es','pt-br','zh-cn')

def fixture(day=17,gold=1477,ms=12514352,season=0,year=1):
    return (f'<Farmer><name>PRIVATE</name><farmName>PRIVATE</farmName><favoriteThing>PRIVATE</favoriteThing><yearForSaveGame>{year}</yearForSaveGame><seasonForSaveGame>{season}</seasonForSaveGame><dayOfMonthForSaveGame>{day}</dayOfMonthForSaveGame><money>{gold}</money><millisecondsPlayed>{ms}</millisecondsPlayed></Farmer>').encode()


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'SaveGameInfo'

    def read(self, raw, **kw):
        self.path.write_bytes(raw)
        return reader.read(self.path, **kw)

    def test_golden_and_private_text(self):
        card=self.read(fixture(),language='en')
        self.assertEqual(card['progress'], {'day': 17, 'gold': 1477, 'play_seconds': 12514, 'year': 1})
        self.assertEqual(card['place'], 'Spring 17')
        self.assertEqual([f['id'] for f in card['facts']],['gold'])  # the day is the title of the card
        self.assertNotIn('PRIVATE',json.dumps(card))
        self.assertEqual(card['fact_sources'],{'gold':'gold'})

    def test_seven_languages(self):
        for code in LANGUAGES:
            card=self.read(fixture(),language=code)
            self.assertEqual(len(card['facts']),1)
            self.assertTrue(card['place'])
            if code not in ('ru','uk'):
                for fact in card['facts']:
                    self.assertNotRegex(fact['label'],r'[\u0400-\u052f]')
        self.assertEqual(self.read(fixture(),language='uk')['place'],self.read(fixture(),language='en')['place'])

    def test_symlink_file_and_parent(self):
        self.path.write_bytes(fixture())
        link=self.path.parent/'linked'
        try:
            link.symlink_to(self.path)
        except OSError:
            self.skipTest('symlink privilege unavailable')
        self.assertEqual(reader.read(link)['facts'],[])
        link.unlink();link.symlink_to(self.path.parent,target_is_directory=True)
        self.assertEqual(reader.read(link/self.path.name)['facts'],[])

    @unittest.skipUnless((HERE/'stages/stage_01_8185606_SaveGameInfo_old/SaveGameInfo').is_file(),'local public saves absent')
    def test_real_stages_and_hashes(self):
        config=json.loads((HERE/'stages.json').read_text())
        self.assertEqual(len(config['stages']),len([(17, 1477, 12514), (18, 3549, 13239)]))
        for row,expected in zip(config['stages'],[(17, 1477, 12514), (18, 3549, 13239)]):
            folder=HERE/row['path']
            for name,digest in row['sha256'].items():
                self.assertEqual(hashlib.sha256((folder/name).read_bytes()).hexdigest(),digest)
            card=reader.read(folder,language='en')
            self.assertEqual(tuple(card['progress'][k] for k in ('day', 'gold', 'play_seconds')),expected)

    def test_invalid_and_oversize_xml(self):
        bad=[b'<no/>',b'<Farmer>',fixture(day=0),fixture(day=29),fixture(gold=-1),fixture(ms=-1),fixture(season=4),fixture(year=0),b'x'*(2*1024*1024+1),fixture().replace(b'</Farmer>',b'<money>12</money></Farmer>'),fixture().replace(b'>1477<',b'><nested/>1477<'), b'<!DOCTYPE Farmer [<!ENTITY x "123">]>'+fixture().replace(b'1477',b'&x;')]
        for raw in bad:
            self.assertEqual(self.read(raw)['facts'],[])

    def test_full_save(self):
        raw=b'<SaveGame><year>2</year><currentSeason>fall</currentSeason><dayOfMonth>2</dayOfMonth><player><money>164870</money><millisecondsPlayed>135153680</millisecondsPlayed></player></SaveGame>'
        self.assertEqual(self.read(raw,language='en')['place'],'Fall 2')

    def test_discovery(self):
        home=self.path.parent
        for sub,platform in [('StardewValley/Saves','windows'),('AppData/Roaming/StardewValley/Saves','proton'),('.config/StardewValley/Saves','native')]:
            folder=home/sub/'Farm_123';folder.mkdir(parents=True)
            target=folder/'SaveGameInfo';target.write_bytes(fixture())
            with patch.dict(os.environ,{'APPDATA':str(home) if platform=='windows' else str(home/'absent')}),patch.object(reader,'proton_user',return_value=[home] if platform=='proton' else []),patch.object(reader,'deck_home',return_value=home if platform=='native' else home/'absent'):
                self.assertEqual(reader.read()['progress']['gold'],1477)
                self.assertEqual(reader.read(folder)['progress']['day'],17)
            target.unlink()


    def test_source_save_unchanged(self):
        raw=fixture();self.path.write_bytes(raw)
        reader.read(self.path)
        self.assertEqual(self.path.read_bytes(),raw)

    @unittest.skipUnless(os.name=='nt','Windows junction test')
    def test_windows_junction_parent_rejected(self):
        import _winapi
        target=self.path.parent/'target';target.mkdir()
        (target/self.path.name).write_bytes(fixture())
        link=self.path.parent/'junction'
        _winapi.CreateJunction(str(target),str(link))
        self.addCleanup(link.rmdir)
        self.assertEqual(reader.read(link/self.path.name)['facts'],[])
        self.assertEqual(reader.read(link)['facts'],[])

    @unittest.skipUnless((HERE/'stages/crosscheck_cylon').is_dir(),'local cross-check absent')
    def test_cylon_crosscheck_domain_and_balance(self):
        folder=HERE/'stages/crosscheck_cylon'
        old=folder/'Cylon_154554063_SaveGameInfo_old/SaveGameInfo'
        current=folder/'Cylon_154554063_SaveGameInfo/SaveGameInfo'
        self.assertEqual(reader.read(old)['facts'],[])  # Raw day 29 is invalid.
        card=reader.read(current,language='en')
        self.assertEqual(card['place'],'Fall 2')
        self.assertEqual(card['progress'],dict(year=2,day=2,gold=164870,play_seconds=135153))

    def test_native_directory_is_declared_for_runtime_sandbox(self):
        import reader_sandbox
        home=self.path.parent
        folder=home/'.config/StardewValley/Saves';folder.mkdir(parents=True)
        with patch.object(reader_sandbox._common,'deck_home',return_value=home):
            self.assertEqual(reader_sandbox.reader_native_dirs('stardew_valley'),[folder])


import tables
from xnb import Huffman, LZX16, string_dictionary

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



class TablesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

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


    def test_runtime_subset_regeneration(self):
        game=self.root/'game';assets=game/'Content/Strings';assets.mkdir(parents=True)
        for code,suffix in tables.SOURCES.items():
            name='StringsFromCSFiles'+('.'+suffix if suffix else '')+'.xnb'
            entries=[('Utility.cs.'+str(5680+i),'SYNTHETIC-'+str(i)) for i in range(4)]+[('Debris.cs.624','SYNTHETIC-GOLD')]
            (assets/name).write_bytes(xnb_fixture(entries,True))
        paths=tables.generate(game,self.root/'extracted')
        extracted={code:json.loads(path.read_text()) for code,path in paths.items()}
        destination=self.root/'runtime.json'
        tables.write_runtime(extracted,destination,game)
        data=json.loads(destination.read_text())
        self.assertEqual(set(data),{'seasons','labels','_source'})
        self.assertEqual(data['seasons']['0']['uk'],data['seasons']['0']['en'])
        self.assertEqual(len(data['_source']['files']),6)
        with self.assertRaises(ValueError):
            tables.write_runtime(extracted,game/'forbidden.json',game)
