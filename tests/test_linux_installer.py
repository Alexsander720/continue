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
                     "if action == 'status':", "if action == 'uninstall':", 'continue-bp.service',
                     'steam -cef-enable-debugging'):
            self.assertIn(word, text)
        self.assertNotIn('sudo ', text)

    @unittest.skipUnless(BASH, 'bash unavailable')
    def test_bash_syntax(self):
        result = subprocess.run([BASH, '-n'], input=SCRIPT.read_bytes(), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))

    def test_embedded_installer_python_is_valid(self):
        import ast
        blocks = [m[1] for m in re.findall(r"python3 -(?: \"\$1\")? <<'(PY(?:_LIFECYCLE|_ANCHOR)?)'\n(.*?)\n\1", SCRIPT.read_text(), re.S)]
        self.assertGreaterEqual(len(blocks), 3)
        for block in blocks:
            ast.parse(block)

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



import pytest

WSL = shutil.which('wsl.exe') if os.name == 'nt' else None



def linux(path):
    text = str(Path(path).absolute()).replace('\\', '/')
    return '/mnt/' + text[0].lower() + text[2:] if os.name == 'nt' else text


def command(args, env=None, timeout=60):
    values = {'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1',
              'CONTINUE_NO_WIN_TOAST': '1', **(env or {})}
    if WSL:
        args = [WSL, '--exec', '/usr/bin/env', *(k + '=' + v for k, v in values.items()), *args]
        values = os.environ.copy()
    else:
        values = {**os.environ, **values}
    return subprocess.run(args, env=values, capture_output=True, text=True, encoding='utf-8', timeout=timeout)


SERVICE = r'''
import fcntl, http.server, json, os, pathlib, sys, threading, time, urllib.request
root = pathlib.Path(sys.argv[sys.argv.index('--root') + 1])
if sys.argv[1] == 'status':
    print((root / 'service_ready.json').read_text())
    sys.exit(0)
if sys.argv[1] == 'stop':
    try:
        ready = json.loads((root / 'service_ready.json').read_text())
        req = urllib.request.Request('http://127.0.0.1:%s/stop' % ready['media_port'], data=b'')
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=2).close()
    except OSError:
        pass
    sys.exit(0)
if (pathlib.Path(__file__).parent / 'fail-start').exists():
    sys.exit(7)
(root / 'had-backup-at-start').write_text(str((root / 'app-previous').exists()))
(root / 'had-journal-at-start').write_text(str(root.with_name(root.name + '.transaction.json').exists()))
version = json.loads((pathlib.Path(__file__).parents[1] / 'RELEASE.json').read_text())['version']
lock = (root / 'service.lock').open('a+b')
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
stopping = threading.Event()
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({'service': 'ContinueBigPicture', 'pid': os.getpid(), 'version': version}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        self.send_response(204); self.end_headers(); stopping.set()
    def log_message(self, *args):
        pass
server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
(root / 'service_ready.json').write_text(json.dumps({'pid': os.getpid(), 'at': time.time(),
    'media_port': server.server_port, 'version': version}))
stopping.wait(90)
server.shutdown(); server.server_close()
lock.close()
'''


