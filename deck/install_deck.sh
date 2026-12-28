#!/usr/bin/env bash
set -euo pipefail

# Continue? 1-command installer & updater for Steam Deck (Decky Loader).
# Strictly HTTPS GitHub Releases + mandatory SHA-256 verification + atomic rollback.
# Never modifies Steam saves, SteamOS files, or ~/homebrew/data/Continue.

usage() {
    cat <<'EOF'
Usage: bash deck/install_deck.sh [install|update|status|uninstall] [options]

Options:
  --zip <path>          Install from a local continue-deck-<ver>.zip (uses <zip>.sha256 if present)
  --sha256 <hex>        Expected 64-char SHA-256 checksum (mandatory for GitHub downloads)
  --version <x.y.z>     Install a specific release tag instead of latest
  --plugins-dir <dir>   Decky plugins directory (default: $HOME/homebrew/plugins)
  --no-restart          Do not attempt to restart plugin_loader.service
  --dry-run             Show what would be done without modifying files
  -h, --help            Show this help message
EOF
}

action="install"
local_zip=""
expected_sha256=""
req_version=""
home="${HOME:-}"
if [[ "$(id -u)" == "0" && -n "${SUDO_USER:-}" && "$SUDO_USER" != "root" ]]; then
    home="$(getent passwd "$SUDO_USER" | cut -d: -f6)"   # under sudo HOME is root's own folder, and Decky is not there
fi
plugins_dir="$home/homebrew/plugins"
no_restart=0
dry_run=0

case "${1:-}" in
    install|update|status|uninstall) action="$1"; shift ;;
esac

while (($#)); do
    case "$1" in
        --zip) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; local_zip="$2"; shift 2 ;;
        --sha256) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; expected_sha256="$2"; shift 2 ;;
        --version) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; req_version="$2"; shift 2 ;;
        --plugins-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; plugins_dir="$2"; shift 2 ;;
        --no-restart) no_restart=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

command -v python3 >/dev/null 2>&1 || { echo "Error: python3 (3.10+) is required." >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Error: Python 3.10+ is required.")'

export CONTINUE_DECK_ACTION="$action"
export CONTINUE_DECK_ZIP="$local_zip"
export CONTINUE_DECK_SHA256="$expected_sha256"
export CONTINUE_DECK_VERSION="$req_version"
export CONTINUE_DECK_SCRIPT="$0"
export CONTINUE_DECK_PLUGINS_DIR="$plugins_dir"
export CONTINUE_DECK_HOME="$home"
export CONTINUE_DECK_DRY_RUN="$dry_run"

python3 - <<'PY'
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

REPO = "Alexsander720/continue"
ALLOWED_HOSTS = frozenset({
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})
MAX_API_BYTES = 1024 * 1024
MAX_SHA_BYTES = 4096
MAX_ZIP_BYTES = 64 * 1024 * 1024
MAX_UNPACKED_BYTES = 128 * 1024 * 1024
MAX_ENTRIES = 5000
VER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9._-]+)?$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")
REQUIRED_FILES = (
    "Continue/plugin.json",
    "Continue/main.py",
    "Continue/dist/index.js",
    "Continue/RELEASE.json",
)


class _StrictHttpsRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        _validate_https_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def _validate_https_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_HOSTS
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError(f"Blocked non-GitHub or non-HTTPS URL: {parsed.scheme}://{parsed.hostname}")
    return url


def _fetch_bounded(url: str, max_bytes: int, accept: str = "*/*") -> bytes:
    _validate_https_url(url)
    opener = urllib.request.build_opener(_StrictHttpsRedirect)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ContinueDeckInstaller/1.0",
            "Accept": accept,
        },
    )
    with opener.open(req, timeout=30) as resp:
        _validate_https_url(resp.geturl())
        chunks = []
        total = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"Download exceeds {max_bytes} byte limit")
            chunks.append(chunk)
        return b"".join(chunks)


