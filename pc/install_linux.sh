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
root=${XDG_DATA_HOME:-$HOME/.local/share}/continue-bp
unit=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/continue-bp.service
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

case "$action" in
    status)
        if [[ ! -f "$root/app/pc/gamehub_bp.py" ]]; then echo 'Not installed (retained data may exist).'; exit 0; fi
        if ((!no_systemd)) && [[ -f "$unit" ]]; then
            systemctl --user status continue-bp.service --no-pager || true
        fi
        exec python3 "$root/app/pc/gamehub_bp.py" status --root "$root" --json
        ;;
    install)
        if ((!no_systemd)); then
            command -v systemctl >/dev/null || { echo 'systemctl unavailable; use --no-systemd.' >&2; exit 1; }
            systemctl --user show-environment >/dev/null || { echo 'No user systemd session; use --no-systemd.' >&2; exit 1; }
            if [[ -f "$unit" ]]; then systemctl --user stop continue-bp.service; fi
        elif [[ -f "$root/run.sh" ]]; then
            python3 "$root/app/pc/gamehub_bp.py" stop --root "$root" || true
        fi
        ;;
    uninstall)
        if [[ ! -f "$root/install-linux.json" ]]; then echo 'Not installed.'; exit 0; fi
        if ((!no_systemd)) && [[ -f "$unit" ]]; then
            systemctl --user disable --now continue-bp.service
        else
            python3 "$root/app/pc/gamehub_bp.py" stop --root "$root" || true
        fi
        ;;
esac

python3 - <<'PY'
import json, os, re, shlex, shutil, sys, tempfile
from pathlib import Path

root = Path(os.environ['CONTINUE_LINUX_ROOT']).absolute()
unit = Path(os.environ['CONTINUE_LINUX_UNIT']).absolute()
action = os.environ['CONTINUE_LINUX_ACTION']
systemd = os.environ['CONTINUE_LINUX_NO_SYSTEMD'] == '0'
if action == 'uninstall':
    app = root / 'app'
    # Resolve and check each deletion target against the owned root.
    if app.is_symlink() or not app.resolve().is_relative_to(root):
        sys.exit('Unsafe application directory; nothing removed')
    if app.exists():
        shutil.rmtree(app)
    (root / 'run.sh').unlink(missing_ok=True)
    # Keep the receipt so reinstall can recognize retained settings/cache/logs.
    if systemd:
        unit.unlink(missing_ok=True)
    print('Continue? is removed. Settings, backgrounds and the log stay in ' + str(root) + '.')
    sys.exit(0)

source = Path(os.environ['CONTINUE_LINUX_SOURCE'])
package = json.loads((source / 'plugin/package.json').read_text())
version = package['version']
if not re.fullmatch(r'\d+\.\d+\.\d+', version):
    sys.exit('Invalid package version')
root.mkdir(parents=True, exist_ok=True)
stage = Path(tempfile.mkdtemp(prefix='app-stage-', dir=root))
try:
    ignore = shutil.ignore_patterns('__pycache__', '*.pyc', '*.bak*', 'node_modules', '.git', 'logs', 'cache')
    for name in ('plugin', 'pc'):
        # Do not silently copy links to content outside the distribution.
        for path in (source / name).rglob('*'):
            if path.is_symlink():
                sys.exit('Linked distribution files are refused')
        shutil.copytree(source / name, stage / name, ignore=ignore)
    for name in ('LICENSE', 'NOTICE.md'):
        if (source / name).is_file():
            shutil.copyfile(source / name, stage / name)
    (stage / 'RELEASE.json').write_text(json.dumps({'version': version, 'channel': 'public', 'platform': 'linux'}) + '\n')
    (stage / 'plugin/RELEASE.json').write_text(json.dumps({'version': version, 'channel': 'public'}) + '\n')
    app = root / 'app'
    if app.is_symlink():
        sys.exit('Linked application directory refused')
    backup = root / 'app-previous'
    if backup.exists() or backup.is_symlink():
        sys.exit('Previous application backup exists; preserve it before reinstalling')
    if app.exists():
        app.rename(backup)
    try:
        stage.rename(app)
    except BaseException:
        if backup.exists():
            backup.rename(app)
        raise
    if backup.exists():
        shutil.rmtree(backup)
finally:
    if stage.exists():
        shutil.rmtree(stage)

launcher = '#!/usr/bin/env bash\nset -euo pipefail\nexec ' + ' '.join(shlex.quote(str(arg)) for arg in
    (sys.executable, root / 'app/pc/gamehub_bp.py', 'run', '--root', root,
     '--media-port', os.environ['CONTINUE_LINUX_PORT'])) + '\n'
(root / 'run.sh').write_text(launcher)
(root / 'run.sh').chmod(0o700)
(root / 'install-linux.json').write_text(json.dumps({'owner': 'continue-bp-linux', 'version': version,
    'port': int(os.environ['CONTINUE_LINUX_PORT']), 'systemd': systemd}) + '\n')
if systemd:
    unit.parent.mkdir(parents=True, exist_ok=True)
    escape = lambda text: str(text).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$')
    unit.write_text('# Continue? managed Linux user service\n'
        '[Unit]\nDescription=Continue? Steam Big Picture\nAfter=graphical-session.target\n\n'
        '[Service]\nType=simple\nExecStart="' + escape(root / 'run.sh') + '"\n'
        'Restart=on-failure\nRestartSec=5\nUMask=0077\n\n'
        '[Install]\nWantedBy=default.target\n')
print('Installed. Manual start: bash ' + shlex.quote(str(root / 'run.sh')))
PY

if ((!no_systemd)); then
    systemctl --user daemon-reload
    if [[ "$action" == install ]]; then
        echo 'Enabling and starting systemd --user continue-bp.service.'
        systemctl --user enable --now continue-bp.service
    fi
fi