@pytest.fixture
def installation(tmp_path):
    if os.name == 'nt' and not WSL:
        pytest.skip('Linux or WSL required')
    package = tmp_path / 'package'
    for folder in ('pc', 'plugin/dist'):
        (package / folder).mkdir(parents=True)
    shutil.copyfile(ROOT / 'pc/install_linux.sh', package / 'pc/install_linux.sh')
    (package / 'pc/gamehub_bp.py').write_text(SERVICE, encoding='utf-8')
    (package / 'plugin/main.py').write_text('# synthetic plugin\n')
    (package / 'plugin/dist/index.js').write_text('// synthetic frontend\n')
    (package / 'plugin/package.json').write_text('{"version":"0.1.0"}')
    root = tmp_path / 'data/continue-bp'
    bindir = tmp_path / 'bin'
    bindir.mkdir()
    ctl = bindir / 'systemctl'
    ctl.write_text('#!/usr/bin/python3\n' + r'''
import os, pathlib, subprocess, sys
root = pathlib.Path(os.environ['XDG_DATA_HOME']) / 'continue-bp'
if 'enable' in sys.argv:
    (root / 'fixture-unit-enabled').touch()
    if '--now' in sys.argv:
        subprocess.Popen(['bash', str(root / 'run.sh')], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
elif 'is-enabled' in sys.argv:
    sys.exit(0 if (root / 'fixture-unit-enabled').exists() else 1)
elif 'disable' in sys.argv:
    (root / 'fixture-unit-enabled').unlink(missing_ok=True)
elif 'stop' in sys.argv:
    subprocess.run([sys.executable, str(root / 'app/pc/gamehub_bp.py'), 'stop', '--root', str(root)], check=True)
''', encoding='utf-8', newline='\n')
    env = {'XDG_DATA_HOME': linux(tmp_path / 'data'), 'XDG_CONFIG_HOME': linux(tmp_path / 'config'),
           'PATH': linux(bindir) + ':/usr/bin:/bin'}
    result = command(['chmod', '+x', linux(ctl)])
    assert result.returncode == 0, result.stderr
    def invoke(*args):
        return command(['bash', linux(package / 'pc/install_linux.sh'), *args], env)
    yield package, root, env, invoke
    if (root / 'app/pc/gamehub_bp.py').exists():
        result = command(['/usr/bin/python3', linux(root / 'app/pc/gamehub_bp.py'), 'stop', '--root', linux(root)], env)
        assert result.returncode == 0, result.stderr


def test_relative_xdg_paths_use_home_defaults_from_any_working_directory(installation):
    package, _, env, _ = installation
    home = package.parent / 'home with spaces'
    home.mkdir()
    env.update(HOME=linux(home), XDG_DATA_HOME='relative-data/', XDG_CONFIG_HOME='relative-config/')
    root = home / '.local/share/continue-bp'
    unit = home / '.config/systemd/user/continue-bp.service'
    for name in ('caller-one', 'caller two'):
        caller = package.parent / name
        caller.mkdir()
        for args in (['status', '--no-systemd'], ['install', '--dry-run']):
            result = command(['bash', '-c', 'cd -- "$1" && shift && exec bash "$@"',
                              'test', linux(caller), linux(package / 'pc/install_linux.sh'), *args], env)
            assert result.returncode == 0, result.stdout + result.stderr
            assert f'Continue? {args[0]}: {linux(root)}' in result.stdout
            if '--dry-run' in args:
                assert f'User service path: {linux(unit)}' in result.stdout
        assert list(caller.iterdir()) == []
    assert root.with_name(root.name + '.lifecycle.lock').is_file()


@pytest.mark.parametrize('systemd', [False, True])
def test_failed_start_restores_previous_app_receipt_and_running_service(installation, systemd):
    package, root, env, invoke = installation
    mode = [] if systemd else ['--no-systemd']
    result = invoke('install', *mode)
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = (root / 'install-linux.json').read_bytes()
    (root / 'settings.json').write_text('{"language":"uk"}')
    (root / 'app/previous.txt').write_text('old release')
    old_pid = json.loads((root / 'service_ready.json').read_text())['pid']
    (package / 'plugin/package.json').write_text('{"version":"0.2.0"}')
    (package / 'pc/fail-start').touch()
    result = invoke('install', *mode)
    assert result.returncode != 0
    assert (root / 'app/previous.txt').read_text() == 'old release'
    assert (root / 'install-linux.json').read_bytes() == receipt
    ready = json.loads((root / 'service_ready.json').read_text())
    assert ready['version'] == '0.1.0' and ready['pid'] != old_pid
    assert json.loads((root / 'settings.json').read_text()) == {'language': 'uk'}
    assert not (root / 'app-previous').exists()


@pytest.mark.parametrize('action,point', [('status', 'backup'), ('install', 'backup'),
                                         ('uninstall', 'backup'), ('status', 'promote'),
                                         ('retry-recovery', 'backup')])
