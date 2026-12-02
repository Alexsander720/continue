"""Known-answer synthetic tests and independently mapped public save goldens."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from ddsaves import celeste as reader
from ddsaves._common import LANGUAGES, table

ROOT = Path(__file__).parent


def save(berries=7, deaths=407, ticks=70_622_590_000, area='ID="3" Mode="Normal"'):
    return (f'<SaveData><Name>PRIVATE PLAYER</Name><TotalStrawberries>{berries}</TotalStrawberries>'
            f'<TotalDeaths>{deaths}</TotalDeaths><Time>{ticks}</Time><LastArea {area}/></SaveData>').encode()


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "0.celeste"
        self.path.write_bytes(save())

    def card(self, payload=None, **kwargs):
        if payload is not None:
            self.path.write_bytes(payload)
        return reader.read(self.path, **kwargs)

    def assert_empty(self, card):
        self.assertEqual(card['facts'], [])
        self.assertEqual(card['proven'], [])
        self.assertFalse(card.get('source_path'))

    def test_known_values_and_privacy(self):
        card = self.card(language='en')
        self.assertEqual(card['progress'], {'strawberries': 7, 'deaths': 407, 'play_seconds': 7062})
        self.assertEqual(card['place'], 'Celestial Resort')
        self.assertEqual([f['value'] for f in card['facts']], ['7', '407', '1:57:42'])
        self.assertEqual(set(card['proven']), {'place', 'strawberries', 'deaths', 'play_seconds'})
        self.assertEqual(card['field_sources']['play_seconds'], 'SaveData/Time')
        self.assertEqual(card['field_sources']['place'], 'SaveData/LastArea')
        self.assertNotIn('PRIVATE', json.dumps(card))
        self.assertIsNone(card['objective'])
        self.assertIsNone(card['chapter'])
        for fact in card['facts']:
            self.assertIn(card['fact_sources'][fact['id']], card['proven'])

    def test_read_only(self):
        before = (self.path.read_bytes(), self.path.stat().st_mtime_ns)
        self.card()
        self.assertEqual(before, (self.path.read_bytes(), self.path.stat().st_mtime_ns))

    def test_all_languages_and_modes(self):
        source = table('celeste')
        for code in LANGUAGES:
            for mode in ('Normal', 'BSide', 'CSide'):
                with self.subTest(language=code, mode=mode):
                    card = self.card(save(area=f'ID="7" Mode="{mode}"'), language=code)
                    expected = source['areas']['7'][code]
                    if mode != 'Normal':
                        expected += ' · ' + source['modes'][mode][code]
                    self.assertEqual(card['place'], expected)
                    for fact in card['facts']:
                        self.assertEqual(fact['label'], source['labels'][fact['id']][code])
        self.assertEqual(source['_source']['fallbacks'], {'uk': 'en'})
        for section in ('areas', 'modes'):
            for values in source[section].values():
                self.assertEqual(values['uk'], values['en'])

    def test_language_argument_and_environment(self):
        with patch.dict(os.environ, {'CONTINUE_LANG': 'de'}):
            self.assertEqual(self.card()['place'], table('celeste')['areas']['3']['de'])
            self.assertEqual(self.card(language='en')['place'], 'Celestial Resort')
            self.assertEqual(self.card(language='invalid')['place'], 'Celestial Resort')

    def test_missing_unknown_area(self):
        for payload in (save(area='Mode="CSide"'), save(area='ID="999" Mode="Normal"'),
                        save().replace(b'<LastArea ID="3" Mode="Normal"/>', b'')):
            card = self.card(payload)
            self.assertIsNone(card['place'])
            self.assertNotIn('place', card['proven'])
            self.assertEqual(len(card['facts']), 3)

    def test_unknown_mode_does_not_escape(self):
        card = self.card(save(area='ID="7" Mode="PRIVATE"'), language='en')
        self.assertEqual(card['place'], 'The Summit')
        self.assertNotIn('PRIVATE', json.dumps(card))

    def test_zero_values_and_long_hours(self):
        self.assertEqual(self.card(save(0, 0, 0))['facts'][-1]['value'], '0:00:00')
        self.assertEqual(self.card(save(ticks=1_000_000 * 10_000_000))['facts'][-1]['value'], '277:46:40')

    def test_bad_counters_duplicates_and_schema(self):
        bad = [save(berries=v) for v in (-1, 'true', 'NaN', '1.5', '9' * 30)]
        bad += [save().replace(b'<Time>', b'<Time><x/>'),
                save().replace(b'<Time>', b'<Time>0</Time><Time>'),
                save().replace(b'<LastArea ', b'<LastArea/><LastArea '),
                b'<SaveData/>', b'<Other/>', b'{}', b'',
                save().replace(b'<TotalDeaths>407</TotalDeaths>', b'')]
        for raw in bad:
            with self.subTest(raw=raw[:60]):
                self.assert_empty(self.card(raw))

    def test_truncation_and_seeded_fuzz(self):
        raw = save()
        for end in range(len(raw)):
            self.assert_empty(self.card(raw[:end]))
        rng = random.Random(504230)
        for size in (1, 16, 64, 1024, 4096):
            self.assert_empty(self.card(rng.randbytes(size)))

    def test_entities_doctype_and_depth(self):
        for raw in (b'<!DOCTYPE SaveData [<!ENTITY x "boom">]>' + save(),
                    b'<!DOCTYPE SaveData SYSTEM "file:///private">' + save(),
                    b'<SaveData>' + b'<x>' * 65 + b'</x>' * 65 + b'</SaveData>'):
            self.assert_empty(self.card(raw))

    def test_oversized_file(self):
        with self.path.open('wb') as stream:
            stream.truncate(reader.MAX_BYTES + 1)
        self.assert_empty(self.card())

    def test_explicit_save_directory_install_root_and_newest(self):
        self.assertEqual(reader.find(self.root), self.path)
        folder = self.root / 'Saves'
        folder.mkdir()
        other = folder / '1.celeste'
        other.write_bytes(save(9))
        os.utime(self.path, (10, 10))
        os.utime(other, (20, 20))
        self.assertEqual(reader.find(self.root), other)
        self.assertEqual(reader.read(folder)['progress']['strawberries'], 9)
        (folder / 'settings.celeste').write_bytes(save(99))
        self.assertEqual(reader.find(folder), other)

    def test_install_and_native_discovery(self):
        native = self.root / '.local/share/Celeste/Saves'
        native.mkdir(parents=True)
        (native / '0.celeste').write_bytes(save(12))
        with patch.object(reader, 'game_dirs', return_value=[]), patch.object(reader, 'deck_home', return_value=self.root):
            self.assertEqual(reader.read()['progress']['strawberries'], 12)
        with patch.object(reader, 'game_dirs', return_value=[self.root]), patch.object(reader, 'deck_home', return_value=Path('relative')):
            (self.root / 'Saves').mkdir()
            (self.root / 'Saves/0.celeste').write_bytes(save(13))
            self.assertEqual(reader.read()['progress']['strawberries'], 13)

    def test_native_path_is_bound_by_sandbox(self):
        import reader_sandbox
        native = self.root / '.local/share/Celeste/Saves'
        native.mkdir(parents=True)
        with patch.object(reader_sandbox._common, 'deck_home', return_value=self.root):
            self.assertIn(native, reader_sandbox.reader_native_dirs('celeste'))

    def test_symlink_file(self):
        link = self.root / '2.celeste'
        try:
            link.symlink_to(self.path)
        except OSError:
            self.skipTest('host cannot create file symlinks')
        self.assert_empty(reader.read(link))

    def test_symlink_or_junction_parent(self):
        target = self.root / 'real'
        target.mkdir()
        (target / '0.celeste').write_bytes(save())
        link = self.root / 'link'
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                self.skipTest('host cannot create directory symlinks')
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        self.assert_empty(reader.read(link))
        self.assert_empty(reader.read(link / '0.celeste'))

    def test_traversal_and_missing(self):
        self.assert_empty(reader.read(self.root / 'x/../0.celeste'))
        self.assert_empty(reader.read(self.root / 'missing'))

    def test_minimal_table_selection_and_export_parser(self):
        spec = importlib.util.spec_from_file_location('celeste_test_tables', ROOT / 'tables.py')
        tables = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tables)
        def string(text):
            raw = text.encode()
            self.assertLess(len(raw), 128)
            return bytes([len(raw)]) + raw
        import struct
        raw = b''.join(string(v) for v in ('en', 'English', 'icon')) + struct.pack('<i', 1)
        raw += string('font') + struct.pack('<i', 12) + b''.join(string('') for _ in range(3))
        raw += struct.pack('<iii', 0, 0, 1) + string('AREA_0') + string('{markup}') + string('Official')
        self.assertEqual(tables.parse_export(raw), {'AREA_0': 'Official'})
        for end in range(len(raw)):
            with self.assertRaises((ValueError, UnicodeError, IndexError)):
                tables.parse_export(raw[:end])
        with self.assertRaises(ValueError):
            tables.parse_export(raw + b'junk')
        terms = [f'AREA_{i}' for i in range(11)] + ['JOURNAL_MODE_BSIDE', 'JOURNAL_MODE_CSIDE', 'STAT_BERRIES', 'STAT_DEATHS']
        exports = {code: {'strings': dict.fromkeys(terms + ['PRIVATE_DIALOG'], 'Official'), 'sources': []}
                   for code in tables.SOURCES}
        result = tables.select_tables(exports)
        self.assertEqual(len(result['areas']), 11)
        self.assertEqual(len(result['modes']), 2)
        self.assertEqual(len(result['labels']), 3)
        self.assertNotIn('PRIVATE_DIALOG', json.dumps(result))


@unittest.skipUnless((ROOT / 'stages/stage_01_a1d73c4/0.celeste').exists(), 'local public stages absent')
class RealStages(unittest.TestCase):
    def test_primary_known_answers_and_hashes(self):
        expected = [(7, 407, 7062, 'Celestial Resort'), (177, 16281, 213638, 'The Summit · C-SIDE')]
        config = json.loads((ROOT / 'stages.json').read_text('utf8'))
        self.assertEqual(len(config['stages']), 2)
        for stage, (berries, deaths, seconds, place) in zip(config['stages'], expected):
            path = ROOT / stage['path'] / '0.celeste'
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), stage['sha256']['0.celeste'])
            card = reader.read(path, language='en')
            self.assertEqual(card['progress'], {'strawberries': berries, 'deaths': deaths, 'play_seconds': seconds})
            self.assertEqual(card['place'], place)

    @unittest.skipUnless((ROOT / 'stages/crosscheck_keysmash').exists(), 'local cross-check absent')
    def test_separate_crosscheck(self):
        config = json.loads((ROOT / 'stages.json').read_text('utf8'))
        expected = [(104, 13983, 183659), (104, 14557, 189171), (104, 15455, 197350)]
        self.assertEqual(len(config['cross_checks']), 3)
        for stage, (berries, deaths, seconds) in zip(config['cross_checks'], expected):
            path = ROOT / stage['path'] / '0.celeste'
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), stage['sha256']['0.celeste'])
            self.assertEqual(reader.read(path)['progress'], {'strawberries': berries, 'deaths': deaths, 'play_seconds': seconds})


if __name__ == '__main__':
    unittest.main()