def _check_safe_path(path: Path) -> Path:
    raw = os.fspath(path)
    if any(ord(c) < 32 for c in raw):
        raise ValueError("Control characters in installation path are refused")
    resolved_like = Path(os.path.abspath(raw))
    # Bazzite may reach the trusted home through /home -> /var/home. Resolve
    # that anchor alone, never any plugin, backup or staging component below it.
    home = Path(os.path.abspath(os.environ.get("CONTINUE_DECK_HOME") or Path.home()))
    if resolved_like.is_relative_to(home):
        resolved_like = Path(os.path.realpath(home)) / resolved_like.relative_to(home)
    for part in (resolved_like, *resolved_like.parents):
        try:
            st = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode):
            raise ValueError(f"Refused symlinked path component: {part}")
    return resolved_like


def _is_continue_install(target: Path) -> bool:
    if not target.is_dir() or target.is_symlink():
        return False
    pjson = target / "plugin.json"
    rjson = target / "RELEASE.json"
    if not pjson.is_file() or not rjson.is_file() or pjson.is_symlink() or rjson.is_symlink():
        return False
    try:
        pdata = json.loads(pjson.read_text(encoding="utf-8"))
        rdata = json.loads(rjson.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return pdata.get("name") == "Continue" and rdata.get("channel") == "public"


def _parse_sha256_file(raw: bytes, expected_name: str | None = None) -> str:
    m = re.fullmatch(rb"([0-9a-fA-F]{64})(?:[ \t]+\*?([^\r\n]+))?\s*", raw)
    if not m:
        raise ValueError("Malformed .sha256 checksum file")
    if expected_name and m.group(2):
        actual_name = m.group(2).decode("utf-8", errors="replace").strip()
        if Path(actual_name).name != Path(expected_name).name:
            raise ValueError(f"Checksum filename mismatch: {actual_name!r} != {expected_name!r}")
    return m.group(1).decode("ascii").lower()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().lower()


def _validate_and_unpack_zip(zip_path: Path, staging_parent: Path) -> tuple[Path, str]:
    if zip_path.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError("ZIP exceeds maximum size limit")
    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        if not infos or len(infos) > MAX_ENTRIES:
            raise ValueError("ZIP entry count out of bounds")
        names = set()
        total_unpacked = 0
        for info in infos:
            norm = info.filename.replace("\\", "/")
            if not norm or norm.startswith("/") or ".." in norm.split("/"):
                raise ValueError(f"Unsafe ZIP entry path: {info.filename!r}")
            if not (norm == "Continue" or norm == "Continue/" or norm.startswith("Continue/")):
                raise ValueError(f"ZIP entry outside Continue/: {info.filename!r}")
            mode = info.external_attr >> 16
            kind = stat.S_IFMT(mode)
            if stat.S_ISLNK(mode) or kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError(f"Special or symlinked ZIP entry refused: {info.filename!r}")
            if info.external_attr & 0x400:
                raise ValueError(f"Reparse ZIP entry refused: {info.filename!r}")
            total_unpacked += info.file_size
            if total_unpacked > MAX_UNPACKED_BYTES:
                raise ValueError("Unpacked ZIP exceeds size limit")
            names.add(norm)
        missing = [req for req in REQUIRED_FILES if req not in names]
        if missing:
            raise ValueError(f"ZIP missing required files: {missing}")
        rel_meta = json.loads(zf.read("Continue/RELEASE.json").decode("utf-8"))
        plug_meta = json.loads(zf.read("Continue/plugin.json").decode("utf-8"))
        if rel_meta.get("channel") != "public" or plug_meta.get("name") != "Continue":
            raise ValueError("ZIP is not a public Continue Deck release")
        ver = str(rel_meta.get("version") or "unknown")
        # Extract entry-by-entry safely
        for info in infos:
            norm = info.filename.replace("\\", "/")
            dest = (staging_parent / norm).resolve()
            dest.relative_to(staging_parent.resolve())
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as dst:
                copied = 0
                while chunk := src.read(65536):
                    copied += len(chunk)
                    if copied > MAX_UNPACKED_BYTES:
                        raise ValueError("Decompression ratio limit exceeded")
                    dst.write(chunk)
            # Preserve executable bit on helper scripts if present, clamp world-write
            perm = (info.external_attr >> 16) & 0o755
            if perm:
                os.chmod(dest, perm | 0o600)
        return staging_parent / "Continue", ver


def _resolve_github_release(req_version: str) -> tuple[str, str, str]:
    if req_version:
        clean_v = req_version.lstrip("v")
        if not VER_RE.match(clean_v):
            raise ValueError(f"Invalid version format: {req_version!r}")
        api_url = f"https://api.github.com/repos/{REPO}/releases/tags/v{clean_v}"
    else:
        api_url = f"https://api.github.com/repos/{REPO}/releases/latest"
    raw = _fetch_bounded(api_url, MAX_API_BYTES, accept="application/vnd.github+json")
    rel = json.loads(raw.decode("utf-8"))
    if not req_version and (rel.get("draft") or rel.get("prerelease")):
        raise ValueError("Latest GitHub release is draft or prerelease")
    version = str(rel.get("tag_name") or "").lstrip("v")
    if not VER_RE.match(version):
        raise ValueError(f"Unexpected release tag: {rel.get('tag_name')!r}")
    asset_name = f"continue-deck-{version}.zip"
    sha_name = asset_name + ".sha256"
    assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets", [])}
    zip_url = assets.get(asset_name)
    sha_url = assets.get(sha_name)
    prefix = f"https://github.com/{REPO}/releases/download/"
    if not zip_url or not sha_url or not zip_url.startswith(prefix) or not sha_url.startswith(prefix):
        raise ValueError(f"Release v{version} is missing {asset_name} or {sha_name}")
    sha_raw = _fetch_bounded(sha_url, MAX_SHA_BYTES)
    expected_sha = _parse_sha256_file(sha_raw, expected_name=asset_name)
    return version, zip_url, expected_sha


def _sync_dir(path: Path):
    if os.name == 'nt':
        return  # Windows regression runner; directory fsync is a POSIX primitive.
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _journal(path: Path, record):
    temporary = _check_safe_path(path.with_name(path.name + '.tmp'))
    with temporary.open('wb') as stream:
        stream.write((json.dumps(record) + '\n').encode())
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    _sync_dir(path.parent)


def _lifecycle_lock(plugins_dir: Path):
    path = _check_safe_path(plugins_dir.with_name(plugins_dir.name + '.continue.lifecycle.lock'))
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            if handle.seek(0, os.SEEK_END) == 0:
                handle.write(b'\0')
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise ValueError('Another Deck lifecycle operation is running')
    return handle


def _recover(plugins_dir: Path, target: Path, transaction: Path):
    if not transaction.exists():
        # Migrate an interrupted pre-journal installation only when there is a
        # single, identifiable public Continue backup and no active plugin.
        backups = list(plugins_dir.glob('.Continue.bak.*'))
        if backups:
            if (target.exists() or len(backups) != 1
                    or not re.fullmatch(r'\.Continue\.bak\.[0-9]+', backups[0].name)
                    or not _is_continue_install(_check_safe_path(backups[0]))):
                raise ValueError('Unowned or ambiguous Deck backup; files preserved')
            os.replace(backups[0], target)
            _sync_dir(plugins_dir)
            print('Recovered previous Continue plugin.')
        return
    record = json.loads(transaction.read_text(encoding='utf-8'))
    if (record.get('owner') != 'continue-deck' or record.get('target') != str(target)
            or record.get('phase') not in ('prepared', 'healthy', 'deleting_backup', 'deleting_target')
            or type(record.get('had_old')) is not bool
            or not re.fullmatch(r'\.Continue\.bak\.[0-9]+', record.get('backup', ''))
            or not re.fullmatch(r'\.continue_stage_[A-Za-z0-9_-]+', record.get('stage', ''))):
        raise ValueError('Invalid Deck replacement transaction; files preserved')
    backup = _check_safe_path(plugins_dir / record['backup'])
    stage = _check_safe_path(plugins_dir / record['stage'])
    phase = record['phase']
    deleting = {'deleting_backup': backup, 'deleting_target': target}.get(phase)
    if deleting is not None and record.get('deleting_path') != str(deleting):
        raise ValueError('Invalid Deck deletion path; files preserved')
    if deleting is not None and deleting.exists():
        cur = os.lstat(deleting)
        if not (type(record.get('deleting_dev')) is int
                and type(record.get('deleting_ino')) is int
                and record['deleting_ino'] != 0
                and int(cur.st_dev) == record['deleting_dev']
                and int(cur.st_ino) == record['deleting_ino']):
            raise ValueError('Unowned replacement directory at Deck deletion path; files preserved')
    if backup.exists() and phase != 'deleting_backup' and not _is_continue_install(backup):
        raise ValueError('Unowned Deck backup; files preserved')
    if target.exists() and phase != 'deleting_target' and not _is_continue_install(target):
        raise ValueError('Unowned active Deck plugin; recovery files preserved')

    def delete_owned(path, deletion_phase, next_phase):
        # Ownership/identity was checked above. Bind a new deletion to this
        # directory before rmtree can remove its ownership markers.
        if path.exists():
            st = os.lstat(path)
            if not stat.S_ISDIR(st.st_mode) or st.st_ino == 0:
                raise ValueError('Cannot identify Deck deletion directory; files preserved')
            record.update(deleting_dev=int(st.st_dev), deleting_ino=int(st.st_ino))
        record.update(phase=deletion_phase, deleting_path=str(path))
        _journal(transaction, record)
        if path.exists():
            shutil.rmtree(path)
        _sync_dir(plugins_dir)
        # Revoke deletion authority durably BEFORE an old plugin can be renamed
        # back onto the target, including when retrying after a complete rmtree.
        record['phase'] = next_phase
        record.pop('deleting_path')
        record.pop('deleting_dev', None)
        record.pop('deleting_ino', None)
        _journal(transaction, record)

    if phase in ('healthy', 'deleting_backup'):
        if not _is_continue_install(target):
            raise ValueError('Activated Deck plugin is missing; backup preserved')
        if backup.exists() or phase == 'deleting_backup':
            delete_owned(backup, 'deleting_backup', 'healthy')
    else:
        if phase == 'deleting_target':
            if record['had_old'] and not backup.exists():
                raise ValueError('Previous Deck plugin missing; transaction preserved')
            delete_owned(target, 'deleting_target', 'prepared')
        if backup.exists():
            if target.exists():
                delete_owned(target, 'deleting_target', 'prepared')
            os.replace(backup, target)
            _sync_dir(plugins_dir)
        elif not record['had_old'] and target.exists():
            delete_owned(target, 'deleting_target', 'prepared')
        elif record['had_old'] and not target.exists():
            raise ValueError('Previous Deck plugin missing; transaction preserved')
        print('Recovered previous Deck installation state.')
    if stage.exists():
        shutil.rmtree(stage)
    _sync_dir(plugins_dir)
    transaction.unlink()
    _sync_dir(plugins_dir)


def main() -> int:
    action = os.environ["CONTINUE_DECK_ACTION"]
    local_zip = os.environ["CONTINUE_DECK_ZIP"].strip()
    expected_sha = os.environ["CONTINUE_DECK_SHA256"].strip().lower()
    req_version = os.environ["CONTINUE_DECK_VERSION"].strip()
    plugins_dir = _check_safe_path(Path(os.environ["CONTINUE_DECK_PLUGINS_DIR"]))
    dry_run = os.environ["CONTINUE_DECK_DRY_RUN"] == "1"
    target = _check_safe_path(plugins_dir / "Continue")
    transaction = _check_safe_path(plugins_dir / '.Continue.transaction.json')

    if expected_sha and not SHA_RE.match(expected_sha):
        raise ValueError("--sha256 must be a 64-character hex digest")

    # Keep the handle alive until main returns. Dry runs are strictly read-only.
    lock = None
    if not dry_run:
        lock = _lifecycle_lock(plugins_dir)
        _recover(plugins_dir, target, transaction)
    elif transaction.exists() or any(plugins_dir.glob('.Continue.bak.*')):
        raise ValueError('Recovery pending; run status without --dry-run first')

    if action == "status":
        if not target.exists():
            print(f"Continue? is not installed in {plugins_dir}.")
            return 0
        if not _is_continue_install(target):
            print(f"Warning: {target} exists but is not a Continue? public release.")
            return 1
        rel = json.loads((target / "RELEASE.json").read_text(encoding="utf-8"))
        bwrap = shutil.which("bwrap") or "not found"
        data_dir = plugins_dir.parent / "data" / "Continue"
        print(f"Continue? v{rel.get('version', '?')} installed at {target}")
        print(f"Sandbox (bwrap): {bwrap}")
        print(f"User data dir:   {data_dir} ({'present' if data_dir.exists() else 'not created yet'})")
        return 0

    if action == "uninstall":
        if not target.exists():
            print(f"Continue? is not installed in {plugins_dir}.")
            return 0
        if not _is_continue_install(target):
            raise ValueError(f"Refusing to remove {target}: missing public Continue? release marker")
        if dry_run:
            print(f"Dry run: would remove {target} (leaving user data and saves untouched).")
            return 0
        shutil.rmtree(target)
        print(f"Removed {target}. User notes/layouts in ~/homebrew/data/Continue and game saves were kept.")
        return 0

    # install / update
    if target.exists() and not _is_continue_install(target):
        raise ValueError(f"Refusing to overwrite {target}: existing folder is not a Continue? public release")

    if dry_run:
        src_desc = f"local ZIP {local_zip}" if local_zip else f"GitHub release ({req_version or 'latest'})"
        print(f"Dry run: would {action} Continue? from {src_desc} into {target}.")
        return 0

    plugins_dir.mkdir(parents=True, exist_ok=True)
    _check_safe_path(plugins_dir)

    with tempfile.TemporaryDirectory(prefix=".continue_stage_", dir=str(plugins_dir)) as stage_raw:
        stage = _check_safe_path(Path(stage_raw))
        if local_zip:
            zip_path = _check_safe_path(Path(local_zip))
            if not zip_path.is_file():
                raise ValueError(f"ZIP file not found: {zip_path}")
            sidecar = zip_path.with_name(zip_path.name + ".sha256")
            if not expected_sha and sidecar.is_file() and not sidecar.is_symlink():
                expected_sha = _parse_sha256_file(sidecar.read_bytes(), expected_name=zip_path.name)
            actual_sha = _sha256_file(zip_path)
            if expected_sha and actual_sha != expected_sha:
                raise ValueError(f"SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")
            if not expected_sha:
                print(f"Warning: installing local ZIP without .sha256 verification (SHA-256: {actual_sha}).")
        else:
            version, zip_url, gh_sha = _resolve_github_release(req_version)
            if expected_sha and expected_sha != gh_sha:
                raise ValueError(f"Provided --sha256 disagrees with GitHub release checksum ({gh_sha})")
            expected_sha = gh_sha
            print(f"Downloading Continue? v{version} from GitHub Releases...")
            zip_bytes = _fetch_bounded(zip_url, MAX_ZIP_BYTES)
            zip_path = stage / f"continue-deck-{version}.zip"
            zip_path.write_bytes(zip_bytes)
            actual_sha = _sha256_file(zip_path)
            if actual_sha != expected_sha:
                raise ValueError(f"SHA-256 mismatch after download: expected {expected_sha}, got {actual_sha}")
            print(f"SHA-256 verified: {actual_sha}")

        unpacked_dir, installed_ver = _validate_and_unpack_zip(zip_path, stage / "unpack")

        backup = _check_safe_path(plugins_dir / f".Continue.bak.{os.getpid()}")
        if backup.exists():
            raise ValueError('Deck backup already exists; files preserved')
        had_old = target.exists()
        # Both the replacement and the recovery authority reach disk before
        # either rename. A killed process needs no in-memory exception handler.
        for path in unpacked_dir.rglob('*'):
            if path.is_file():
                with path.open('r+b') as stream:
                    os.fsync(stream.fileno())
        for path in sorted((p for p in unpacked_dir.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            _sync_dir(path)
        _sync_dir(unpacked_dir)
        _sync_dir(unpacked_dir.parent)
        _sync_dir(stage)
        record = {'owner': 'continue-deck', 'target': str(target), 'backup': backup.name,
                  'stage': stage.name, 'had_old': had_old, 'phase': 'prepared'}
        _journal(transaction, record)
        try:
            if had_old:
                os.replace(target, backup)
                _sync_dir(plugins_dir)
            os.replace(unpacked_dir, target)
            _sync_dir(plugins_dir)
            _sync_dir(unpacked_dir.parent)
            # Decky can load only a complete public plugin. Runtime restart is
            # optional (--no-restart); confirm filesystem activation here.
            if not _is_continue_install(target) or not all(
                    _check_safe_path(target / Path(name).relative_to('Continue')).is_file() for name in REQUIRED_FILES):
                raise ValueError('Replacement Deck plugin failed activation validation')
        except Exception:
            _recover(plugins_dir, target, transaction)
            raise
        else:
            record['phase'] = 'healthy'
            _journal(transaction, record)
            _recover(plugins_dir, target, transaction)

    import sys as _sys

    def _print_safe(line):
        try:
            print(line)
        except UnicodeEncodeError:
            enc = _sys.stdout.encoding or "ascii"
            print(line.encode(enc, "backslashreplace").decode(enc))

    _print_safe(f"Installed Continue? v{installed_ver} -> {target}")
    print("User notes, layouts, and game saves were not modified.")
    print("Next steps")
    print("1. Once Decky reloads, open any game page in Steam. Cards work without an extra account.")
    print("2. Press ... for Quick Access, then open Decky > Continue.")
    print("3. Automatic music and Community readers stay off until you enable them.")
    print("   Smooth start of a game is optional on Windows only.")
    print("   Profile sync runs only when you choose a file or a temporary Wi-Fi transfer.")
    script = os.environ.get("CONTINUE_DECK_SCRIPT") or "install_deck.sh"
    directory = os.environ["CONTINUE_DECK_PLUGINS_DIR"]
    default = Path(os.environ.get("CONTINUE_DECK_HOME") or Path.home()) / "homebrew" / "plugins"
    options = [] if Path(directory) == default else ["--plugins-dir", directory]
    _print_safe("Check status with " + shlex.join(["bash", script, "status", *options]))
    _print_safe("Remove Continue? with " + shlex.join(["bash", script, "uninstall", *options]))
    return 0


try:
    raise SystemExit(main())
except PermissionError as exc:
    target_parent = Path(os.environ.get("CONTINUE_DECK_PLUGINS_DIR") or (Path.home() / "homebrew" / "plugins"))
    print(
        f"Permission denied accessing {target_parent} ({exc.strerror or 'Permission denied'}).\n"
        f"On some SteamOS Decky installs ~/homebrew/plugins is owned by root.\n"
        f"Fix ownership with:\n  sudo chown -R \"$(id -un):$(id -gn)\" \"{target_parent}\"\n"
        f"or re-run this installer with sudo.",
        file=sys.stderr,
    )
    raise SystemExit(1)
except Exception as exc:
    print(f"Error: {exc}", file=sys.stderr)
    raise SystemExit(1)
PY

if [[ "$action" != "status" && "$dry_run" == "0" && "$no_restart" == "0" ]]; then
    if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet plugin_loader.service 2>/dev/null; then
        echo "Decky user plugin_loader.service is active."
        if systemctl --user restart plugin_loader.service 2>/dev/null; then
            echo "Restarted user plugin_loader.service."
        else
            echo "Restart Decky to load the update: systemctl --user restart plugin_loader.service (or reboot into Gaming Mode)."
        fi
    elif command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet plugin_loader.service 2>/dev/null; then
        echo "Decky plugin_loader.service is active."
        if [[ "$(id -u)" == "0" ]]; then
            systemctl restart plugin_loader.service && echo "Restarted plugin_loader.service."
        elif command -v sudo >/dev/null 2>&1 && sudo -n systemctl restart plugin_loader.service 2>/dev/null; then
            echo "Restarted plugin_loader.service."
        else
            echo "Restart Decky to load the update: sudo systemctl restart plugin_loader.service (or reboot into Gaming Mode)."
        fi
    else
        echo "Switch to Gaming Mode (or restart Decky) to load Continue?."
    fi
fi