@pytest.mark.parametrize('systemd', [False, True])
def test_interrupted_replacement_recovers_durable_previous_state(installation, action, point, systemd):
    package, root, env, invoke = installation
    mode = [] if systemd else ['--no-systemd']
    first = invoke('install', *mode)
    assert first.returncode == 0, first.stdout + first.stderr
    receipt = (root / 'install-linux.json').read_bytes()
    launcher = (root / 'run.sh').read_bytes()
    (root / 'app/previous.txt').write_text('previous release')
    (root / 'data').mkdir()
    (root / 'data/keep.json').write_text('{}')
    (package / 'plugin/package.json').write_text('{"version":"0.2.0"}')
    script = package / 'pc/install_linux.sh'
    original = script.read_text()
    # Exit the actual embedded engine immediately AFTER a successful rename.
    # Recovery must therefore use its persisted journal in a new process.
    fault = '''
_rename = os.rename
def interrupted_rename(src, dst, *args, **kwargs):
    result = _rename(src, dst, *args, **kwargs)
    if Path(dst).name == %r:
        os._exit(91)
    return result
os.rename = interrupted_rename
''' % ('app-previous' if point == 'backup' else 'app')
    script.write_text(original.replace("action = os.environ['CONTINUE_LINUX_ACTION']",
                                       fault + "\naction = os.environ['CONTINUE_LINUX_ACTION']"), newline='\n')
    failed = invoke('install', *mode)
    assert failed.returncode == 91, failed.stdout + failed.stderr
    assert (root / 'app-previous/previous.txt').is_file()
    assert (root / 'app').exists() == (point == 'promote')
    transaction = root.with_name(root.name + '.transaction.json')
    pending = json.loads(transaction.read_text())
    assert pending['phase'] == 'prepared'
    assert pending['previous'][0] is not None
    script.write_text(original, newline='\n')
    if action == 'retry-recovery':
        (root / 'app-previous/pc/fail-start').touch()
        failed_recovery = invoke('status', *mode)
        assert failed_recovery.returncode != 0
        assert transaction.is_file(), 'Recovery authority must survive a failed rollback health check'
        assert (root / 'app/previous.txt').read_text() == 'previous release'
        (root / 'app/pc/fail-start').unlink()
        action = 'status'
    result = invoke(action, *mode)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Recovered previous Linux installation state' in result.stdout
    assert not transaction.exists()
    assert not (root / 'app-previous').exists()
    assert (root / 'data/keep.json').read_text() == '{}'
    if action == 'status':
        assert (root / 'app/previous.txt').read_text() == 'previous release'
        assert (root / 'install-linux.json').read_bytes() == receipt
        assert (root / 'run.sh').read_bytes() == launcher
        assert json.loads((root / 'service_ready.json').read_text())['version'] == '0.1.0'
    elif action == 'install':
        assert json.loads((root / 'service_ready.json').read_text())['version'] == '0.2.0'
    else:
        assert not (root / 'app').exists()


def test_legacy_owned_backup_recovers_on_status(installation):
    package, root, env, invoke = installation
    first = invoke('install', '--no-systemd')
    assert first.returncode == 0, first.stdout + first.stderr
    result = command(['/usr/bin/python3', linux(root / 'app/pc/gamehub_bp.py'), 'stop', '--root', linux(root)], env)
    assert result.returncode == 0, result.stderr
    (root / 'app').rename(root / 'app-previous')
    receipt = root / 'install-linux.json'
    pending = json.loads(receipt.read_text())
    pending.update(version='0.2.0', port=9999, systemd=True)
    receipt.write_text(json.dumps(pending))
    result = invoke('status', '--no-systemd')
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Recovered previous Linux application' in result.stdout
    assert (root / 'app/pc/gamehub_bp.py').is_file()
    assert not (root / 'app-previous').exists()
    restored = json.loads(receipt.read_text())
    assert restored['version'] == '0.1.0' and restored['port'] == 8793 and restored['systemd'] is False


def test_failed_replacement_restores_disabled_but_active_unit(installation):
    package, root, env, invoke = installation
    result = invoke('install')
    assert result.returncode == 0, result.stdout + result.stderr
    (root / 'fixture-unit-enabled').unlink()
    (package / 'pc/fail-start').touch()
    result = invoke('install')
    assert result.returncode != 0
    assert not (root / 'fixture-unit-enabled').exists()
    assert json.loads((root / 'service_ready.json').read_text())['version'] == '0.1.0'
    result = invoke('status')
    assert result.returncode == 0, result.stdout + result.stderr


