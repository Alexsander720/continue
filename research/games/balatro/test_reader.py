"""Synthetic CI fixtures plus optional owner-stage checks; no personal names."""
import hashlib
import io
import json
from pathlib import Path
import re
import unittest
from unittest import mock
import zipfile
import zlib
from lua_data import decode_jkr, parse_lua
from reader import read
from safe_data import SaveFormatError
from test_support import SafetyTests
import tables


def compressed(raw):
    encoder = zlib.compressobj(wbits=-15)
    return encoder.compress(raw) + encoder.flush()


PROFILE = (b'return {["name"]="SYNTHETIC_PRIVATE",["career_stats"]={'
           b'["c_wins"]=4,["c_losses"]=8,["c_rounds"]=53,["c_hands_played"]=127,},'
           b'["high_scores"]={["hand"]={["amt"]=1.25e42,},},'
           b'["challenge_progress"]={["completed"]={["fixture_a"]=true,["fixture_b"]=false,},},}')
OWNER = Path(__file__).parent / 'stages/stage_01_owner'


class ReaderTests(SafetyTests, unittest.TestCase):
    slug, filename = 'balatro', 'profile.jkr'
    valid = compressed(PROFILE)
    expected = {'career_stats.c_wins': 4, 'career_stats.c_losses': 8,
                'career_stats.c_rounds': 53, 'career_stats.c_hands_played': 127,
                'high_scores.hand.amt': 1.25e42, 'challenge_progress.completed_count': 1}

    def test_lua_literals_comments_and_escapes(self):
        source = b'''-- comment
return { simple='a\\n\\065', [3]=true, nested={"x",false,nil},
 long=[=[line\ntext]=], --[[ block comment ]] }'''
        self.assertEqual(parse_lua(source), {'simple': 'a\nA', 3: True,
            'nested': {1: 'x', 2: False, 3: None}, 'long': 'line\ntext'})

    def test_lua_rejects_execution_duplicates_and_nonfinite(self):
        bad = [b'return os.execute("bad")', b'return {x=function() end}',
               b'return {x=1+1}', b'return {x="a".."b"}', b'return {x=1,x=2}',
               b'return {[true]=1}', b'return {x=1e999}', b'return {x="\\999"}',
               b'return {} trailing', b'returner {}', b'return {x="\\q"}',
               b'return {x=', b'return {x=[=[never ends}', b'return 3']
        for raw in bad:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_lua(raw)

    def test_lua_depth_and_nodes_are_bounded(self):
        for raw in (b'return ' + b'{'*67 + b'}'*67,
                    b'return {' + b'1,'*100001 + b'}'):
            with self.assertRaises(ValueError):
                parse_lua(raw)

    def test_deflate_no_wrappers_trailing_or_concatenated_streams(self):
        for raw in (zlib.compress(PROFILE), self.valid+b'extra', self.valid+self.valid):
            with self.subTest(raw=raw[:8]), self.assertRaises(ValueError):
                decode_jkr(raw)

    def test_deflate_bomb_is_bounded(self):
        bomb = compressed(b'x'*4096)
        with mock.patch('lua_data.LIMIT', 1024), self.assertRaises(ValueError):
            decode_jkr(bomb)

    def test_game_legacy_plain_lua(self):
        self.path.write_bytes(PROFILE)
        self.assertEqual(read(self.path)['progress'], self.expected)

    def test_invalid_schema_and_boolean_counts(self):
        for raw in (b'return {career_stats=4}', b'return {career_stats={c_wins=true}}',
                    b'return {career_stats={c_wins=-1}}', b'return {career_stats={c_wins=1.5}}',
                    b'return {high_scores={hand={amt=-1}}}',
                    b'return {challenge_progress={completed={x=1}}}'):
            self.path.write_bytes(compressed(raw))
            with self.subTest(raw=raw):
                self.assertEqual(read(self.path)['progress'], {})

    def test_meta_counts_only_true_flags(self):
        path = self.root / 'meta.jkr'
        path.write_bytes(compressed(b'return {unlocked={a=true,b=false},discovered={c=true},alerted={}}'))
        expected = {'meta.unlocked_count': 1, 'meta.discovered_count': 1, 'meta.alerted_count': 0}
        self.assertEqual(read(path)['progress'], expected)
        self.assertEqual(read(self.path)['progress'], dict(self.expected, **expected))
        path.write_bytes(compressed(b'return {unlocked={a=1}}'))
        self.assertEqual(read(path)['progress'], {})
        self.assertEqual(read(self.path)['progress'], {})

    def test_settings_select_profile_without_exposing_names(self):
        selected = self.root / '2'
        selected.mkdir()
        self.path.rename(selected / 'profile.jkr')
        (self.root / '1').mkdir()
        (self.root / '1/profile.jkr').write_bytes(compressed(b'return {career_stats={c_wins=99}}'))
        settings = self.root / 'settings.jkr'
        settings.write_bytes(compressed(b'return {profile=2,name="SYNTHETIC_PRIVATE"}'))
        self.assertEqual(read(self.root)['progress'], self.expected)
        for raw in (b'return {profile="../2"}', b'return {profile=true}', b'return {profile=4}'):
            settings.write_bytes(compressed(raw))
            self.assertEqual(read(self.root)['progress'], {})
        settings.unlink()
        self.assertEqual(read(self.root)['progress'], {})  # Ambiguous slots.

    def test_single_profile_directory(self):
        self.assertEqual(read(self.root)['progress'], self.expected)
        folder = self.root / '3'
        folder.mkdir()
        self.path.rename(folder / self.filename)
        self.assertEqual(read(self.root)['progress'], self.expected)

    def test_roaming_and_proton_discovery(self):
        roaming = self.root / 'roaming/Balatro'
        roaming.mkdir(parents=True)
        self.path.rename(roaming / self.filename)
        with mock.patch.dict('os.environ', {'APPDATA': str(roaming.parent)}), \
             mock.patch('reader._common.proton_user', return_value=[]):
            self.assertEqual(read()['progress'], self.expected)
        prefix = self.root / 'prefix'
        proton = prefix / 'AppData/Roaming/Balatro'
        proton.mkdir(parents=True)
        (roaming / self.filename).rename(proton / self.filename)
        with mock.patch.dict('os.environ', {'APPDATA': ''}), \
             mock.patch('reader._common.proton_user', return_value=[prefix]) as helper:
            self.assertEqual(read()['progress'], self.expected)
            helper.assert_called_once_with(2379780)

    def test_generator_multilanguage_and_provenance(self):
        game = self.root / 'game'
        game.mkdir()
        binary = game / 'Balatro.exe'
        with zipfile.ZipFile(binary, 'w') as archive:
            for language, code in tables.SOURCES.items():
                text = 'return {descriptions={Back={b_fixture={name="SYNTHETIC-' + language + '"}}},misc={dictionary={fixture="SYNTHETIC"}}}'
                archive.writestr('localization/' + code + '.lua', text.encode())
        output = self.root / 'generated'
        generated = tables.generate(game, output)
        self.assertEqual(set(generated), set(tables.SOURCES))
        self.assertNotIn('uk', generated)
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        for language, path in generated.items():
            data = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(data['strings']['descriptions.Back.b_fixture.name'], 'SYNTHETIC-' + language)
            self.assertEqual(data['sources'][0]['sha256'], digest)
            self.assertTrue(all(not Path(item['path']).is_absolute() for item in data['sources']))
        with self.assertRaises(ValueError):
            tables.generate(game, game / 'forbidden')
        self.assertFalse((game / 'forbidden').exists())

    def test_zip_bomb_or_encrypted_member_is_rejected(self):
        game = self.root / 'game'
        game.mkdir()
        with zipfile.ZipFile(game / 'Balatro.exe', 'w') as archive:
            archive.writestr('localization/en-us.lua', b'x'*2048)
        with mock.patch('tables.LIMIT', 1024), self.assertRaises(ValueError):
            tables.generate(game, self.root / 'out')


