"""Policy-boundary tests, NOT evidence that protected saves can be decoded."""
import hashlib
from pathlib import Path
import unittest
from unittest import mock
from reader import read
from safe_data import SaveFormatError
from test_support import SafetyTests
import tables


class BlockedReaderTests(SafetyTests, unittest.TestCase):
    slug, filename = 'hollow_knight_silksong', 'user.dat'
    valid = b'{"playerData":{"synthetic":7},"sceneName":"SYNTHETIC"}'
    expected = {}

    def test_never_opens_or_decodes_even_explicit_input(self):
        with mock.patch('safe_data.snapshot', side_effect=AssertionError('must not read')):
            for source in (None, self.path, self.root, 42):
                self.assertEqual(read(source)['blocked'], 'encrypted_save')

    def test_protected_and_unprotected_carriers_are_not_guessed(self):
        for raw in (b'\x00\x01\x00\x00\x00binary', b'c3ludGhldGlj', self.valid):
            self.path.write_bytes(raw)
            card = read(self.path)
            self.assertEqual(card['blocked'], 'encrypted_save')
            self.assertEqual(card['progress'], {})

    def test_provenance_audit_and_generator_refusal(self):
        source = self.root / 'game'
        assembly = source / tables.SOURCE
        assembly.parent.mkdir(parents=True)
        assembly.write_bytes(b'SYNTHETIC_ASSEMBLY')
        result = tables.inspect_source(source)
        self.assertEqual(result['path'], tables.SOURCE)
        self.assertEqual(result['sha256'], hashlib.sha256(b'SYNTHETIC_ASSEMBLY').hexdigest())
        destination = self.root / 'generated'
        with self.assertRaises(SaveFormatError):
            tables.generate(source, destination)
        self.assertFalse(destination.exists())


if __name__ == '__main__':
    unittest.main()