def test_first_install_failure_retains_owned_recovery_for_retry(installation):
    package, root, env, invoke = installation
    (package / 'pc/fail-start').touch()
    result = invoke('install', '--no-systemd')
    assert result.returncode != 0
    assert not (root / 'app').exists()
    assert json.loads((root / 'install-linux.json').read_text())['owner'] == 'continue-bp-linux'
    assert not root.with_name(root.name + '.transaction.json').exists()
    (package / 'pc/fail-start').unlink()
    result = invoke('install', '--no-systemd')
    assert result.returncode == 0, result.stdout + result.stderr


def test_linux_unowned_backup_and_invalid_journal_preserve_files(installation):
    package, root, env, invoke = installation
    root.mkdir(parents=True)
    (root / 'install-linux.json').write_text('{"owner":"continue-bp-linux"}')
    backup = root / 'app-previous'
    backup.mkdir()
    (backup / 'keep').write_text('foreign')
    result = invoke('status', '--no-systemd')
    assert result.returncode != 0
    assert (backup / 'keep').read_text() == 'foreign'
    transaction = root.with_name(root.name + '.transaction.json')
    transaction.write_text(json.dumps({'owner': 'continue-bp-linux', 'root': linux(root),
                           'unit': env['XDG_CONFIG_HOME'] + '/systemd/user/continue-bp.service',
                           'phase': 'prepared', 'had_app': True, 'running': False, 'stage': '../outside'}))
    result = invoke('uninstall', '--no-systemd')
    assert result.returncode != 0
    assert transaction.is_file()
    assert (backup / 'keep').read_text() == 'foreign'


def test_manual_instance_stops_before_migration_to_systemd(installation):
    package, root, env, invoke = installation
    first = invoke('install', '--no-systemd')
    assert first.returncode == 0, first.stdout + first.stderr
    old_pid = json.loads((root / 'service_ready.json').read_text())['pid']
    (package / 'plugin/package.json').write_text('{"version":"0.2.0"}')
    result = invoke('install')
    assert result.returncode == 0, result.stdout + result.stderr
    ready = json.loads((root / 'service_ready.json').read_text())
    assert ready['version'] == '0.2.0' and ready['pid'] != old_pid
    assert (root / 'had-backup-at-start').read_text() == 'True'
    assert (root / 'had-journal-at-start').read_text() == 'True'
    assert not (root / 'app-previous').exists()


def test_failed_manual_to_systemd_migration_restores_manual_service(installation):
    package, root, env, invoke = installation
    first = invoke('install', '--no-systemd')
    assert first.returncode == 0, first.stdout + first.stderr
    receipt = (root / 'install-linux.json').read_bytes()
    old_pid = json.loads((root / 'service_ready.json').read_text())['pid']
    (package / 'plugin/package.json').write_text('{"version":"0.2.0"}')
    (package / 'pc/fail-start').touch()
    result = invoke('install')
    assert result.returncode != 0
    unit = Path(env['XDG_CONFIG_HOME']) / 'systemd/user/continue-bp.service'
    if os.name == 'nt':
        unit = package.parent / 'config/systemd/user/continue-bp.service'
    assert not unit.exists()
    assert (root / 'install-linux.json').read_bytes() == receipt
    assert json.loads(receipt)['systemd'] is False
    ready = json.loads((root / 'service_ready.json').read_text())
    assert ready['version'] == '0.1.0' and ready['pid'] != old_pid
    assert not (root / 'app-previous').exists()


@pytest.mark.parametrize('action', ['install', 'uninstall', 'status'])
def test_lifecycle_lock_refuses_concurrent_install_without_mutation(installation, action):
    package, root, env, invoke = installation
    root.parent.mkdir(parents=True)
    code = ('import fcntl,pathlib,subprocess,sys; p=pathlib.Path(sys.argv[1]); '
            'f=p.open("a+b"); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB); '
            'r=subprocess.run(["bash",sys.argv[2],sys.argv[3],"--no-systemd"],capture_output=True,text=True); '
            'print(r.stdout+r.stderr); sys.exit(r.returncode)')
    result = command(['/usr/bin/python3', '-c', code, linux(root.with_name(root.name + '.lifecycle.lock')),
                      linux(package / 'pc/install_linux.sh'), action], env)
    assert result.returncode != 0 and 'lifecycle operation' in result.stdout
    assert not root.exists()


