"""Bounded HXS, real-stage goldens, discovery, privacy and asset-generator tests."""
import hashlib
import json
from pathlib import Path
import struct
import unittest
from unittest import mock
from pak_data import mo_strings, pak_index, selected_members
from reader import read
from safe_data import SaveFormatError
import tempfile
import zlib
import os
from ddsaves import dead_cells as runtime
from ddsaves._common import LANGUAGES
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


class AssetGeneratorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'user_0.dat'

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



# Synthetic writer is deliberately independent of the runtime interpreter.
def integer(value):
    return bytes([value]) if 0 <= value < 128 else b'\x80' + struct.pack('<i', value)


def string(value):
    return b'\0' if value is None else integer(len(value.encode()) + 1) + value.encode()


def schema(names, types):
    return b'\x01' + integer(len(names)+1) + b''.join(string(n) for n in names) + integer(len(types)+1) + b''.join(types)


def envelope(user_segment, extra=b''):
    payload = struct.pack('<I',len(user_segment)) + user_segment
    payload += struct.pack('<I',0)*2 + struct.pack('<I',8) + b'\0'*8 + extra
    return b'\xde\xad\xce\x11\x01' + b'0'*40 + b'2018-08-06' + struct.pack('<I',79) + zlib.compress(payload)


def fixture(runs=7, cells=191, gold=54321, reverse=False, user_id=1234567):
    fields = [('runs',runs),('cellsEarned',cells),('goldEarned',gold),('runsCompleted',0)]
    if reverse:
        fields.reverse()
    schemas = [
        ('User',schema(['userId','bossRuneActivated','userStats'],[b'\x01',b'\x01',b'\x06'+string('UserStats')])),
        ('UserStats',schema([k for k,v in fields],[b'\x01']*len(fields))),
    ]
    header = string('HXS') + b'\x01'
    for index,(name,body) in enumerate(schemas):
        header += string(name) + struct.pack('>H',index) + struct.pack('<I',zlib.crc32(b'\0'+body))
    schema_bytes = b''.join(integer(index+1000)+body for index,(_,body) in enumerate(schemas))
    header += b'\0' + integer(len(schema_bytes)) + schema_bytes
    root = integer(1) + integer(user_id) + integer(0) + integer(2) + b''.join(integer(v) for k,v in fields)
    return envelope(header+root)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/'user_0.dat'
        self.valid = fixture()
        self.path.write_bytes(self.valid)

    def test_synthetic_schema_names_and_field_order(self):
        for reverse in (False, True):
            self.path.write_bytes(fixture(reverse=reverse))
            card = read(self.path)
            self.assertEqual(card['progress'],{'runs':7,'cells_earned':191,'gold_earned':54321})
            self.assertEqual(card['proven'],list(card['progress']))
            self.assertEqual(card['fact_sources'],{k:k for k in card['progress']})
            for key in ('place','chapter','objective'):
                self.assertIsNone(card[key])
            self.assertNotIn('1234567',json.dumps(card))
            self.assertNotIn('userId',json.dumps(card))
            self.assertEqual(self.path.read_bytes(),fixture(reverse=reverse))

    def test_seven_languages(self):
        import re
        for code in LANGUAGES:
            card=read(self.path,language=code)
            self.assertEqual(len(card['facts']),3)
            for fact in card['facts']:
                self.assertTrue(fact['label'].strip())
                if code not in ('ru','uk'):
                    self.assertIsNone(re.search('[\u0400-\u052f]',fact['label']))
        self.assertEqual(read(self.path,language='invalid')['facts'],read(self.path,language='en')['facts'])

    def test_all_truncated_prefixes(self):
        for end in range(len(self.valid)):
            self.path.write_bytes(self.valid[:end])
            self.assertEqual(read(self.path)['facts'],[],end)

    def test_bad_magic_version_date_checksum_and_extra_stream(self):
        data = bytearray(self.valid)
        cases = [b'',b'{}',b'bad!'+self.valid[4:],self.valid+b'junk',self.valid+zlib.compress(b'junk')]
        for index in (4,45,len(data)-1):
            bad=bytearray(data);bad[index]^=255;cases.append(bytes(bad))
        # A correct zlib checksum cannot rescue an invalid HXS schema checksum.
        payload=bytearray(zlib.decompress(self.valid[59:]));payload[24]^=1
        cases.append(self.valid[:59]+zlib.compress(payload))
        for raw in cases:
            self.path.write_bytes(raw)
            self.assertEqual(read(self.path)['facts'],[])

    def test_complexity_and_length_bounds(self):
        for raw in (string('HXS')+b'\x01\0'+integer(2**31-1),
                    string('HXS')+b'\x01'+integer(2**31-1)):
            self.path.write_bytes(envelope(raw));self.assertEqual(read(self.path)['facts'],[])
        with self.assertRaises(ValueError):
            runtime.HXS(b'\x09'*60+b'\x01').descriptor()
        with self.assertRaises(ValueError):
            runtime.HXS(integer(100001)).value((9,(1,)))
        with self.assertRaises(ValueError):
            runtime.HXS(b'\xff').descriptor()
        with self.assertRaises(ValueError):
            runtime.HXS(b'\x02').boolean()

    def test_negative_counters(self):
        for kwargs in ({'runs':-1},{'cells':-1},{'gold':-1}):
            self.path.write_bytes(fixture(**kwargs));self.assertEqual(read(self.path)['facts'],[])

    def test_compressed_and_decompressed_limits(self):
        with self.path.open('wb') as stream:
            stream.truncate(runtime.MAX_COMPRESSED+60)
        self.assertEqual(read(self.path)['facts'],[])
        self.path.write_bytes(self.valid[:59]+zlib.compress(b'\0'*(runtime.MAX_DECOMPRESSED+1)))
        self.assertEqual(read(self.path)['facts'],[])

    def test_links_and_traversal(self):
        with mock.patch('ddsaves._engines._linked',return_value=True):
            self.assertEqual(read(self.path)['facts'],[])
        with mock.patch.object(runtime,'_unsafe',return_value=True):
            self.assertEqual(read(self.root)['facts'],[])
        self.assertEqual(read(self.root/'child'/'..'/'user_0.dat')['facts'],[])
        link=self.root/'linked'
        try:
            link.symlink_to(self.root,target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                self.skipTest('host cannot create directory links')
            import _winapi
            _winapi.CreateJunction(str(self.root),str(link))
        try:
            self.assertEqual(read(link/'user_0.dat')['facts'],[])
        finally:
            if os.name=='nt' and not link.is_symlink():
                os.rmdir(link)
            else:
                link.unlink()

    def test_discovery_explicit_and_automatic(self):
        self.assertEqual(runtime.find(self.root),self.path)
        installation=self.root/'Dead Cells';local=installation/'save';local.mkdir(parents=True)
        target=local/'user_2.dat';target.write_bytes(self.valid)
        self.assertEqual(runtime.find(installation),target)
        with mock.patch.object(runtime,'game_dirs',return_value=[installation]),mock.patch.object(runtime,'steam_userdata',return_value=[]):
            self.assertEqual(runtime.find(),target)
        with mock.patch.object(runtime,'game_dirs',return_value=[]),mock.patch.object(runtime,'steam_userdata',return_value=[self.root]) as cloud:
            self.assertEqual(runtime.find(),self.path)
            cloud.assert_called_once_with(588650,'remote')
        for path in (42,self.root/'missing',self.root/'wrong.dat'):
            self.assertEqual(read(path)['facts'],[])


STAGES=Path(__file__).parent/'stages'
GOLDEN=[(5,164,48634),(8,282,144951),(12,501,190858),(21,785,252865),
        (26,947,287184),(34,1374,380998),(38,1623,450896)]


@unittest.skipUnless(all((STAGES/f'stage_{i:02}'/'user_0.dat').is_file() for i in range(1,8)),
                     'real public snapshots are intentionally gitignored')
class RealStageTests(unittest.TestCase):
    def test_seven_real_goldens_hashes_and_immutable_sources(self):
        config=json.loads((STAGES.parent/'stages.json').read_text(encoding='utf-8'))
        for index,expected in enumerate(GOLDEN,1):
            path=STAGES/f'stage_{index:02}'/'user_0.dat';raw=path.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),config['stages'][index-1]['sha256']['user_0.dat'])
            # Independent byte-level corroboration of first nine UserStats ints:
            # runs, scoringRuns, runsCompleted, gold peak, cell peak, teleports,
            # goldEarned, goldSpent, cellsEarned. Exact sequence is in proof.md.
            prefix=STATS_PREFIXES[index-1]
            payload=zlib.decompress(raw[59:])
            payload=payload[4:4+struct.unpack_from('<I',payload)[0]]
            self.assertEqual(payload.count(b''.join(integer(n) for n in prefix)),1)
            for code in LANGUAGES:
                card=read(path,language=code)
                self.assertEqual(tuple(card['progress'][k] for k in ('runs','cells_earned','gold_earned')),expected)
                self.assertEqual({f['id'] for f in card['facts']},{'runs','cells_earned','gold_earned'})
            self.assertEqual(raw,path.read_bytes())

    def test_profile_continuity_and_all_cumulative_stats(self):
        previous=None;identity=None
        for index in range(1,8):
            user=runtime._decode((STAGES/f'stage_{index:02}'/'user_0.dat').read_bytes())
            if identity is not None:
                self.assertTrue(identity==user['userId'],'profile identity must match; never print it')
            identity=user['userId']
            self.assertEqual(user['bossRuneActivated'],0)
            stats=user['userStats'];self.assertEqual(stats['runsCompleted'],0)
            if previous:
                for key,value in stats.items():
                    if type(value) is int:
                        self.assertGreaterEqual(value,previous[key],key)
                for collection in ('biomes','monsters'):
                    before={x['id']:x for x in previous[collection]};after={x['id']:x for x in stats[collection]}
                    self.assertTrue(before.keys()<=after.keys())
                    for key,fields in before.items():
                        for field,value in fields.items():
                            if type(value) is int:
                                self.assertGreaterEqual(after[key][field],value,(collection,key,field))
            previous=stats


STATS_PREFIXES=[
 (5,1,0,15402,33,8,48634,34290,164),
 (8,1,0,78174,34,26,144951,79344,282),
 (12,1,0,78174,35,61,190858,121428,501),
 (21,1,0,78174,37,92,252865,172678,785),
 (26,1,0,78174,37,112,287184,208102,947),
 (34,1,0,78174,49,158,380998,273440,1374),
 (38,1,0,78174,49,187,450896,339062,1623),
]

if __name__=='__main__':
    unittest.main()
