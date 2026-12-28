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
if root.exists() and not receipt.is_file():
    sys.exit('Destination already exists without a Linux install receipt; move it aside first')
if receipt.exists():
    try:
        owned = json.loads(receipt.read_text())
        assert owned.get('owner') == 'continue-bp-linux'
    except (ValueError, AssertionError):
        sys.exit('Invalid Linux install receipt; nothing changed')
if unit.exists() and not unit.read_text().startswith('# Continue? managed Linux user service\n'):
    sys.exit('User service belongs to another installation; nothing changed')
if unit.exists() and os.environ['CONTINUE_LINUX_NO_SYSTEMD'] == '1':
    sys.exit('A managed user service exists; omit --no-systemd to manage it safely')
if os.environ['CONTINUE_LINUX_ACTION'] == 'install':
    source = Path(os.environ['CONTINUE_LINUX_SOURCE'])
    for name in ('plugin/main.py', 'plugin/dist/index.js', 'pc/gamehub_bp.py', 'plugin/package.json'):
        if not (source / name).is_file():
            sys.exit('Use the complete Continue source checkout or extracted PC package')
PY

# Hold one advisory lifecycle lock across validation, service stop, swap and health.
# Keep it beside the profile so a first install need not claim an unreceipted root.
python3 - <<'PY_LIFECYCLE'
import fcntl, json, os, re, shlex, shutil, subprocess, sys, tempfile, time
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
for path in (receipt, root / 'app', root / 'app-previous', root / 'run.sh', root / 'service.lock', root / 'service_ready.json'):
    safe(path)
if root.exists() and not receipt.is_file():
    sys.exit('Destination has no Linux install receipt')
if receipt.exists() and json.loads(receipt.read_text()).get('owner') != 'continue-bp-linux':
    sys.exit('Invalid Linux install receipt')
if unit.exists() and not unit.read_text().startswith('# Continue? managed Linux user service\n'):
    sys.exit('User service belongs to another installation')
if unit.exists() and not systemd:
    sys.exit('Managed user service requires systemd mode')

def ctl(*args):
    subprocess.run(['systemctl', '--user', *args], check=True)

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
    until = time.monotonic() + 15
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
backup = safe(root / 'app-previous')
if backup.exists():
    sys.exit('Previous application backup exists; preserve it before reinstalling')
root.mkdir(parents=True, exist_ok=True)
# Record ownership early so an interrupted first install remains recoverable.
previous = {path: path.read_bytes() if path.exists() else None for path in (receipt, root / 'run.sh', unit)}
stage = None
swapped = False
stopped = False
try:
    stage = safe(Path(tempfile.mkdtemp(prefix='app-stage-', dir=root)))
    receipt.write_text(json.dumps({'owner': 'continue-bp-linux', 'version': version, 'port': int(os.environ['CONTINUE_LINUX_PORT']), 'systemd': systemd}) + '\n')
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
    stop()
    stopped = True
    app = safe(root / 'app')
    if app.exists():
        app.rename(backup)
    stage.rename(app)
    swapped = True
    launcher = '#!/usr/bin/env bash\nset -euo pipefail\nexec ' + ' '.join(shlex.quote(str(arg)) for arg in
        (sys.executable, root / 'app/pc/gamehub_bp.py', 'run', '--root', root,
         '--media-port', os.environ['CONTINUE_LINUX_PORT'])) + '\n'
    (root / 'run.sh').write_text(launcher)
    (root / 'run.sh').chmod(0o700)
    if systemd:
        unit.parent.mkdir(parents=True, exist_ok=True)
        escape = lambda text: str(text).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$')
        unit.write_text('# Continue? managed Linux user service\n'
            '[Unit]\nDescription=Continue? Steam Big Picture\nAfter=graphical-session.target\n\n'
            '[Service]\nType=simple\nExecStart="' + escape(root / 'run.sh') + '"\n'
            'Restart=on-failure\nRestartSec=5\nUMask=0077\n\n[Install]\nWantedBy=default.target\n')
    start(version)
except BaseException:
    if swapped:
        stop()
        shutil.rmtree(safe(root / 'app'))
    if backup.exists():
        backup.rename(root / 'app')
    if systemd and previous[unit] is None and unit.exists():
        subprocess.run(['systemctl', '--user', 'disable', 'continue-bp.service'], check=False)
    for path, content in previous.items():
        safe(path)
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(content)
    prev_meta = json.loads(previous[receipt]) if previous[receipt] is not None else None
    prev_systemd = bool(prev_meta.get('systemd')) if prev_meta is not None else False
    if systemd and not prev_systemd:
        ctl('daemon-reload')
    if stopped and prev_meta is not None and (root / 'run.sh').exists():
        start(prev_meta['version'], use_systemd=prev_systemd)
    elif prev_systemd:
        ctl('daemon-reload')
    raise
else:
    if backup.exists():
        shutil.rmtree(safe(backup))
    print('Installed and healthy. Manual start: bash ' + shlex.quote(str(root / 'run.sh')))
finally:
    if stage is not None and stage.exists():
        shutil.rmtree(safe(stage))
PY_LIFECYCLE
