"""Metadata schema, safety, localization and independently mapped local goldens."""
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from ddsaves import cyberpunk2077 as reader
from ddsaves._common import LANGUAGES, table

ROOT = Path(__file__).parent


def metadata(**changes):
    md = {'level': 20.0, 'streetCred': 35.0, 'finishedQuests': 'one two\nthree',
          'playTime': 72930.3364244, 'lifePath': 'StreetKid', 'difficulty': 'Easy',
          'userName': 'PRIVATE PLAYER', 'debugString': 'PRIVATE DEBUG', 'trackedQuest': 'LocKey#123'}
    md.update(changes)
    return json.dumps({'Data': {'metadata': md}}).encode()


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / 'metadata.9.json'
        self.path.write_bytes(metadata())

    def card(self, raw=None, **kwargs):
        if raw is not None:
            self.path.write_bytes(raw)
        return reader.read(self.path, **kwargs)

    def assert_empty(self, card):
        self.assertEqual(card['facts'], [])
        self.assertEqual(card['proven'], [])
        self.assertFalse(card.get('source_path'))

    def test_known_values_and_privacy(self):
        card = self.card(language='en')
        self.assertEqual(card['progress'], {'level': 20, 'street_cred': 35, 'finished_quests': 3, 'play_seconds': 72930})
        self.assertEqual([f['value'] for f in card['facts']], ['20', '35', '3'])
        for key in ('place', 'chapter', 'objective'):
            self.assertIsNone(card[key])
        for value in ('PRIVATE', 'LocKey', 'StreetKid', 'Easy'):
            self.assertNotIn(value, json.dumps(card))
        self.assertEqual(card['unproven'], ['life_path', 'difficulty'])
        self.assertEqual(card['field_sources']['play_seconds'], 'Data/metadata/playTime')
        for fact in card['facts']:
            self.assertIn(card['fact_sources'][fact['id']], card['proven'])

    def test_read_only_and_never_reads_world_save(self):
        (self.root / 'sav.dat').write_bytes(b'not parsed')
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        original = reader.bounded_read_bytes
        opened = []
        def checked(path, **kwargs):
            opened.append(Path(path).name)
            return original(path, **kwargs)
        with patch.object(reader, 'bounded_read_bytes', side_effect=checked):
            self.assertTrue(reader.read(self.root)['facts'])
            self.assert_empty(reader.read(self.root / 'sav.dat'))
        self.assertEqual(opened, ['metadata.9.json'])
        self.assertEqual(before, (self.path.read_bytes(), self.path.stat().st_mtime_ns))

    def test_picture_of_the_slot_is_named_but_not_opened(self):
        self.assertNotIn('save_picture', self.card())
        picture = self.root / 'screenshot.png'
        picture.mkdir()
        self.assertNotIn('save_picture', self.card())
        picture.rmdir()
        picture.write_bytes(b'not read here')
        with patch.object(reader, 'bounded_read_bytes', wraps=reader.bounded_read_bytes) as opened:
            self.assertEqual(self.card()['save_picture'], str(picture))
        self.assertEqual([Path(call.args[0]).name for call in opened.call_args_list], ['metadata.9.json'])
        self.assert_empty(self.card(b'{}'))
        self.assertNotIn('save_picture', self.card(b'{}'))

    def test_all_seven_languages(self):
        labels = table('_labels')['labels']
        for code in LANGUAGES:
            card = self.card(language=code)
            self.assertEqual(len(card['facts']), 3)
            for fact in card['facts']:
                self.assertEqual(fact['label'], labels[fact['id']][code])
                if code not in ('ru', 'uk'):
                    self.assertNotRegex(fact['label'], r'[\u0400-\u052f]')

    def test_language_argument_and_environment(self):
        with patch.dict(os.environ, {'CONTINUE_LANG': 'de'}):
            self.assertEqual(self.card()['facts'][0]['label'], 'Stufe')
            self.assertEqual(self.card(language='en')['facts'][0]['label'], 'Level')
            self.assertEqual(self.card(language='invalid')['facts'][0]['label'], 'Level')

    def test_zero_uninitialized_and_fractional_numbers(self):
        card = self.card(metadata(level=0.0, streetCred=0.0, playTime=0.0, finishedQuests=''))
        self.assertEqual(card['progress'], dict.fromkeys(('level', 'street_cred', 'finished_quests', 'play_seconds'), 0))
        self.assertEqual(card['play_seconds'], 0)
        self.assertEqual(len(card['facts']), 3)
        self.assertEqual(self.card(metadata(level=31.9))['progress']['level'], 31)

    def test_missing_fields_are_not_invented(self):
        card = self.card(b'{"Data":{"metadata":{"level":12}}}')
        self.assertEqual(card['progress'], {'level': 12})
        self.assertEqual(card['proven'], ['level'])
        self.assertEqual(len(card['facts']), 1)

    def test_invalid_numbers_fail_closed(self):
        for field in ('level', 'streetCred', 'playTime'):
            for value in (-1, True, False, None, [], {}, '12', float('inf'), float('nan'), 10**1000):
                with self.subTest(field=field, value=str(value)[:20]):
                    self.assert_empty(self.card(metadata(**{field: value})))

    def test_invalid_quest_type(self):
        for value in (True, None, 3, [], {}):
            self.assert_empty(self.card(metadata(finishedQuests=value)))

    def test_quest_tokens_are_whitespace_count_not_unique_names(self):
        card = self.card(metadata(finishedQuests='  one\tone\n two  '))
        self.assertEqual(card['progress']['finished_quests'], 3)
        self.assertNotIn('one', json.dumps(card))

    def test_hidden_enums(self):
        for life in ('Nomad', 'StreetKid', 'Corporate', 'Corpo'):
            for difficulty in ('Story', 'Easy', 'Normal', 'Hard', 'VeryHard'):
                self.assertEqual(self.card(metadata(lifePath=life, difficulty=difficulty))['unproven'], ['life_path', 'difficulty'])
        card = self.card(metadata(lifePath=['bad'], difficulty={'bad': 1}))
        self.assertEqual(card['unproven'], [])

    def test_malformed_schema_duplicate_keys_nonfinite_and_depth(self):
        for raw in (b'', b'null', b'[]', b'{}', b'{"Data":[]}', b'{"Data":{"metadata":[]}}',
                    b'{"Data":{"metadata":{}}}', b'{"Data":{},"Data":{}}',
                    b'{"Data":{"metadata":{"level":1,"level":2}}}',
                    b'{"Data":{"metadata":{"level":1e9999}}}', b'[' * 65 + b'0' + b']' * 65,
                    b'\xff', metadata() + b'trailing'):
            self.assert_empty(self.card(raw))

    def test_truncation_and_seeded_fuzz(self):
        raw = metadata()
        for end in range(len(raw)):
            self.assert_empty(self.card(raw[:end]))
        rng = random.Random(1091500)
        for size in (1, 16, 64, 1024, 4096):
            self.assert_empty(self.card(rng.randbytes(size)))

    def test_oversized_metadata(self):
        with self.path.open('wb') as stream:
            stream.truncate(reader.MAX_BYTES + 1)
        self.assert_empty(self.card())

    def test_file_slot_parent_and_newest(self):
        self.assertEqual(reader.find(self.root), self.path)
        slot = self.root / 'ManualSave-1'
        slot.mkdir()
        second = slot / 'metadata.9.json'
        second.write_bytes(metadata(level=31))
        os.utime(self.path, (10, 10))
        os.utime(second, (20, 20))
        self.assertEqual(reader.find(self.root), second)
        self.assertEqual(reader.read(slot)['progress']['level'], 31)
        (slot / 'sav.dat').write_bytes(b'ignored')
        self.assertEqual(reader.find(slot), second)

    def test_windows_and_proton_discovery(self):
        user = self.root / 'user'
        slot = user / reader.SUB / 'AutoSave-0'
        slot.mkdir(parents=True)
        (slot / 'metadata.9.json').write_bytes(metadata(level=36))
        with patch.dict(os.environ, {'USERPROFILE': str(user)}), patch.object(reader, 'proton_user', return_value=[]):
            self.assertEqual(reader.read()['progress']['level'], 36)
        with patch.dict(os.environ, {'USERPROFILE': str(self.root / 'absent')}), patch.object(reader, 'proton_user', return_value=[user]):
            self.assertEqual(reader.read()['progress']['level'], 36)

    def test_file_symlink(self):
        slot = self.root / 'slot'
        slot.mkdir()
        link = slot / 'metadata.9.json'
        try:
            link.symlink_to(self.path)
        except OSError:
            self.skipTest('host cannot create file symlinks')
        self.assert_empty(reader.read(link))
        self.assert_empty(reader.read(slot))

    def test_symlink_or_junction_parent(self):
        slot = self.root / 'real'
        slot.mkdir()
        (slot / 'metadata.9.json').write_bytes(metadata())
        link = self.root / 'link'
        try:
            link.symlink_to(slot, target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                self.skipTest('host cannot create directory symlinks')
            import _winapi
            _winapi.CreateJunction(str(slot), str(link))
        self.assert_empty(reader.read(link))
        self.assert_empty(reader.read(link / 'metadata.9.json'))

    def test_traversal_and_missing(self):
        self.assert_empty(reader.read(self.root / 'x/../metadata.9.json'))
        self.assert_empty(reader.read(self.root / 'missing'))


@unittest.skipUnless((ROOT / 'stages/stage_01/metadata.9.json').exists(), 'local public stages absent')
class RealStages(unittest.TestCase):
    def test_primary_known_answers_and_hashes(self):
        expected = [(20, 35, 36, 72930), (31, 50, 108, 123263), (36, 50, 129, 161597),
                    (43, 50, 194, 194962), (50, 50, 264, 213295)]
        config = json.loads((ROOT / 'stages.json').read_text('utf8'))
        self.assertEqual(len(config['stages']), 5)
        for stage, values in zip(config['stages'], expected):
            path = ROOT / stage['path'] / 'metadata.9.json'
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), stage['sha256']['metadata.9.json'])
            self.assertEqual(json.loads(path.read_bytes())['Data']['metadata']['playthroughID'], '5fd225bc61b9d872')
            self.assertEqual(reader.read(path)['progress'], dict(zip(('level', 'street_cred', 'finished_quests', 'play_seconds'), values)))

    @unittest.skipUnless((ROOT / 'stages/crosscheck_riggs249').exists(), 'local cross-check absent')
    def test_patch_two_phantom_liberty(self):
        config = json.loads((ROOT / 'stages.json').read_text('utf8'))
        expected = [(197, 304995), (198, 307037), (199, 308365), (200, 309577)]
        self.assertEqual(len(config['cross_checks']), 4)
        for stage, (quests, seconds) in zip(config['cross_checks'], expected):
            path = ROOT / stage['path'] / 'metadata.9.json'
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), stage['sha256']['metadata.9.json'])
            md = json.loads(path.read_bytes())['Data']['metadata']
            self.assertEqual(md['lifePath'], 'Corporate')
            self.assertEqual(md['playthroughID'], '658403f3d7fb0ab7')
            self.assertEqual(reader.read(path)['progress'], {'level': 60, 'street_cred': 50, 'finished_quests': quests, 'play_seconds': seconds})


if __name__ == '__main__':
    unittest.main()