def test_embedded_install_unit_uninstall_and_retained_data(installation):
    package, root, env, invoke = installation
    result = invoke('install', '--port', '8888')
    assert result.returncode == 0, result.stdout + result.stderr
    unit = Path(env['XDG_CONFIG_HOME']) / 'systemd/user/continue-bp.service'
    if os.name == 'nt':
        unit = package.parent / 'config/systemd/user/continue-bp.service'
    assert 'ExecStart="' in unit.read_text()
    assert '8888' in (root / 'run.sh').read_text()
    assert json.loads((root / 'app/RELEASE.json').read_text())['platform'] == 'linux'
    (root / 'data').mkdir(exist_ok=True)
    (root / 'data/retained.json').write_text('{}')
    result = invoke('uninstall')
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (root / 'app').exists() and not unit.exists()
    assert (root / 'data/retained.json').is_file()
    assert (root / 'install-linux.json').is_file()
    result = invoke('install')
    assert result.returncode == 0, result.stdout + result.stderr
    unit.write_text('unrelated service')
    result = invoke('install')
    assert result.returncode != 0 and unit.read_text() == 'unrelated service'


@pytest.mark.parametrize('layout', ['home-default', 'home-xdg', 'xdg-alias'])
def test_symlinked_home_and_xdg_anchors_allow_status_and_install(installation, layout):
    package, original_root, env, invoke = installation
    base = package.parent
    alias = base / 'home-alias'
    result = command(['ln', '-s', linux(base), linux(alias)])
    assert result.returncode == 0, result.stderr
    env['HOME'] = linux(alias)
    env['SUDO_USER'] = ''
    root = original_root
    mode = []
    if layout == 'home-default':
        env.update(XDG_DATA_HOME='', XDG_CONFIG_HOME='')
        root = base / '.local/share/continue-bp'
        mode = ['--no-systemd']
    elif layout == 'home-xdg':
        env.update(XDG_DATA_HOME=linux(alias / 'data'), XDG_CONFIG_HOME=linux(alias / 'config'))
    else:
        for name in ('data', 'config'):
            (base / name).mkdir(exist_ok=True)
            result = command(['ln', '-s', linux(base / name), linux(base / (name + '-alias'))])
            assert result.returncode == 0, result.stderr
        env.update(XDG_DATA_HOME=linux(base / 'data-alias'), XDG_CONFIG_HOME=linux(base / 'config-alias'))
    try:
        for action in ('status', 'install', 'status'):
            result = invoke(action, *mode)
            assert result.returncode == 0, result.stdout + result.stderr
        assert (root / 'app/pc/gamehub_bp.py').is_file()
        assert json.loads((root / 'install-linux.json').read_text())['owner'] == 'continue-bp-linux'
    finally:
        result = invoke('uninstall', *mode)
        assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('linked', ['root', 'unit-parent', 'receipt', 'app', 'staging'])
@pytest.mark.parametrize('action', ['status', 'install'])
def test_links_below_canonical_anchors_are_refused(installation, linked, action):
    package, root, env, invoke = installation
    outside = package.parent / 'outside'
    outside.mkdir()
    if linked == 'root':
        root.parent.mkdir(parents=True)
        target = root
    elif linked == 'unit-parent':
        target = package.parent / 'config/systemd'
        target.parent.mkdir(parents=True)
    else:
        root.mkdir(parents=True)
        (root / 'install-linux.json').write_text('{"owner":"continue-bp-linux"}')
        target = root / {'receipt': 'install-linux.json', 'app': 'app', 'staging': 'app-previous'}[linked]
        target.unlink(missing_ok=True)
    result = command(['ln', '-s', linux(outside), linux(target)])
    assert result.returncode == 0, result.stderr
    result = invoke(action, '--no-systemd')
    assert result.returncode != 0, result.stdout + result.stderr
    assert 'Linked' in result.stderr, result.stderr
    assert list(outside.iterdir()) == []
