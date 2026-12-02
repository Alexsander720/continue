"""Synthetic format, safety and real sequential proof tests."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from ddsaves import hades as reader
HERE = Path(__file__).parent
LANGUAGES = ('en','ru','uk','de','es','pt-br','zh-cn')

def fixture(location=b'Location_Home'):
    return b'SGB1'+struct.pack('<IIQI',0,16,0,len(location))+location+struct.pack('<IIIBB',11,2326,0,0,0)


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'Profile1.sav'

    def read(self, raw, **kw):
        self.path.write_bytes(raw)
        return reader.read(self.path, **kw)

    def test_golden_and_private_text(self):
        card=self.read(fixture(),language='en')
        self.assertEqual(card['progress'], {'runs': 11, 'darkness': 2326, 'heat': 0})
        self.assertEqual(card['place'], 'House of Hades')
        self.assertEqual(len(card['facts']),3)
        self.assertNotIn('PRIVATE',json.dumps(card))
        self.assertEqual(card['fact_sources'],{k:k for k in ('runs', 'darkness', 'heat')})

    def test_seven_languages(self):
        for code in LANGUAGES:
            card=self.read(fixture(),language=code)
            self.assertEqual(len(card['facts']),3)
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

    @unittest.skipUnless((HERE/'stages/stage_01_runs11/Profile1.sav').is_file(),'local public saves absent')
    def test_real_stages_and_hashes(self):
        config=json.loads((HERE/'stages.json').read_text())
        self.assertEqual(len(config['stages']),len([(11, 2326, 0), (12, 2713, 0), (13, 2811, 0), (18, 5027, 1), (20, 5666, 0), (28, 7741, 1), (30, 8463, 2)]))
        for row,expected in zip(config['stages'],[(11, 2326, 0), (12, 2713, 0), (13, 2811, 0), (18, 5027, 1), (20, 5666, 0), (28, 7741, 1), (30, 8463, 2)]):
            folder=HERE/row['path']
            for name,digest in row['sha256'].items():
                self.assertEqual(hashlib.sha256((folder/name).read_bytes()).hexdigest(),digest)
            card=reader.read(folder,language='en')
            self.assertEqual(tuple(card['progress'][k] for k in ('runs', 'darkness', 'heat')),expected)

    def test_every_header_truncation_and_invalid_header(self):
        raw=fixture()
        bad=[raw[:n] for n in range(len(raw))]
        bad += [b'BAD!'+raw[4:], raw[:8]+struct.pack('<I',17)+raw[12:], raw[:20]+struct.pack('<I',257)+raw[24:],fixture(b'\xff'), raw[:-1]+b'\x02']
        for payload in bad:
            self.assertEqual(self.read(payload)['facts'],[])

    def test_prefix_only(self):
        self.path.write_bytes(fixture()+b'x'*600_000)
        original=os.read
        requests=[]
        def capture(fd,n):
            requests.append(n)
            return original(fd,n)
        with patch('os.read',side_effect=capture):
            self.assertTrue(reader.read(self.path)['facts'])
        self.assertLessEqual(sum(requests),4096)

    def test_unknown_place_not_exposed(self):
        self.assertIsNone(self.read(fixture(b'PRIVATE'))['place'])
        self.assertNotIn('place',self.read(fixture())['proven'])

    def test_discovery(self):
        home=self.path.parent
        for sub in ('Saved Games/Hades','Saved Games/Hades/Saves'):
            folder=home/sub;folder.mkdir(parents=True,exist_ok=True)
            target=folder/'Profile1.sav';target.write_bytes(fixture())
            (folder/'Profile1.sav.bak1').write_bytes(fixture())
            with patch.dict(os.environ,{'USERPROFILE':str(home)}),patch.object(reader,'proton_user',return_value=[]):
                self.assertEqual(reader.read()['progress']['runs'],11)
            with patch.dict(os.environ,{'USERPROFILE':str(home/'absent')}),patch.object(reader,'proton_user',return_value=[home]):
                self.assertEqual(reader.read()['progress']['runs'],11)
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

    def test_runtime_table_regenerates_from_local_sjson(self):
        import tables
        root=self.path.parent/'game'
        keys=set(tables.LOCATIONS)|set(tables.LABELS.values())|{'DeathArea'}
        for code,suffix in tables.SOURCES.items():
            path=root/f'Content/Game/Text/{suffix}/HelpText.{suffix}.sjson'
            path.parent.mkdir(parents=True)
            path.write_text('Texts = [ /* ignored */ '+''.join('{ Id = '+json.dumps(key)+' DisplayName = "SYNTHETIC" }' for key in sorted(keys))+']')
        data=tables.subset(tables.extract(root))
        self.assertEqual(set(data['locations']),set(tables.LOCATIONS))
        self.assertEqual(data['_source']['fallbacks'],{'uk':'en'})
        self.assertEqual(len(data['_source']['files']),6)
        destination=self.path.parent/'runtime.json'
        tables.write_runtime(data,destination,root)
        self.assertEqual(json.loads(destination.read_text()),data)
        with self.assertRaises(ValueError):
            tables.write_runtime(data,root/'forbidden.json',root)
