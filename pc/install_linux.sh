#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo 'Usage: bash pc/install_linux.sh [install|status|uninstall] [--port 8793] [--no-systemd] [--dry-run]'
    echo '--port is where Continue? serves its pictures and videos; the debugging port of Steam stays 127.0.0.1:8080.'
}

action=install
port=8793
no_systemd=0
dry_run=0
case "${1:-}" in
    install|status|uninstall) action=$1; shift ;;
esac
while (($#)); do
    case "$1" in
        --port) [[ $# -ge 2 ]] || { usage; exit 2; }; port=$2; shift 2 ;;
        --no-systemd) no_systemd=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
[[ "$port" =~ ^[0-9]{1,5}$ ]] && ((10#$port >= 1024 && 10#$port <= 65535 && 10#$port != 8080)) || {
    echo 'Port must be 1024..65535 and different from Steam debugging port 8080.' >&2; exit 2;
}
command -v python3 >/dev/null || { echo 'Install Python 3.10+ first.' >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else "Python 3.10+ is required")'

source_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
# Resolve only the trusted home/XDG anchors. Paths below them still go through
# the strict component checks, including receipts, units and lifecycle staging.
canonical_anchor() {
    python3 - "$1" <<'PY_ANCHOR'
import os, sys
raw = sys.argv[1]
if any(ord(c) < 32 for c in raw):
    sys.exit('Control characters in installation paths are not supported')
print(os.path.realpath(raw))
PY_ANCHOR
}
data_home=${XDG_DATA_HOME:-}
config_home=${XDG_CONFIG_HOME:-}
[[ "$data_home" == /* ]] || data_home=$HOME/.local/share
[[ "$config_home" == /* ]] || config_home=$HOME/.config
data_home=$(canonical_anchor "$data_home")
config_home=$(canonical_anchor "$config_home")
root=$data_home/continue-bp
unit=$config_home/systemd/user/continue-bp.service
export CONTINUE_LINUX_SOURCE="$source_root" CONTINUE_LINUX_ROOT="$root" CONTINUE_LINUX_UNIT="$unit"
export CONTINUE_LINUX_PORT="$port" CONTINUE_LINUX_ACTION="$action" CONTINUE_LINUX_NO_SYSTEMD="$no_systemd"

echo "Continue? $action: $root"
if [[ "$action" == install ]]; then
    echo 'Continue? adds itself to Big Picture through the local debugging port of Steam, 127.0.0.1:8080.'
    echo 'Close your games, exit Steam and start it like this: steam -cef-enable-debugging'
    echo 'To have it every time, copy your Steam launcher (.desktop) into ~/.local/share/applications and add'
    echo '  -cef-enable-debugging to its Exec=steam line. Leave the rest of the line as it is, %U too.'
    echo 'While the port is open, other programs on this PC can control the windows of Steam through it too.'
    echo 'This installer does not change Steam, start it or restart it.'
fi
if ((dry_run)); then
    echo "Dry run, nothing is written. Would $action the program; user service: $( ((no_systemd)) && echo no || echo yes ); port: $port."
    echo "User service path: $unit"
    exit 0
fi

# Preflight ownership/path validation before any service changes or file writes.
python3 - <<'PY'
import json, os
from pathlib import Path
import sys
root = Path(os.environ['CONTINUE_LINUX_ROOT']).absolute()
unit = Path(os.environ['CONTINUE_LINUX_UNIT']).absolute()
for path in (root, unit):
    if any(ord(c) < 32 for c in str(path)):
        sys.exit('Control characters in installation paths are not supported')
    for part in (path, *path.parents):
        if part.is_symlink():
            sys.exit('Linked installation paths are refused')
receipt = root / 'install-linux.json'
for owned_path in (receipt, root / 'app', root / 'run.sh'):
    if owned_path.is_symlink():
        sys.exit('Linked installation files are refused')
if os.environ['CONTINUE_LINUX_ACTION'] == 'install':
    source = Path(os.environ['CONTINUE_LINUX_SOURCE'])
    for name in ('plugin/main.py', 'plugin/dist/index.js', 'pc/gamehub_bp.py', 'plugin/package.json'):
        if not (source / name).is_file():
            sys.exit('Use the complete Continue source checkout or extracted PC package')
PY

# Hold one advisory lifecycle lock across validation, service stop, swap and health.
# Keep it beside the profile so a first install need not claim an unreceipted root.
python3 - <<'PY_LIFECYCLE'
import base64, fcntl, json, os, re, secrets, shlex, shutil, subprocess, sys, time
import urllib.request
from pathlib import Path

root = Path(os.environ['CONTINUE_LINUX_ROOT']).absolute()
unit = Path(os.environ['CONTINUE_LINUX_UNIT']).absolute()
source = Path(os.environ['CONTINUE_LINUX_SOURCE'])
action = os.environ['CONTINUE_LINUX_ACTION']
systemd = os.environ['CONTINUE_LINUX_NO_SYSTEMD'] == '0'

def safe(path):
    for part in (path, *path.parents):
        if part.is_symlink():
            raise RuntimeError('Linked lifecycle paths are refused')
    return path

lock_path = safe(root.with_name(root.name + '.lifecycle.lock'))
lock_path.parent.mkdir(parents=True, exist_ok=True)
lock = lock_path.open('a+b')
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    sys.exit('Another Linux lifecycle operation is running')
# Revalidate ownership under the lock; another installer may have finished after preflight.
safe(root)
safe(unit)
receipt = root / 'install-linux.json'
backup = root / 'app-previous'
transaction = safe(root.with_name(root.name + '.transaction.json'))
for path in (receipt, root / 'app', root / 'app-previous', root / 'run.sh', root / 'service.lock', root / 'service_ready.json'):
    safe(path)
if unit.exists() and not unit.read_text().startswith('# Continue? managed Linux user service\n'):
    sys.exit('User service belongs to another installation')
if unit.exists() and not systemd:
    sys.exit('Managed user service requires systemd mode')

def ctl(*args):
    subprocess.run(['systemctl', '--user', *args], check=True)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_write(path, data):
    safe(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = safe(path.with_name(path.name + '.transaction-tmp'))
    with temporary.open('wb') as stream:
        stream.write(data)
        if path == root / 'run.sh':
            os.fchmod(stream.fileno(), 0o700)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    sync_dir(path.parent)


def journal(record):
    durable_write(transaction, (json.dumps(record) + '\n').encode())


def clear_journal():
    transaction.unlink()
    sync_dir(transaction.parent)

def idle():
    path = safe(root / 'service.lock')
    if not path.exists():
        return True
    with path.open('r+b') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(handle, fcntl.LOCK_UN)
            return True
        except OSError:
            return False

def stop():
    if systemd and unit.exists():
        ctl('stop', 'continue-bp.service')
    # A manual instance can survive even when a managed unit exists or is new.
    if not idle():
        subprocess.run([sys.executable, str(root / 'app/pc/gamehub_bp.py'), 'stop', '--root', str(root)], check=True)
    until = time.monotonic() + 15
    while not idle():
        if time.monotonic() >= until:
            raise RuntimeError('Owned service did not release its lock; files preserved')
        time.sleep(0.1)

def start(version, use_systemd=None):
    use_systemd = systemd if use_systemd is None else bool(use_systemd)
    safe(root / 'service_ready.json').unlink(missing_ok=True)
    since = time.time()
    child = None
    if use_systemd:
        ctl('daemon-reload')
        ctl('enable', '--now', 'continue-bp.service')
    else:
        child = subprocess.Popen(['bash', str(root / 'run.sh')], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    until = time.monotonic() + 30
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < until:
        if child is not None and child.poll() is not None:
            raise RuntimeError('Service exited before readiness')
        try:
            ready = json.loads(safe(root / 'service_ready.json').read_text())
            port = ready['media_port']
            if type(port) is not int or not 1024 <= port <= 65535:
                raise ValueError('Invalid media port')
            if ready.get('at', 0) >= since and ready.get('version') == version:
                with opener.open(f'http://127.0.0.1:{port}/__continue_health', timeout=1) as response:
                    health = json.loads(response.read(8192))
                if (health.get('service') == 'ContinueBigPicture' and health.get('pid') == ready.get('pid')
                        and health.get('version') == version and not idle()):
                    return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.1)
    raise RuntimeError('Service failed fresh owned readiness')


def recover():
    if not transaction.exists():
        # Upgrade path for an interruption made by an older installer. Only a
        # receipted public Linux application may be recovered without a journal.
        if backup.exists():
            meta = json.loads(receipt.read_text()) if receipt.is_file() else {}
            release = safe(backup / 'RELEASE.json')
            old = json.loads(release.read_text()) if release.is_file() else {}
            if (meta.get('owner') != 'continue-bp-linux' or old.get('channel') != 'public'
                    or old.get('platform') != 'linux' or not safe(backup / 'pc/gamehub_bp.py').is_file()
                    or not re.fullmatch(r'\d+\.\d+\.\d+', str(old.get('version', '')))
                    or (root / 'app').exists()):
                raise RuntimeError('Unowned or ambiguous previous application backup; files preserved')
            # Old installers wrote the *new* receipt before the first rename.
            # Recover its version/mode/port from the surviving old application
            # and launcher so a later rollback does not expect a wrong version.
            launcher = safe(root / 'run.sh')
            args = shlex.split(launcher.read_text(), comments=True)
            port = args[args.index('--media-port') + 1]
            if not port.isdigit() or not 1024 <= int(port) <= 65535:
                raise RuntimeError('Invalid previous launcher port; backup preserved')
            meta.update(version=old['version'], systemd=unit.exists(), port=int(port))
            durable_write(receipt, (json.dumps(meta) + '\n').encode())
            backup.rename(root / 'app')
            sync_dir(root)
            print('Recovered previous Linux application.')
        return
    record = json.loads(transaction.read_text())
    if (record.get('owner') != 'continue-bp-linux' or record.get('root') != str(root)
            or record.get('unit') != str(unit) or record.get('phase') not in ('prepared', 'healthy')
            or type(record.get('had_app')) is not bool or type(record.get('running')) is not bool
            or not re.fullmatch(r'app-stage-[A-Za-z0-9_-]+', record.get('stage', ''))):
        raise RuntimeError('Invalid Linux recovery transaction; files preserved')
    paths = (receipt, root / 'run.sh', unit)
    previous = record['previous']
    if not isinstance(previous, list) or len(previous) != len(paths):
        raise RuntimeError('Invalid previous Linux installation state')
    contents = [base64.b64decode(value, validate=True) if value is not None else None for value in previous]
    prev_meta = json.loads(contents[0]) if contents[0] is not None else None
    if prev_meta is not None and prev_meta.get('owner') != 'continue-bp-linux':
        raise RuntimeError('Invalid previous Linux receipt')
    stage = safe(root / record['stage'])
    if record['phase'] == 'healthy':
        if not safe(root / 'app/pc/gamehub_bp.py').is_file():
            raise RuntimeError('Healthy replacement is missing; recovery files preserved')
        if backup.exists():
            shutil.rmtree(safe(backup))
    else:
        # If the process died after the backup rename, restore a runnable path
        # before stopping an owned service. This also makes retries idempotent.
        if backup.exists() and not (root / 'app').exists():
            backup.rename(root / 'app')
            sync_dir(root)
        stop()
        if backup.exists():
            if (root / 'app').exists():
                shutil.rmtree(safe(root / 'app'))
            backup.rename(root / 'app')
            sync_dir(root)
        elif not record['had_app'] and (root / 'app').exists():
            shutil.rmtree(safe(root / 'app'))
        if systemd and contents[2] is None and unit.exists():
            subprocess.run(['systemctl', '--user', 'disable', 'continue-bp.service'], check=False)
        for path, content in zip(paths, contents):
            if content is None:
                if path == receipt:
                    # Like uninstall, retain ownership of any newly created
                    # runtime data after a failed first install.
                    durable_write(path, b'{"owner":"continue-bp-linux","recovered":true}\n')
                    continue
                safe(path).unlink(missing_ok=True)
                if path.parent.exists():
                    sync_dir(path.parent)
            else:
                durable_write(path, content)
        if systemd:
            ctl('daemon-reload')
        if record['running'] and prev_meta is not None and (root / 'run.sh').exists():
            start(prev_meta['version'], use_systemd=prev_meta.get('systemd', False))
        if systemd and contents[2] is not None:
            ctl('enable' if record.get('enabled', False) else 'disable', 'continue-bp.service')
        print('Recovered previous Linux installation state.')
    if stage.exists():
        shutil.rmtree(stage)
    sync_dir(root)
    clear_journal()


recover()
if root.exists() and not receipt.is_file():
    sys.exit('Destination has no Linux install receipt')
if receipt.exists() and json.loads(receipt.read_text()).get('owner') != 'continue-bp-linux':
    sys.exit('Invalid Linux install receipt')

if action == 'status':
    if not (root / 'app/pc/gamehub_bp.py').is_file():
        print('Not installed (retained data may exist).')
        sys.exit(0)
    sys.exit(subprocess.call([sys.executable, str(root / 'app/pc/gamehub_bp.py'), 'status', '--root', str(root), '--json']))
if action == 'uninstall':
    if not receipt.exists():
        print('Not installed.')
        sys.exit(0)
    stop()
    if systemd and unit.exists():
        ctl('disable', 'continue-bp.service')
        unit.unlink()
        ctl('daemon-reload')
    if (root / 'app').exists():
        shutil.rmtree(safe(root / 'app'))
    safe(root / 'run.sh').unlink(missing_ok=True)
    print('Continue? removed. Settings, backgrounds and logs retained.')
    sys.exit(0)

if systemd:
    ctl('show-environment')
package = json.loads((source / 'plugin/package.json').read_text())
version = package['version']
if not re.fullmatch(r'\d+\.\d+\.\d+', version):
    sys.exit('Invalid package version')
# Record ownership early so an interrupted first install remains recoverable.
previous = {path: path.read_bytes() if path.exists() else None for path in (receipt, root / 'run.sh', unit)}
stage = None
record = None
try:
    stage = safe(root / ('app-stage-' + secrets.token_hex(8)))
    record = {'owner': 'continue-bp-linux', 'root': str(root), 'unit': str(unit), 'phase': 'prepared',
              'stage': stage.name, 'had_app': (root / 'app').exists(), 'running': not idle(),
              'enabled': bool(systemd and unit.exists() and subprocess.run(
                  ['systemctl', '--user', 'is-enabled', '--quiet', 'continue-bp.service'],
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0),
              'previous': [base64.b64encode(content).decode('ascii') if content is not None else None
                           for content in previous.values()]}
    journal(record)
    root.mkdir(parents=True, exist_ok=True)
    stage.mkdir()
    durable_write(receipt, (json.dumps({'owner': 'continue-bp-linux', 'version': version, 'port': int(os.environ['CONTINUE_LINUX_PORT']), 'systemd': systemd}) + '\n').encode())
    ignore = shutil.ignore_patterns('__pycache__', '*.pyc', '*.bak*', 'node_modules', '.git', 'logs', 'cache')
    for name in ('plugin', 'pc'):
        for path in (source / name).rglob('*'):
            if path.is_symlink():
                raise RuntimeError('Linked distribution files are refused')
        shutil.copytree(source / name, stage / name, ignore=ignore)
    for name in ('LICENSE', 'NOTICE.md'):
        if (source / name).is_file():
            shutil.copyfile(source / name, stage / name)
    (stage / 'RELEASE.json').write_text(json.dumps({'version': version, 'channel': 'public', 'platform': 'linux'}) + '\n')
    (stage / 'plugin/RELEASE.json').write_text(json.dumps({'version': version, 'channel': 'public'}) + '\n')
    # Persist the staged replacement before making its name active.
    for path in stage.rglob('*'):
        if path.is_file():
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
    for path in sorted((p for p in stage.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        sync_dir(path)
    sync_dir(stage)
    stop()
    app = safe(root / 'app')
    if app.exists():
        app.rename(backup)
        sync_dir(root)
    stage.rename(app)
    sync_dir(root)
    launcher = '#!/usr/bin/env bash\nset -euo pipefail\nexec ' + ' '.join(shlex.quote(str(arg)) for arg in
        (sys.executable, root / 'app/pc/gamehub_bp.py', 'run', '--root', root,
         '--media-port', os.environ['CONTINUE_LINUX_PORT'])) + '\n'
    durable_write(root / 'run.sh', launcher.encode())
    if systemd:
        unit.parent.mkdir(parents=True, exist_ok=True)
        escape = lambda text: str(text).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$')
        durable_write(unit, ('# Continue? managed Linux user service\n'
            '[Unit]\nDescription=Continue? Steam Big Picture\nAfter=graphical-session.target\n\n'
            '[Service]\nType=simple\nExecStart="' + escape(root / 'run.sh') + '"\n'
            'Restart=on-failure\nRestartSec=5\nUMask=0077\n\n[Install]\nWantedBy=default.target\n').encode())
    start(version)
except BaseException:
    if transaction.exists():
        recover()
    raise
else:
    record['phase'] = 'healthy'
    journal(record)
    recover()
    print('Installed and healthy. Manual start: bash ' + shlex.quote(str(root / 'run.sh')))
    print('Next steps')
    print('1. Once Steam is running with -cef-enable-debugging, open any game page in Big Picture.')
    print('   Cards work right away without an extra account.')
    print('2. Open Continue? in the Steam menu or use ... on a game page in Big Picture.')
    print('   In the ordinary Steam window, use the small button on the game banner > All settings.')
    print('3. Automatic music and Community readers stay off until you enable them.')
    print('   Smooth start of a game is optional on Windows only.')
    print('   Profile sync runs only when you choose a file or a temporary Wi-Fi transfer.')
    print('Check status with bash pc/install_linux.sh status')
    print('Remove Continue? with bash pc/install_linux.sh uninstall')
finally:
    if stage is not None and stage.exists():
        shutil.rmtree(safe(stage))
PY_LIFECYCLE