@unittest.skipUnless((OWNER / '1/profile.jkr').is_file(), 'owner stage is gitignored')
class OwnerStageTests(unittest.TestCase):
    def test_real_profile_literal_and_reader(self):
        # Independently check raw source literals, not expected values from read().
        path = OWNER / '1/profile.jkr'
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '39ac7baa58b620e72dee7188dc374a827710ddb589d8a94a3b7a9ad4517d3b10')
        literal = zlib.decompress(raw, -15)
        for field, number in [('c_wins',30),('c_losses',515),('c_rounds',4522),('c_hands_played',10231)]:
            matches = re.findall(rb'\["' + field.encode() + rb'"\]=([0-9]+)[,}]', literal)
            self.assertEqual(matches, [str(number).encode()])
            self.assertEqual(read(path)['progress']['career_stats.' + field], number)
        self.assertEqual(read(path)['facts'], [])
        self.assertEqual(read(path)['proven'], [])

    def test_real_meta_flags_independent_literal_count(self):
        path = OWNER / '1/meta.jkr'
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '7999c4d8f5c2fb09db4c238a6bedde662afd3313b0e8861db6a45b42d47961e6')
        literal = zlib.decompress(raw, -15)
        card = read(path)
        for field, count in [('unlocked',199),('discovered',349),('alerted',341)]:
            block = re.search(rb'\["' + field.encode() + rb'"\]=\{([^{}]*)\}', literal)
            self.assertIsNotNone(block)
            self.assertEqual(len(re.findall(rb'\]=true[,}]?', block[1])), count)
            self.assertEqual(card['progress']['meta.' + field + '_count'], count)

    def test_real_settings_and_selected_profile(self):
        raw = (OWNER / 'settings.jkr').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '6ea76cc2b2e1ccfef664e0be3f8fb6cab341d37dfe79474721136db77dfbb454')
        self.assertEqual(decode_jkr(raw)['profile'], 1)
        card = read(OWNER)
        self.assertEqual(card['progress']['career_stats.c_wins'], 30)
        self.assertEqual(card['progress']['meta.discovered_count'], 349)
        self.assertEqual(card['proven'], [])


if __name__ == '__main__':
    unittest.main()
