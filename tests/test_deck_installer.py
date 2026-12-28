"""Tests for the 1-command Steam Deck installer (deck/install_deck.sh)."""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "deck" / "install_deck.sh"


def _make_fake_deck_zip(dest: Path, *, version: str = "0.2.0", channel: str = "public",
                        plugin_name: str = "Continue", extra_entries: dict[str, bytes] | None = None,
                        symlink_entry: str | None = None) -> str:
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("Continue/plugin.json", json.dumps({"name": plugin_name, "version": version}))
        zf.writestr("Continue/RELEASE.json", json.dumps({"channel": channel, "version": version}))
        zf.writestr("Continue/main.py", "class Plugin:\n    pass\n")
        zf.writestr("Continue/dist/index.js", "export default function(){}\n")
        for k, v in (extra_entries or {}).items():
            zf.writestr(k, v)
        if symlink_entry:
            zi = zipfile.ZipInfo(symlink_entry)
            zi.external_attr = (0o120777 << 16)
            zf.writestr(zi, "/etc/passwd")
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    dest.with_name(dest.name + ".sha256").write_text(f"{digest}  {dest.name}\n", encoding="utf-8")
    return digest


def _has_linux_bash() -> bool:
    if sys.platform.startswith("linux"):
        return shutil.which("bash") is not None and shutil.which("python3") is not None
    return False


