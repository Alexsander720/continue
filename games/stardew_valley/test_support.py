"""Offline hostile-input tests shared only within this contribution pack."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import reader
from safe_data import LIMIT, LANGUAGES, localized


class SafetyTests:
    """Subclasses supply valid bytes, a filename, and independent expectations."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / self.filename
        self.path.write_bytes(self.valid)

    def assert_hidden(self, card):
        self.assertEqual(card['facts'], [])
        self.assertEqual(card['proven'], [])
        self.assertEqual(card['fact_sources'], {})
        for key in ('place', 'chapter', 'objective'):
            self.assertIsNone(card[key])
        self.assertEqual(card['unproven'], sorted(card['progress']))

    def test_valid(self):
        card = reader.read(self.path)
        self.assertEqual(card['progress'], self.expected)
        self.assert_hidden(card)

    def test_source_bytes_unchanged(self):
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        reader.read(self.path)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), before)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), [self.filename])

    def test_missing(self):
        self.assertEqual(reader.read(self.root / 'absent')['progress'], {})

    def test_empty_directory(self):
        other = self.root / 'empty'
        other.mkdir()
        self.assertEqual(reader.read(other)['progress'], {})

    def test_no_automatic_source(self):
        with mock.patch.object(reader, 'candidates', return_value=iter(())):
            self.assertEqual(reader.read()['progress'], {})

    def test_corrupt(self):
        for raw in (b'', b'\x00\xffgarbage', b'{}', b'not a save', b'<broken>'):
            with self.subTest(raw=raw):
                self.path.write_bytes(raw)
                self.assertEqual(reader.read(self.path)['progress'], {})

    def test_every_truncated_prefix(self):
        for index in range(len(self.valid)):
            self.path.write_bytes(self.valid[:index])
            with self.subTest(index=index):
                self.assertEqual(reader.read(self.path)['progress'], {})

    def test_oversized_sparse_file(self):
        with self.path.open('wb') as stream:
            stream.seek(LIMIT)
            stream.write(b'x')
        self.assertEqual(reader.read(self.path)['progress'], {})

    def test_symlink_guard(self):
        # Deterministic on Windows CI without symlink-creation privilege.
        with mock.patch('ddsaves._engines._linked', return_value=True):
            self.assertEqual(reader.read(self.path)['progress'], {})

    def test_linked_parent_guard(self):
        import ddsaves._engines as engines
        original = engines._linked
        target = self.path.parent.stat()
        def linked(info):
            return (info.st_dev, info.st_ino) == (target.st_dev, target.st_ino) or original(info)
        with mock.patch.object(engines, '_linked', side_effect=linked):
            self.assertEqual(reader.read(self.path)['progress'], {})

    def test_linked_directory_guard(self):
        with mock.patch('safe_data.stat.S_ISLNK', return_value=True):
            self.assertEqual(reader.read(self.root)['progress'], {})

    def test_parent_traversal(self):
        path = self.root / 'empty' / '..' / self.filename
        (self.root / 'empty').mkdir()
        self.assertEqual(reader.read(path)['progress'], {})

    def test_multilanguage_never_promotes_proof(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                card = reader.read(self.path, language=language)
                self.assertEqual(card['progress'], self.expected)
                self.assert_hidden(card)

    def test_table_lookup_all_languages(self):
        table_root = self.root / 'tables'
        table_root.mkdir()
        for i, language in enumerate(LANGUAGES):
            value = 'SYNTHETIC-' + language + '-' + chr(0x410 + i)
            (table_root / (self.slug + '.' + language + '.json')).write_text(
                json.dumps({'strings': {'fixture': value}}), encoding='utf8')
            self.assertEqual(localized(table_root, self.slug, language, 'fixture'), value)
        self.assertIsNone(localized(table_root, self.slug, '../bad', 'fixture'))
        self.assertIsNone(localized(table_root, self.slug, 'en', 'absent'))

    def test_missing_corrupt_or_wrong_shape_tables(self):
        self.assertIsNone(localized(self.root, self.slug, 'en', 'fixture'))
        path = self.root / (self.slug + '.en.json')
        for raw in ('{broken', '[]', '{"strings": []}', '{"strings":{"fixture":12}}'):
            path.write_text(raw, encoding='utf8')
            self.assertIsNone(localized(self.root, self.slug, 'en', 'fixture'))

    def test_invalid_input_type(self):
        self.assertEqual(reader.read(42)['progress'], {})
