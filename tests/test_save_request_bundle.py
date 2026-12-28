"""Synthetic save collection fixtures; never inspect the machine's Steam data."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def load():
    path = ROOT / 'plugin/py_modules/save_request_bundle.py'
    spec = importlib.util.spec_from_file_location('save_bundle_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SaveRequestTests(unittest.TestCase):
    def setUp(self):
        self.module = load()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / 'FixturePlayer'
        self.home.mkdir()
        self.out = self.root / 'out'
        self.out.mkdir()
        self.steam = self.root / 'steam'
        (self.steam / 'steamapps').mkdir(parents=True)

    def collect(self, **kw):
        return self.module.collect_bundle('123', out=self.out, home=self.home,
                                          libraries=[self.steam], **kw)

    def save(self, path, data=b'stage one'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_discovery_zip_hashes_and_private_metadata(self):
        account = '7656119' + '1234567890'
        cloud = self.steam / 'userdata' / account / '123/remote'
        self.save(cloud / ('FixturePlayer-' + account + '.sav'))
        prefix = self.steam / 'steamapps/compatdata/123/pfx/drive_c/users/steamuser'
        for folder in ('AppData/Local/123', 'Documents/123', 'Saved Games/123'):
            self.save(prefix / folder / 'slot2.sav', b'stage two')
        self.save(prefix / 'AppData/Local/cache/cache.dat')
        self.save(cloud / 'debug.log')
        self.save(cloud / 'shadercache.bin')
        self.save(cloud / 'output_log.txt')
        name = 'Fixture Game FixturePlayer ' + account + ' ' + str(self.home)
        self.save(self.steam / 'steamapps/appmanifest_123.acf',
                  ('"AppState" { "name" "' + name.replace('\\', '\\\\') + '" }').encode())
        result = self.collect()
        self.assertEqual(result['file_count'], 4)
        self.assertNotIn(str(self.home), json.dumps(result))
        archive = self.out / result['archive']
        with zipfile.ZipFile(archive) as zipped:
            self.assertIsNone(zipped.testzip())
            raw = zipped.read('MANIFEST.json').decode()
            manifest = json.loads(raw)
            for private in ('FixturePlayer', account, str(self.home), str(self.steam)):
                self.assertNotIn(private, raw)
                self.assertNotIn(private, ' '.join(zipped.namelist()))
            self.assertIn('Fixture Game', manifest['game_name'])
            self.assertEqual(manifest['file_count'], len(manifest['files']))
            for entry in manifest['files']:
                content = zipped.read(entry['path'])
                self.assertEqual(entry['size'], len(content))
                self.assertEqual(entry['sha256'], hashlib.sha256(content).hexdigest())
            self.assertIn('discussions/6', zipped.read('README_HOW_TO_SHARE.txt').decode())
        self.assertEqual(len(list(cloud.iterdir())), 4)  # sources untouched

    def test_proton_game_directory_excludes_unrelated_launcher_credentials(self):
        self.save(self.steam / 'steamapps/appmanifest_123.acf', b'"name" "Actual Game"')
        prefix = self.steam / 'steamapps/compatdata/123/pfx/drive_c/users/steamuser'
        save = self.save(prefix / 'Documents/ActualGame/slot.sav', b'only game save')
        credentials = self.save(prefix / 'AppData/Roaming/UnrelatedLauncher/credentials.json',
                                json.dumps({'access_token': 'synthetic-fixture-only'}).encode())
        before = credentials.read_bytes()
        result = self.collect()
        self.assertEqual(result['file_count'], 1)
        with zipfile.ZipFile(self.out / result['archive']) as archive:
            payloads = [archive.read(p) for p in archive.namelist() if p.startswith('saves/')]
        self.assertEqual(payloads, [save.read_bytes()])
        self.assertNotIn(before, payloads)
        self.assertEqual(credentials.read_bytes(), before)

    def test_unknown_proton_location_requires_explicit_save_dir(self):
        prefix = self.steam / 'steamapps/compatdata/123/pfx/drive_c/users/steamuser'
        self.save(prefix / 'Documents/UnknownGame/slot.sav')
        self.save(prefix / 'AppData/Roaming/UnrelatedLauncher/credentials.json', b'{"access_token":"fixture"}')
        with self.assertRaisesRegex(ValueError, 'No game-specific.*--save-dir'):
            self.collect()
        self.assertEqual(list(self.out.iterdir()), [])
        result = self.collect(save_dir=prefix / 'Documents/UnknownGame')
        self.assertEqual(result['file_count'], 1)

    def test_explicit_directory_and_dry_run_create_nothing(self):
        folder = self.root / 'saves'
        original = self.save(folder / 'slot.sav')
        before = original.stat().st_mtime_ns
        result = self.collect(save_dir=folder, dry_run=True)
        self.assertEqual(result['file_count'], 1)
        self.assertTrue(result['dry_run'])
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(original.stat().st_mtime_ns, before)

    def test_invalid_appids_and_no_save_directory(self):
        for appid in ('../123', '12x', '', True, '１２３', '123/remote'):
            with self.subTest(appid=appid), self.assertRaises(ValueError):
                self.module.collect_bundle(appid, out=self.out, libraries=[])
        with self.assertRaises(ValueError):
            self.collect(save_dir=self.root / 'absent')
        self.assertEqual(list(self.out.iterdir()), [])

    def test_byte_and_file_caps_leave_no_archive(self):
        folder = self.root / 'saves'
        big = self.save(folder / 'big.sav')
        with big.open('wb') as stream:
            stream.truncate(self.module.MAX_TOTAL_BYTES + 1)
        with self.assertRaises(ValueError):
            self.collect(save_dir=folder)
        big.unlink()
        for index in range(201):
            self.save(folder / ('slot-%s.sav' % index), b'')
        with self.assertRaises(ValueError):
            self.collect(save_dir=folder)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_combined_size_cap(self):
        folder = self.root / 'saves'
        for index in range(2):
            path = self.save(folder / ('slot%s.sav' % index))
            with path.open('wb') as stream:
                stream.truncate(self.module.MAX_TOTAL_BYTES // 2 + 1)
        with self.assertRaises(ValueError):
            self.collect(save_dir=folder)

    def test_links_and_linked_ancestors_are_rejected(self):
        folder = self.root / 'saves'
        self.save(folder / 'good.sav')
        target = self.save(self.root / 'outside/secret.sav')
        try:
            (folder / 'linked.sav').symlink_to(target)
            (self.root / 'alias').symlink_to(folder, target_is_directory=True)
        except OSError:
            self.skipTest('OS does not permit creating symlinks')
        result = self.collect(save_dir=folder)
        self.assertEqual(result['file_count'], 1)
        with self.assertRaises(ValueError):
            self.collect(save_dir=self.root / 'alias')
        with self.assertRaises(ValueError):
            self.collect(save_dir=self.root / 'alias/subdir')

    def test_windows_discovery_selects_game_not_whole_profile(self):
        self.save(self.steam / 'steamapps/appmanifest_123.acf', b'"name" "Fixture Game"')
        self.save(self.home / 'Documents/Fixture Game/slot.sav')
        self.save(self.home / 'AppData/Local/Studio/FixtureGame/slot.sav')
        self.save(self.home / 'Documents/OtherGame/private.sav')
        with patch.object(self.module, 'is_windows', return_value=True), patch.dict(os.environ, {}, clear=True):
            result = self.collect(dry_run=True)
        self.assertEqual(result['file_count'], 2)

    def test_windows_default_home_uses_windows_profile(self):
        import types
        common = types.ModuleType('ddsaves._common')
        common.deck_home = lambda: self.root / 'not-the-windows-profile'
        common.steam_libraries = lambda: [self.steam]
        self.save(self.steam / 'steamapps/appmanifest_123.acf', b'"name" "Fixture Game"')
        self.save(self.home / 'Documents/Fixture Game/slot.sav')
        with patch.dict(sys.modules, {'ddsaves._common': common}), \
                patch.object(self.module, 'is_windows', return_value=True), \
                patch.object(Path, 'home', return_value=self.home), \
                patch.dict(os.environ, {}, clear=True):
            result = self.module.collect_bundle('123', out=self.out, libraries=[self.steam], dry_run=True)
        self.assertEqual(result['file_count'], 1)

    def test_existing_archive_is_not_overwritten(self):
        folder = self.root / 'saves'
        self.save(folder / 'slot.sav')
        first = self.collect(save_dir=folder)
        original = (self.out / first['archive']).read_bytes()
        with self.assertRaises(FileExistsError):
            self.collect(save_dir=folder)
        self.assertEqual((self.out / first['archive']).read_bytes(), original)

    def test_output_inside_save_directory_is_refused(self):
        folder = self.root / 'saves'
        self.save(folder / 'slot.sav')
        (folder / 'output').mkdir()
        for out in (folder, folder / 'output'):
            with self.subTest(out=out), self.assertRaises(ValueError):
                self.module.collect_bundle('123', out=out, save_dir=folder,
                                           libraries=[], home=self.home)
        self.assertEqual(list((folder / 'output').iterdir()), [])

    def test_reparse_point_is_rejected_without_symlink_privilege(self):
        folder = self.root / 'saves'
        self.save(folder / 'slot.sav')
        real_lstat = Path.lstat
        def lstat(path):
            if path == folder:
                from types import SimpleNamespace
                return SimpleNamespace(st_mode=0o40755, st_file_attributes=0x400)
            return real_lstat(path)
        with patch.object(Path, 'lstat', lstat), self.assertRaises(ValueError):
            self.collect(save_dir=folder)

    def test_cli_dry_run_is_redacted(self):
        folder = self.root / 'FixturePlayer'
        self.save(folder / 'slot.sav')
        proc = subprocess.run([sys.executable, str(ROOT / 'pc/collect_save.py'), '123',
                               '--save-dir', str(folder), '--out', str(self.out), '--dry-run'],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn('FixturePlayer', proc.stdout)
        self.assertTrue(json.loads(proc.stdout)['dry_run'])
        self.assertEqual(list(self.out.iterdir()), [])

    def test_r19_custom_steam_root_and_env_userdata_discovery(self):
        """Regression (VERIFY-R18 #4): collect_bundle honors custom steam_root and CONTINUE_STEAM_USERDATA_DIR."""
        import sys
        py_mods = str(ROOT / 'plugin/py_modules')
        if py_mods not in sys.path:
            sys.path.insert(0, py_mods)
        from ddsaves import _common

        custom_steam = self.root / 'custom_steam_install'
        (custom_steam / 'steamapps').mkdir(parents=True)
        (custom_steam / 'steamapps' / 'appmanifest_456.acf').write_text(
            '"AppState" { "name" "Custom Root Game" }', encoding='utf-8'
        )
        self.save(custom_steam / 'userdata' / '99887766' / '456' / 'remote' / 'cloud.sav', b'cloud-bytes')

        # Also test non-'userdata'-named explicit CONTINUE_STEAM_USERDATA_DIR
        alt_ud = self.root / 'portable_ud_folder'
        self.save(alt_ud / '55443322' / '456' / 'remote' / 'extra.sav', b'extra-bytes')

        with patch.object(_common, 'steam_libraries', return_value=[]), \
             patch.dict(os.environ, {'CONTINUE_STEAM_USERDATA_DIR': str(alt_ud)}, clear=False):
            res = self.module.collect_bundle('456', dry_run=True, home=self.home, steam_root=custom_steam)
        self.assertTrue(res['ok'])
        self.assertEqual(res['file_count'], 2)
        self.assertEqual(res['game_name'], 'Custom Root Game')
        self.assertNotIn('99887766', json.dumps(res))
        self.assertNotIn('55443322', json.dumps(res))


if __name__ == '__main__':
    unittest.main()