class DeckInstallerTests(unittest.TestCase):
    def test_desktop_exec_field_expansion_preserves_path_argument(self):
        line = next(line[5:] for line in (ROOT / 'deck/Install-Continue.desktop').read_text().splitlines()
                    if line.startswith('Exec='))
        for path in ('/tmp/Continue/Install.desktop', "/tmp/space O'Connor $ & (test)/Install.desktop"):
            # GLib shell-quotes the field value before parsing the Exec command.
            args = shlex.split(line.replace('%k', shlex.quote(path)))
            self.assertEqual(args[:4], ['konsole', '-e', 'bash', '-c'])
            self.assertEqual(args[-1], path)
            self.assertIn('dirname -- "$0"', args[4])

    @unittest.skipUnless(_has_linux_bash(), 'needs Linux GLib')
    def test_desktop_exec_with_real_glib_resolves_script_directory(self):
        import ctypes.util
        if not ctypes.util.find_library('gio-2.0'):
            self.skipTest('GLib GIO unavailable')
        # gio's CLI constructs from a keyfile without retaining its filename,
        # so it drops %k. Desktop launchers construct from the filename instead.
        launch = '''
import ctypes, ctypes.util, sys
gio = ctypes.CDLL(ctypes.util.find_library('gio-2.0'))
gio.g_desktop_app_info_new_from_filename.argtypes = [ctypes.c_char_p]
gio.g_desktop_app_info_new_from_filename.restype = ctypes.c_void_p
gio.g_app_info_launch.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gio.g_app_info_launch.restype = ctypes.c_int
info = gio.g_desktop_app_info_new_from_filename(sys.argv[1].encode())
assert info, 'GLib rejected the desktop entry'
error = ctypes.c_void_p()
assert gio.g_app_info_launch(info, None, None, ctypes.byref(error)), 'GLib launch failed'
'''
        with tempfile.TemporaryDirectory(prefix='deck_glib_') as td:
            base = Path(td)
            bindir = base / 'bin'
            bindir.mkdir()
            fake = bindir / 'konsole'
            fake.write_text('''#!/usr/bin/python3
import json, os, subprocess, sys
# Execute only the directory calculation from the actual Exec argument.
if len(sys.argv) != 6:
    raise RuntimeError(repr(sys.argv))
body = sys.argv[4].split('; bash ', 1)[0] + '; printf "%s" "$SCRIPT_DIR"'
r = subprocess.run(['bash', '-c', body, sys.argv[5]], capture_output=True, text=True)
with open(os.environ['CAPTURE'] + '.tmp', 'w') as out:
    json.dump({'zero': sys.argv[5], 'directory': r.stdout, 'error': r.stderr, 'code': r.returncode}, out)
os.replace(os.environ['CAPTURE'] + '.tmp', os.environ['CAPTURE'])
''')
            fake.chmod(0o755)
            for name in ('ordinary', "space O'Connor $ & (test)"):
                folder = base / name
                folder.mkdir()
                desktop = folder / 'Install-Continue.desktop'
                desktop.write_text((ROOT / 'deck/Install-Continue.desktop').read_text().replace(
                    'Exec=konsole ', 'Exec=' + str(fake) + ' '))
                capture = base / 'capture.json'
                capture.unlink(missing_ok=True)
                result = subprocess.run([sys.executable, '-c', launch, str(desktop)], capture_output=True, text=True,
                                        env={**os.environ, 'PATH': str(bindir) + ':' + os.environ['PATH'],
                                             'CAPTURE': str(capture)}, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                import time
                until = time.monotonic() + 5
                while not capture.exists() and time.monotonic() < until:
                    time.sleep(0.05)
                self.assertTrue(capture.exists(), result.stdout + result.stderr)
                data = json.loads(capture.read_text())
                self.assertEqual(data['zero'], str(desktop))
                self.assertEqual(data['directory'], str(folder))
                self.assertEqual(data['error'], '')
                self.assertEqual(data['code'], 0)

    def test_script_uses_lf_and_strict_security_guards(self):
        raw = INSTALLER.read_bytes()
        self.assertNotIn(b"\r\n", raw, "deck/install_deck.sh must use LF line endings")
        text = raw.decode("utf-8")
        self.assertIn("ALLOWED_HOSTS", text)
        self.assertIn("SHA-256 mismatch", text)
        self.assertIn("_StrictHttpsRedirect", text)
        self.assertIn("stat.S_ISLNK", text)
        self.assertIn("os.replace(backup, target)", text)
        self.assertIn("channel", text)
        self.assertIn("systemctl --user is-active", text)
        desktop = (ROOT / "deck" / "Install-Continue.desktop").read_text(encoding="utf-8")
        self.assertIn("install_deck.sh", desktop)

    def test_embedded_python_syntax_valid(self):
        text = INSTALLER.read_text(encoding="utf-8")
        start = text.index("python3 - <<'PY'\n") + len("python3 - <<'PY'\n")
        end = text.index("\nPY\n", start)
        compile(text[start:end], str(INSTALLER), "exec")

    def test_embedded_python_install_update_status_uninstall_and_security_guards(self):
        """Run the embedded Python engine cross-platform (Windows + Linux) on synthetic & hostile ZIPs."""
        text = INSTALLER.read_text(encoding="utf-8")
        start = text.index("python3 - <<'PY'\n") + len("python3 - <<'PY'\n")
        end = text.index("\nPY\n", start)
        py_body = text[start:end]

        def run_py(action: str, plugins_dir: Path, *, zip_path: Path | None = None,
                   sha256: str = "", dry_run: bool = False) -> subprocess.CompletedProcess:
            env = os.environ.copy()
            env.update({
                "CONTINUE_DECK_ACTION": action,
                "CONTINUE_DECK_ZIP": str(zip_path) if zip_path else "",
                "CONTINUE_DECK_SHA256": sha256,
                "CONTINUE_DECK_VERSION": "",
                "CONTINUE_DECK_PLUGINS_DIR": str(plugins_dir),
                "CONTINUE_DECK_DRY_RUN": "1" if dry_run else "0",
            })
            return subprocess.run(
                [sys.executable, "-B", "-"], input=py_body,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )

        with tempfile.TemporaryDirectory(prefix="deck_inst_") as td:
            base = Path(td)
            plugins_dir = base / "homebrew" / "plugins"
            data_dir = base / "homebrew" / "data" / "Continue"
            data_dir.mkdir(parents=True)
            user_note = data_dir / "resume_notes.json"
            user_note.write_text('{"413150":{"note":"keep me"}}', encoding="utf-8")

            # 1. Dry-run leaves filesystem untouched
            z1 = base / "continue-deck-0.1.7.zip"
            sha1 = _make_fake_deck_zip(z1, version="0.1.7")
            r = run_py("install", plugins_dir, zip_path=z1, dry_run=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((plugins_dir / "Continue").exists())

            # 2. Install v0.1.7 with matching sidecar SHA-256
            r = run_py("install", plugins_dir, zip_path=z1)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Installed Continue? v0.1.7", r.stdout)
            self.assertTrue((plugins_dir / "Continue" / "main.py").is_file())

            # 3. Status reports v0.1.7
            r = run_py("status", plugins_dir)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("v0.1.7", r.stdout)

            # 4. Wrong SHA-256 rejected BEFORE modifying existing install
            z2 = base / "continue-deck-0.2.0.zip"
            _make_fake_deck_zip(z2, version="0.2.0")
            r = run_py("update", plugins_dir, zip_path=z2, sha256="0" * 64)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("SHA-256 mismatch", r.stderr)
            self.assertEqual(json.loads((plugins_dir / "Continue" / "RELEASE.json").read_text())["version"], "0.1.7")

            # 5. Hostile zip-slip and symlink ZIP entries rejected without damaging v0.1.7
            z_slip = base / "bad_slip.zip"
            _make_fake_deck_zip(z_slip, extra_entries={"Continue/../evil.txt": b"x"})
            r = run_py("update", plugins_dir, zip_path=z_slip)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Unsafe ZIP entry", r.stderr)

            z_sym = base / "bad_sym.zip"
            _make_fake_deck_zip(z_sym, symlink_entry="Continue/link.py")
            r = run_py("update", plugins_dir, zip_path=z_sym)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("symlinked ZIP entry", r.stderr)

            # 6. Valid update v0.1.7 -> v0.2.0 succeeds and preserves user data
            r = run_py("update", plugins_dir, zip_path=z2)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Installed Continue? v0.2.0", r.stdout)
            self.assertEqual(json.loads((plugins_dir / "Continue" / "RELEASE.json").read_text())["version"], "0.2.0")
            self.assertEqual(user_note.read_text(encoding="utf-8"), '{"413150":{"note":"keep me"}}')

            # 7. Uninstall removes plugin, keeps user data
            r = run_py("uninstall", plugins_dir)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((plugins_dir / "Continue").exists())
            self.assertTrue(user_note.is_file())

            # 8. Ownership guard refuses to overwrite or delete foreign Continue directory
            foreign = plugins_dir / "Continue"
            foreign.mkdir(parents=True)
            (foreign / "README.txt").write_text("unrelated", encoding="utf-8")
            r_un = run_py("uninstall", plugins_dir)
            self.assertNotEqual(r_un.returncode, 0)
            self.assertTrue((foreign / "README.txt").is_file())
            r_in = run_py("install", plugins_dir, zip_path=z2)
            self.assertNotEqual(r_in.returncode, 0)
            self.assertTrue((foreign / "README.txt").is_file())

            # 9. VERIFY-R7 #8(a): PermissionError prints actionable sudo/chown guidance without raw traceback
            fresh_dir = base / "root_owned_plugins"
            fresh_dir.mkdir()
            wrapper = (
                "import os\n"
                "os.replace = lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, 'Permission denied'))\n"
                + py_body
            )
            env = os.environ.copy()
            env.update({
                "CONTINUE_DECK_ACTION": "install",
                "CONTINUE_DECK_ZIP": str(z2),
                "CONTINUE_DECK_SHA256": "",
                "CONTINUE_DECK_VERSION": "",
                "CONTINUE_DECK_PLUGINS_DIR": str(fresh_dir),
                "CONTINUE_DECK_DRY_RUN": "0",
            })
            r_perm = subprocess.run(
                [sys.executable, "-B", "-"], input=wrapper,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertNotEqual(r_perm.returncode, 0)
            self.assertIn("chown", r_perm.stderr)
            self.assertIn("sudo", r_perm.stderr)
            self.assertNotIn("Traceback", r_perm.stderr)

    @unittest.skipUnless(_has_linux_bash(), "needs Linux bash")
    def test_under_sudo_the_plugin_goes_to_the_home_of_the_player(self):
        """The script itself advises sudo when Decky's folder belongs to root, and there HOME is /root."""
        with tempfile.TemporaryDirectory(prefix="deck_sudo_") as td:
            fake = Path(td) / "bin"
            fake.mkdir()
            for name, body in (("id", 'echo 0'), ("getent", f'echo "deck:x:1000:1000::{td}/home/deck:/bin/bash"')):
                (fake / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
                (fake / name).chmod(0o755)
            done = subprocess.run(["bash", str(INSTALLER), "status"], capture_output=True, text=True,
                                  env={**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "HOME": "/root", "SUDO_USER": "deck"})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(f"{td}/home/deck/homebrew/plugins", done.stdout)
            self.assertNotIn("/root", done.stdout)

    @unittest.skipUnless(_has_linux_bash(), "needs Linux bash")
    def test_bash_end_to_end_on_linux(self):
        with tempfile.TemporaryDirectory(prefix="deck_bash_") as td:
            base = Path(td)
            z = base / "continue-deck-0.2.0.zip"
            _make_fake_deck_zip(z, version="0.2.0")
            pdir = base / "plugins"
            for cmd in (
                ["bash", "-n", str(INSTALLER)],
                ["bash", str(INSTALLER), "install", "--zip", str(z), "--plugins-dir", str(pdir), "--no-restart"],
                ["bash", str(INSTALLER), "status", "--plugins-dir", str(pdir)],
                ["bash", str(INSTALLER), "uninstall", "--plugins-dir", str(pdir), "--no-restart"],
            ):
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 0, f"{cmd}: {r.stdout}\n{r.stderr}")


    @unittest.skipUnless(_has_linux_bash(), "needs Linux bash")
    def test_symlinked_home_allows_install_and_status_but_refuses_plugin_links(self):
        with tempfile.TemporaryDirectory(prefix='deck_home_') as td:
            base = Path(td).resolve()
            home, alias = base / 'real-home', base / 'home-alias'
            home.mkdir()
            alias.symlink_to(home, target_is_directory=True)
            archive = home / 'release.zip'
            _make_fake_deck_zip(archive)
            env = {**os.environ, 'HOME': str(alias), 'SUDO_USER': ''}

            def invoke(action, *args):
                return subprocess.run(['bash', str(INSTALLER), action, '--no-restart', *args],
                                      env=env, capture_output=True, text=True, timeout=30)

            result = invoke('status')
            self.assertEqual(result.returncode, 0, result.stderr)
            result = invoke('install', '--zip', str(alias / 'release.zip'))
            self.assertEqual(result.returncode, 0, result.stderr)
            target = home / 'homebrew/plugins/Continue'
            self.assertTrue((target / 'main.py').is_file())
            result = invoke('status')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(str(home / 'homebrew/plugins'), result.stdout)
            result = invoke('uninstall')
            self.assertEqual(result.returncode, 0, result.stderr)
            outside = base / 'outside'
            outside.mkdir()
            for linked in (target, target.parent, home / 'homebrew'):
                with self.subTest(linked=linked):
                    # The persistent lock inode must not be removed by the
                    # installer (waiters may hold it). Clean it only in this
                    # isolated fixture before replacing its parent with a link.
                    (home / 'homebrew/plugins.continue.lifecycle.lock').unlink(missing_ok=True)
                    if linked.exists():
                        linked.rmdir()
                    linked.symlink_to(outside, target_is_directory=True)
                    for action in ('status', 'install'):
                        result = invoke(action, '--zip', str(archive))
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn('symlinked path component', result.stderr)
                    self.assertEqual(list(outside.iterdir()), [])
                    linked.unlink()


def _engine():
    return INSTALLER.read_text().split("python3 - <<'PY'\n", 1)[1].split('\nPY\n', 1)[0]


def _run_engine(plugins, action, archive, prefix=''):
    return subprocess.run([sys.executable, '-B', '-'], input=prefix + _engine(), capture_output=True,
                          text=True, timeout=30, env={**os.environ,
                          'CONTINUE_DECK_ACTION': action, 'CONTINUE_DECK_ZIP': str(archive),
                          'CONTINUE_DECK_SHA256': '', 'CONTINUE_DECK_VERSION': '',
                          'CONTINUE_DECK_PLUGINS_DIR': str(plugins), 'CONTINUE_DECK_DRY_RUN': '0'})


@pytest.mark.parametrize('action', ['status', 'install', 'uninstall'])
@pytest.mark.parametrize('point', ['backup', 'promote'])
def test_interrupted_deck_replacement_recovers_before_lifecycle(tmp_path, action, point):
    archive = tmp_path / 'release.zip'
    _make_fake_deck_zip(archive, version='0.1.0')
    plugins = tmp_path / 'plugins'
    result = _run_engine(plugins, 'install', archive)
    assert result.returncode == 0, result.stderr
    target = plugins / 'Continue'
    (target / 'old.txt').write_text('old release')
    data = tmp_path / 'data/Continue/notes.json'
    data.parent.mkdir(parents=True)
    data.write_text('{}')
    _make_fake_deck_zip(archive, version='0.2.0')
    prefix = '''
import os
_replace = os.replace
def interrupted_replace(src, dst, *args, **kwargs):
    result = _replace(src, dst, *args, **kwargs)
    if %s:
        os._exit(91)
    return result
os.replace = interrupted_replace
''' % ("os.path.basename(dst).startswith('.Continue.bak.')" if point == 'backup' else "os.path.basename(dst) == 'Continue'")
    result = _run_engine(plugins, 'install', archive, prefix)
    assert result.returncode == 91, result.stderr
    transaction = plugins / '.Continue.transaction.json'
    assert json.loads(transaction.read_text())['phase'] == 'prepared'
    assert len(list(plugins.glob('.Continue.bak.*'))) == 1
    assert target.exists() == (point == 'promote')
    result = _run_engine(plugins, action, archive)
    assert result.returncode == 0, result.stderr
    assert 'Recovered previous Deck installation state' in result.stdout
    assert not transaction.exists()
    assert not list(plugins.glob('.Continue.bak.*'))
    assert not list(plugins.glob('.continue_stage_*'))
    assert data.read_text() == '{}'
    if action == 'status':
        assert (target / 'old.txt').read_text() == 'old release'
        assert 'v0.1.0' in result.stdout
    elif action == 'install':
        assert json.loads((target / 'RELEASE.json').read_text())['version'] == '0.2.0'
    else:
        assert not target.exists()


def _interrupt_deck_deletion(tmp_path, phase, completed=False):
    archive = tmp_path / 'release.zip'
    plugins = tmp_path / 'plugins'
    target = plugins / 'Continue'
    if phase != 'first-target':
        _make_fake_deck_zip(archive, version='0.1.0')
        result = _run_engine(plugins, 'install', archive)
        assert result.returncode == 0, result.stderr
        (target / 'old.txt').write_text('old release')
    _make_fake_deck_zip(archive, version='0.2.0')
    transaction = plugins / '.Continue.transaction.json'
    if phase != 'backup':
        # Stop after promotion, leaving a prepared transaction for rollback.
        result = _run_engine(plugins, 'install', archive, '''
import os
_replace = os.replace
def interrupted_replace(src, dst, *args, **kwargs):
    result = _replace(src, dst, *args, **kwargs)
    if os.path.basename(dst) == 'Continue':
        os._exit(91)
    return result
os.replace = interrupted_replace
''')
        assert result.returncode == 91, result.stderr
    prefix = '''
import os, shutil
from pathlib import Path
_rmtree = shutil.rmtree
def interrupted_rmtree(path, *args, **kwargs):
    path = Path(path)
    if %s:
        # Leave content after both ownership markers have been unlinked.
        (path / 'plugin.json').unlink()
        (path / 'RELEASE.json').unlink()
        assert (path / 'main.py').is_file()
        if %r:
            _rmtree(path, *args, **kwargs)
        os._exit(92)
    return _rmtree(path, *args, **kwargs)
shutil.rmtree = interrupted_rmtree
''' % ("path.name.startswith('.Continue.bak.')" if phase == 'backup' else "path.name == 'Continue'", completed)
    result = _run_engine(plugins, 'install' if phase == 'backup' else 'status', archive, prefix)
    assert result.returncode == 92, result.stderr
    record = json.loads(transaction.read_text())
    doomed = plugins / record['backup'] if phase == 'backup' else target
    assert record['phase'] == ('deleting_backup' if phase == 'backup' else 'deleting_target')
    assert record['deleting_path'] == str(doomed)
    assert type(record['deleting_dev']) is int
    assert type(record['deleting_ino']) is int and record['deleting_ino'] != 0
    if not completed:
        assert (record['deleting_dev'], record['deleting_ino']) == (doomed.stat().st_dev, doomed.stat().st_ino)
    assert doomed.exists() is not completed
    assert not (doomed / 'plugin.json').exists()
    assert not (doomed / 'RELEASE.json').exists()
    return archive, plugins, target, transaction


@pytest.mark.parametrize('phase', ['backup', 'target', 'first-target'])
@pytest.mark.parametrize('completed', [False, True])
@pytest.mark.parametrize('action', ['status', 'install', 'uninstall'])
def test_interrupted_deck_deletion_resumes_after_marker_removal(tmp_path, phase, completed, action):
    archive, plugins, target, transaction = _interrupt_deck_deletion(tmp_path, phase, completed)
    data = tmp_path / 'data/Continue/notes.json'
    data.parent.mkdir(parents=True)
    data.write_text('{}')
    result = _run_engine(plugins, action, archive)
    assert result.returncode == 0, result.stderr
    assert not transaction.exists()
    assert not list(plugins.glob('.Continue.bak.*'))
    assert not list(plugins.glob('.continue_stage_*'))
    assert data.read_text() == '{}'
    if action == 'uninstall' or (action == 'status' and phase == 'first-target'):
        assert not target.exists()
    else:
        expected = '0.1.0' if action == 'status' and phase == 'target' else '0.2.0'
        assert json.loads((target / 'RELEASE.json').read_text())['version'] == expected
        if expected == '0.1.0':
            assert (target / 'old.txt').read_text() == 'old release'


@pytest.mark.parametrize('phase', ['backup', 'target', 'first-target'])
def test_deck_deletion_preserves_replacement_directory(tmp_path, phase):
    archive, plugins, target, transaction = _interrupt_deck_deletion(tmp_path, phase)
    record = json.loads(transaction.read_text())
    doomed = plugins / record['backup'] if phase == 'backup' else target
    moved = tmp_path / 'partial-owned'
    doomed.rename(moved)
    doomed.mkdir()
    sentinel = doomed / 'foreign-keep.txt'
    sentinel.write_text('foreign: preserve me')
    assert (doomed.stat().st_dev, doomed.stat().st_ino) != (record['deleting_dev'], record['deleting_ino'])
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    result = _run_engine(plugins, 'status', archive)
    assert result.returncode != 0
    assert 'Unowned replacement directory at Deck deletion path; files preserved' in result.stderr
    assert sentinel.read_text() == 'foreign: preserve me'
    assert (moved / 'main.py').is_file()
    assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before


@pytest.mark.parametrize('identity,value', [('deleting_dev', None), ('deleting_ino', None),
                                         ('deleting_dev', True), ('deleting_ino', True),
                                         ('deleting_ino', 0), ('deleting_ino', '1')])
def test_deck_deletion_requires_valid_journaled_identity(tmp_path, identity, value):
    archive, plugins, target, transaction = _interrupt_deck_deletion(tmp_path, 'target')
    record = json.loads(transaction.read_text())
    if value is None:
        record.pop(identity)
    else:
        record[identity] = value
    transaction.write_text(json.dumps(record))
    before = {p.relative_to(plugins): p.read_bytes() for p in plugins.rglob('*') if p.is_file()}
    result = _run_engine(plugins, 'status', archive)
    assert result.returncode != 0
    assert 'Unowned replacement directory' in result.stderr
    assert {p.relative_to(plugins): p.read_bytes() for p in plugins.rglob('*') if p.is_file()} == before


@pytest.mark.parametrize('phase', ['backup', 'target'])
@pytest.mark.parametrize('authority', ['missing', 'other-path', 'other-directory', 'prepared'])
def test_deck_deletion_authority_is_bound_and_other_directories_stay_guarded(tmp_path, phase, authority):
    archive, plugins, target, transaction = _interrupt_deck_deletion(tmp_path, phase)
    record = json.loads(transaction.read_text())
    other = target if phase == 'backup' else plugins / record['backup']
    if authority == 'missing':
        record.pop('deleting_path')
    elif authority == 'other-path':
        record['deleting_path'] = str(other)
    elif authority == 'prepared':
        record['phase'] = 'prepared'
    else:
        # The phase for one directory must never waive the other's ownership.
        (other / 'plugin.json').unlink()
        (other / 'RELEASE.json').unlink()
    transaction.write_text(json.dumps(record))
    before = {p.relative_to(plugins): p.read_bytes() for p in plugins.rglob('*') if p.is_file()}
    result = _run_engine(plugins, 'uninstall', archive)
    assert result.returncode != 0
    expected = 'Invalid Deck deletion path' if authority in ('missing', 'other-path') else 'Unowned'
    assert expected in result.stderr
    after = {p.relative_to(plugins): p.read_bytes() for p in plugins.rglob('*') if p.is_file()}
    assert after == before


def test_deck_target_deletion_authority_is_revoked_before_backup_restoration(tmp_path):
    archive, plugins, target, transaction = _interrupt_deck_deletion(tmp_path, 'target')
    result = _run_engine(plugins, 'status', archive, '''
import os
_replace = os.replace
def interrupted_replace(src, dst, *args, **kwargs):
    result = _replace(src, dst, *args, **kwargs)
    if os.path.basename(dst) == 'Continue':
        os._exit(93)
    return result
os.replace = interrupted_replace
''')
    assert result.returncode == 93, result.stderr
    pending = json.loads(transaction.read_text())
    assert pending['phase'] == 'prepared'
    assert 'deleting_path' not in pending
    assert 'deleting_dev' not in pending
    assert 'deleting_ino' not in pending
    assert (target / 'old.txt').read_text() == 'old release'
    result = _run_engine(plugins, 'status', archive)
    assert result.returncode == 0, result.stderr
    assert (target / 'old.txt').read_text() == 'old release'
    assert not transaction.exists()


def test_legacy_deck_backup_recovers_but_unowned_backup_is_preserved(tmp_path):
    archive = tmp_path / 'release.zip'
    _make_fake_deck_zip(archive)
    plugins = tmp_path / 'plugins'
    result = _run_engine(plugins, 'install', archive)
    assert result.returncode == 0, result.stderr
    (plugins / 'Continue').rename(plugins / '.Continue.bak.123')
    result = _run_engine(plugins, 'status', archive)
    assert result.returncode == 0, result.stderr
    assert 'Recovered previous Continue plugin' in result.stdout
    assert (plugins / 'Continue/main.py').is_file()
    unrelated = plugins / '.Continue.bak.456'
    unrelated.mkdir()
    (unrelated / 'keep').write_text('foreign')
    result = _run_engine(plugins, 'uninstall', archive)
    assert result.returncode != 0
    assert (unrelated / 'keep').read_text() == 'foreign'
    assert (plugins / 'Continue/main.py').is_file()


@pytest.mark.parametrize('action', ['status', 'install', 'uninstall'])
def test_deck_lifecycle_lock_serializes_operations(tmp_path, action):
    archive = tmp_path / 'release.zip'
    _make_fake_deck_zip(archive)
    plugins = tmp_path / 'plugins'
    # Hold an independent lock handle while the real entry point runs.
    definitions = _engine().split('\ntry:\n    raise SystemExit(main())', 1)[0]
    prefix = definitions + '\nheld = _lifecycle_lock(Path(os.environ["CONTINUE_DECK_PLUGINS_DIR"]))\n'
    result = _run_engine(plugins, action, archive, prefix)
    assert result.returncode != 0
    assert 'lifecycle operation' in result.stderr
    assert not plugins.exists()


if __name__ == "__main__":
    unittest.main()
