"""Linux installer contract and platform defaults, without touching live services."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'pc/install_linux.sh'
BASH = None
if os.name == 'nt':
    for candidate in (
        Path(os.environ.get('ProgramFiles', '')) / 'Git/bin/bash.exe',
        Path(os.environ.get('ProgramFiles', '')) / 'Git/usr/bin/bash.exe',
    ):
        if candidate.is_file():
            BASH = str(candidate)
            break
else:
    BASH = shutil.which('bash')


def service():
    spec = importlib.util.spec_from_file_location('linux_bp_test', ROOT / 'pc/gamehub_bp.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LinuxInstallerTests(unittest.TestCase):
    def test_script_structure_and_lf(self):
        raw = SCRIPT.read_bytes()
        self.assertNotIn(b'\r', raw)
        text = raw.decode()
        for word in ('set -euo pipefail', '--port', '--no-systemd', '--dry-run',
                     'install)', 'status)', 'uninstall)', 'continue-bp.service',
                     'steam -cef-enable-debugging'):
            self.assertIn(word, text)
        self.assertNotIn('sudo ', text)

    @unittest.skipUnless(BASH, 'bash unavailable')
    def test_bash_syntax(self):
        result = subprocess.run([BASH, '-n'], input=SCRIPT.read_bytes(), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))

    def test_embedded_installer_python_is_valid(self):
        import ast
        blocks = re.findall(r"python3 - <<'PY'\n(.*?)\nPY", SCRIPT.read_text(), re.S)
        self.assertGreaterEqual(len(blocks), 2)
        for block in blocks:
            ast.parse(block)

    def test_embedded_install_unit_uninstall_and_retained_data(self):
        """Exercise actual installer file operations even on Windows, in a fake home."""
        blocks = re.findall(r"python3 - <<'PY'\n(.*?)\nPY", SCRIPT.read_text(), re.S)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            source = base / 'distribution'
            for name, content in {'plugin/main.py': '# fixture', 'plugin/dist/index.js': '// fixture',
                                  'pc/gamehub_bp.py': '# fixture',
                                  'plugin/package.json': '{"version":"0.1.7"}'}.items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
            root = base / 'profile with spaces/continue-bp'
            unit = base / 'config/systemd/user/continue-bp.service'
            env = {**os.environ, 'CONTINUE_LINUX_SOURCE': str(source), 'CONTINUE_LINUX_ROOT': str(root),
                   'CONTINUE_LINUX_UNIT': str(unit), 'CONTINUE_LINUX_ACTION': 'install',
                   'CONTINUE_LINUX_PORT': '8888', 'CONTINUE_LINUX_NO_SYSTEMD': '0'}
            def run(block, expected=0):
                proc = subprocess.run([sys.executable, '-c', block], env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
            run(blocks[0])
            run(blocks[1])
            self.assertEqual(json.loads((root / 'app/RELEASE.json').read_text())['platform'], 'linux')
            self.assertIn('ExecStart="', unit.read_text())
            self.assertIn('8888', (root / 'run.sh').read_text())
            (root / 'data').mkdir()
            (root / 'data/retained.json').write_text('{}')
            env['CONTINUE_LINUX_ACTION'] = 'uninstall'
            run(blocks[0])
            run(blocks[1])
            self.assertFalse((root / 'app').exists())
            self.assertFalse(unit.exists())
            self.assertTrue((root / 'data/retained.json').is_file())
            self.assertTrue((root / 'install-linux.json').is_file())
            env['CONTINUE_LINUX_ACTION'] = 'install'
            run(blocks[0])
            run(blocks[1])
            # A service with the same name but different ownership must survive.
            unit.write_text('unrelated service')
            run(blocks[0], expected=1)
            self.assertEqual(unit.read_text(), 'unrelated service')

    def test_linux_default_config_does_not_import_winreg(self):
        mod = service()
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            steam = home / '.local/share/Steam'
            (steam / 'steamapps').mkdir(parents=True)
            app = home / 'app'
            app.mkdir()
            (app / 'RELEASE.json').write_text(json.dumps({'version': '0.1.7', 'channel': 'public'}))
            with patch.object(mod, 'is_windows', return_value=False), \
                    patch.object(mod.Path, 'home', return_value=home), \
                    patch.dict(os.environ, {}, clear=True):
                config = mod.Config(app)
            self.assertEqual(config.root, home / '.local/share/continue-bp')
            self.assertEqual(config.steam, steam)

    @unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('bash'), 'needs Linux bash')
    def test_install_status_uninstall_and_dry_run(self):
        with tempfile.TemporaryDirectory(prefix='continue fixture ') as temporary:
            home = Path(temporary)
            env = {**os.environ, 'HOME': str(home), 'XDG_DATA_HOME': str(home / '.local/share'),
                   'XDG_CONFIG_HOME': str(home / '.config')}
            def run(*args):
                result = subprocess.run(['bash', str(SCRIPT), *args], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result
            run('install', '--no-systemd', '--port', '8888', '--dry-run')
            self.assertEqual(list(home.iterdir()), [])
            run('install', '--no-systemd', '--port', '8888')
            destination = home / '.local/share/continue-bp'
            self.assertTrue((destination / 'app/pc/gamehub_bp.py').is_file())
            launcher = destination / 'run.sh'
            self.assertIn('--media-port', launcher.read_text())
            self.assertIn('8888', launcher.read_text())
            run('status', '--no-systemd')
            # Build the frontend from the installed assets.
            proc = subprocess.run([sys.executable, str(destination / 'app/pc/gamehub_bp.py'),
                                   'bundle', '--root', str(destination)], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            # Construct and close the actual plugin backend with networking denied.
            worker = '''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + '/app/pc')
import gamehub_bp
def audit(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'urllib.Request'):
        raise OSError('Network denied by Linux startup test')
sys.addaudithook(audit)
root = Path(sys.argv[1])
config = gamehub_bp.Config(root / 'app', root=root, steam=root / 'fixture-steam')
backend = gamehub_bp.Backend(config)
try:
    assert backend.call('get_settings', [])['standalone']
    update = backend.call('check_update', [])
    assert update['current'] == config.version and not update['available']
finally:
    backend.close()
'''
            proc = subprocess.run([sys.executable, '-c', worker, str(destination)], env=env,
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            run('uninstall', '--no-systemd')
            self.assertFalse((destination / 'app').exists())


if __name__ == '__main__':
    unittest.main()
