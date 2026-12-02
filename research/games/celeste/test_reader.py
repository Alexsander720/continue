"""Synthetic structure tests; not sequential playthrough proof."""
import json
from pathlib import Path
import struct
import unittest
from unittest import mock
from reader import read, decode
from safe_data import SaveFormatError, xml_tree
from test_support import SafetyTests
import tables


def export_fixture(entries):
    def string(value):
        raw = value.encode('utf8')
        size, encoded = len(raw), bytearray()
        while size >= 128:
            encoded.append((size & 127) | 128)
            size >>= 7
        return bytes(encoded) + bytes([size]) + raw
    raw = b''.join(string(s) for s in ('fixture', 'SYNTHETIC', 'fixture.png'))
    raw += struct.pack('<i', 0) + string('fixture-font') + struct.pack('<f', 1)
    raw += b''.join(string(s) for s in ('', ',', '.')) + struct.pack('<iii', 0, 0, len(entries))
    for key, value in entries.items():
        raw += string(key) + string('{n}' + value) + string(value)
    return raw


class ReaderTests(SafetyTests, unittest.TestCase):
    slug, filename = 'celeste', '0.celeste'
    valid = (b'<?xml version="1.0"?><SaveData><Name>SYNTHETIC_PRIVATE</Name>'
             b'<Time>123456789</Time><TotalDeaths>7</TotalDeaths>'
             b'<TotalStrawberries>3</TotalStrawberries><TotalGoldenStrawberries>1</TotalGoldenStrawberries>'
             b'<TotalJumps>80</TotalJumps><TotalWallJumps>12</TotalWallJumps><TotalDashes>19</TotalDashes>'
             b'<UnlockedAreas>2</UnlockedAreas><LastArea ID="1" Mode="BSide" /></SaveData>')
    expected = {'Time': 123456789, 'TotalDeaths': 7, 'TotalStrawberries': 3,
                'TotalGoldenStrawberries': 1, 'TotalJumps': 80, 'TotalWallJumps': 12,
                'TotalDashes': 19, 'UnlockedAreas': 2, 'LastArea.ID': 1, 'LastArea.Mode': 'BSide'}

    def test_directory_and_install_root(self):
        self.assertEqual(read(self.root)['progress'], self.expected)
        saves = self.root / 'Saves'
        saves.mkdir()
        self.path.rename(saves / self.filename)
        self.assertEqual(read(self.root)['progress'], self.expected)

    def test_ambiguous_slots(self):
        (self.root / '1.celeste').write_bytes(self.valid)
        self.assertEqual(read(self.root)['progress'], {})

    def test_invalid_scalars_and_nested_spoofing(self):
        for element in ('<TotalDeaths>-1</TotalDeaths>', '<Time>nan</Time>',
                        '<TotalDeaths>2147483648</TotalDeaths>',
                        '<Time>9223372036854775808</Time>',
                        '<Time><value>1</value></Time>',
                        '<TotalDeaths>1</TotalDeaths><TotalDeaths>2</TotalDeaths>',
                        '<LastArea ID="x"/>', '<LastArea Mode="fake"/>'):
            self.path.write_bytes(('<SaveData>' + element + '</SaveData>').encode())
            with self.subTest(element=element):
                self.assertEqual(read(self.path)['progress'], {})
        self.path.write_bytes(b'<SaveData><unrelated><TotalDeaths>99</TotalDeaths></unrelated></SaveData>')
        self.assertEqual(read(self.path)['progress'], {})

    def test_xml_dtd_entities_depth_and_nodes(self):
        payloads = [b'<!DOCTYPE SaveData [<!ENTITY x "123">]><SaveData><Time>&x;</Time></SaveData>',
                    b'<!DOCTYPE SaveData SYSTEM "file:///missing"><SaveData/>',
                    b'<SaveData>' + b'<x>'*65 + b'</x>'*65 + b'</SaveData>',
                    b'<SaveData>' + b'<x/>'*100001 + b'</SaveData>']
        for raw in payloads:
            with self.assertRaises(SaveFormatError):
                decode(raw)

    def test_missing_expat_is_contained(self):
        with mock.patch.dict('sys.modules', {'pyexpat': None}):
            self.assertEqual(read(self.path)['progress'], {})

    def test_utf16_and_namespaces(self):
        xml = '<SaveData xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><Time>9</Time></SaveData>'
        self.assertEqual(decode(xml.encode('utf16')), {'Time': 9})

    def test_export_parser_and_malformed_lengths(self):
        raw = export_fixture({'fixture': 'SYNTHETIC-\u0416'})
        self.assertEqual(tables.parse_export(raw), {'fixture': 'SYNTHETIC-\u0416'})
        for data in (raw[:-1], raw+b'x', b'\xff'*8):
            with self.assertRaises((ValueError, UnicodeError)):
                tables.parse_export(data)

    def test_generator_six_languages_provenance_and_no_uk(self):
        source = self.root / 'game'
        dialog = source / 'Content/Dialog'
        dialog.mkdir(parents=True)
        output = self.root / 'generated'
        for language, name in tables.SOURCES.items():
            (dialog / (name + '.txt.export')).write_bytes(export_fixture({'fixture': 'SYNTHETIC-' + language}))
        generated = tables.generate(source, output)
        self.assertEqual(set(generated), {'en','ru','de','es','pt-br','zh-cn'})
        self.assertFalse((output / 'celeste.uk.json').exists())
        for language, path in generated.items():
            data = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(data['strings']['fixture'], 'SYNTHETIC-' + language)
            self.assertEqual(len(data['sources'][0]['sha256']), 64)
            self.assertFalse(Path(data['sources'][0]['path']).is_absolute())
        with self.assertRaises(ValueError):
            tables.generate(source, source / 'forbidden-output')
        self.assertFalse((source / 'forbidden-output').exists())

    def test_game_discovery_uses_shared_helper(self):
        saves = self.root / 'Saves'
        saves.mkdir()
        self.path.rename(saves / self.filename)
        with mock.patch('reader._common.game_dirs', return_value=[self.root]) as helper:
            self.assertEqual(read()['progress'], self.expected)
            helper.assert_called_once_with('Celeste')


if __name__ == '__main__':
    unittest.main()
