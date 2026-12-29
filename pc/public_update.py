"""Release-only PC updater. The helper is self-contained and uses only stdlib.

Install layout: ROOT/app/{RELEASE.json,pc/,plugin/}, ROOT/install.json.
The service copies this module outside app, starts --apply, then exits itself.
No Steam process, scheduled task or unrelated service is stopped here.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import re
import shutil
import ssl
import stat
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
import zlib
from pathlib import Path

UPDATE_REPO = "Alexsander720/continue"
MAX_DOWNLOAD = 128 * 1024 * 1024
MAX_UNPACKED = 512 * 1024 * 1024
MAX_FILE = 64 * 1024 * 1024
MAX_ENTRIES = 3000
ALLOWED_HOSTS = {"api.github.com", "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
REQUIRED = {"RELEASE.json", "pc/gamehub_bp.py", "plugin/main.py", "plugin/dist/index.js", "LICENSE", "NOTICE.md"}
VERSION = re.compile(r"\d+\.\d+\.\d+\Z")


class UpdateError(Exception):
    """A bounded, actionable update failure; the current install is preserved."""


def _version(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise UpdateError("Invalid release version")
    return tuple(int(part) for part in value.split("."))


def _url(value):
    if not isinstance(value, str):
        raise UpdateError("Invalid update URL")
    try:
        parsed = urllib.parse.urlsplit(value)
        if (parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS
                or parsed.port not in (None, 443) or parsed.username or parsed.password or parsed.fragment):
            raise ValueError()
    except ValueError:
        raise UpdateError("Invalid update URL: HTTPS GitHub origin required") from None
    return value


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        _url(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


def fetch_https(url, limit):
    """Read bounded HTTPS bytes, validating redirect origins before connecting."""
    _url(url)
    until = time.monotonic() + 120
    request = urllib.request.Request(url, headers={"User-Agent": "Continue-PC", "Accept": "application/vnd.github+json"})
    opener = urllib.request.build_opener(_Redirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(request, timeout=20) as response:
        _url(response.geturl())
        length = response.headers.get("Content-Length")
        if length and (not length.isdigit() or int(length) > limit):
            raise UpdateError("Update download exceeds size limit")
        parts, total = [], 0
        while True:
            if time.monotonic() >= until:
                raise UpdateError("Update download timed out")
            part = response.read(min(65536, limit + 1 - total))
            if not part:
                return b"".join(parts)
            total += len(part)
            if total > limit:
                raise UpdateError("Update download exceeds size limit")
            parts.append(part)


def _json(path):
    try:
        if _is_link(path):
            raise UpdateError("Unsafe local update metadata")
        if path.stat().st_size > 65536:
            raise UpdateError("Local update metadata exceeds size limit")
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def _replace_with_retry(src, dst, attempts: int = 8):
    last_err = None
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.015 * (attempt + 1))
    if last_err is not None:
        raise last_err


def _write_json(path, value):
    tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    output = tmp.open("x", encoding="utf-8", newline="\n")
    try:
        with output as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        _replace_with_retry(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _marker(app):
    marker = _json(app / "RELEASE.json")
    if marker.get("channel") != "public":
        raise UpdateError("Updates require a public release marker")
    _version(marker.get("version"))
    return marker["version"]


_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
    ) if tag
)


_PATH_TOKEN_RE = re.compile(
    r"""(?i:(?:file|smb|cifs|nfs|sftp|ftp|afp|davs?)://)[^\r\n"'<>|]+|(?:(?<![A-Za-z0-9_])[A-Za-z]:[\\/]|\\\\[^\\\r\n"'<>|]+\\)[^\r\n"'<>|]+|(?<![A-Za-z0-9_.:])//[^/\s"'<>|]+/[^\r\n"'<>|]+|(?<![A-Za-z0-9_.:/])/(?:Users|home|tmp|var|etc|mnt|opt|srv|root|run|media|data|sdcard|storage|usr)(?:/[^\r\n"'<>|]*)?|(?<![A-Za-z0-9_.:/])/(?:[A-Za-z0-9._-]+/)+[^\s"'<>|]+"""
)


def _safe_error_text(error, limit=300):
    if isinstance(error, OSError):
        return (error.strerror or type(error).__name__)[:limit]
    return _PATH_TOKEN_RE.sub("<PATH>", str(error))[:limit]


def _is_link(path):
    try:
        raw = os.fspath(path)
        if (isinstance(raw, str) and "\x00" in raw) or (isinstance(raw, bytes) and b"\x00" in raw):
            return True
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            return True
        # Reject NTFS junctions/symlinks/WSL LX links; allow Windows OneDrive cloud placeholders (0x9000xxxx).
        info = path.lstat()
    except FileNotFoundError:
        return False
    except (OSError, ValueError, TypeError):
        return True
    if stat.S_ISLNK(getattr(info, "st_mode", 0)):
        return True
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or (tag in _WIN_LINK_TAGS)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _check_components(path):
    if any(_is_link(part) for part in (path, *path.parents)):
        raise UpdateError("Update path contains a link or junction")


class _ReleaseArchive:
    """Keep the bounded, hashed bytes immutable through validation and extraction."""

    def __init__(self, path):
        _check_components(path.absolute())
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            if size > MAX_DOWNLOAD:
                raise UpdateError("Update archive exceeds size limit")
            self.data = stream.read(size + 1)
        if len(self.data) != size:
            raise UpdateError("Update archive changed during read")
        self.sha256 = hashlib.sha256(self.data).hexdigest()
        self.files = []

    def extract(self, stage):
        with zipfile.ZipFile(io.BytesIO(self.data)) as archive:
            for relative, archived in self.files:
                destination = stage.joinpath(*relative.split("/"))
                # Check each component before creating anything below it.
                parent = stage
                if _is_link(parent):
                    raise UpdateError("Unsafe update stage")
                for component in relative.split("/")[:-1]:
                    parent = parent / component
                    if _is_link(parent):
                        raise UpdateError("Unsafe update archive directory")
                    parent.mkdir(exist_ok=True)
                with archive.open(archived) as source, destination.open("xb") as target:
                    shutil.copyfileobj(source, target, 65536)


def pid_alive(pid):
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value == 259)
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def wait_for_pid(pid, timeout=60):
    """Wait for the supplied process to exit; never terminate or signal it."""
    if pid <= 0 or pid == os.getpid():
        raise UpdateError("Invalid service PID")
    until = time.monotonic() + timeout
    while pid_alive(pid):
        if time.monotonic() >= until:
            raise UpdateError("Service did not exit; update cancelled")
        time.sleep(0.2)


class PublicUpdater:
    def __init__(self, root, *, fetch=None, clock=None):
        given = Path(root).absolute()
        _check_components(given)
        self.root = given.resolve()
        self.app = self.root / "app"
        self.fetch = fetch or fetch_https
        self.clock = clock or time.time
        self.journal = self.root / "update-journal.json"
        self._child = None
        self._started_at = 0

    def _safe(self, path):
        if path.parent != self.root or _is_link(path):
            raise UpdateError("Unsafe installation path")
        if path.exists() and not path.is_dir():
            raise UpdateError("Installation path is not a directory")

    @contextlib.contextmanager
    def _lock(self):
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "update.lock"
        if _is_link(path):
            raise UpdateError("Unsafe update lock")
        with path.open("a+b") as stream:
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise UpdateError("Another updater is already running") from None
            try:
                yield
            finally:
                stream.seek(0)
                if os.name == "nt":
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def check(self, force=False):
        self._safe(self.app)
        try:
            current = _marker(self.app)
        except UpdateError:
            return {"current": "dev", "available": False, "dev": True}
        cache = _json(self.root / "update.json")
        now = self.clock()
        checked = cache.get("checked_at")
        if not isinstance(checked, (int, float)) or not math.isfinite(checked) or checked > now + 300:
            cache = {}
        if force or not cache or now - cache.get("checked_at", 0) >= 86400:
            cache = {"checked_at": now, "rel": {}}
            try:
                raw = self.fetch(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest", 1024 * 1024)
                if len(raw) > 1024 * 1024:
                    raise UpdateError("Release metadata exceeds size limit")
                release = json.loads(raw.decode("utf-8"))
                version = str(release.get("tag_name", "")).removeprefix("v")
                _version(version)
                if release.get("draft") or release.get("prerelease"):
                    raise UpdateError("Not a stable release")
                name = f"continue-pc-{version}.zip"
                assets = {a.get("name"): a.get("browser_download_url") for a in release.get("assets", [])}
                url, sha_url = _url(assets.get(name)), _url(assets.get(name + ".sha256"))
                expected = f"https://github.com/{UPDATE_REPO}/releases/download/"
                if not url.startswith(expected) or not sha_url.startswith(expected):
                    raise UpdateError("Unexpected release asset URL")
                checksum = self.fetch(sha_url, 4096)
                if len(checksum) > 4096:
                    raise UpdateError("Checksum metadata exceeds size limit")
                match = re.fullmatch(rb"([0-9a-fA-F]{64})(?:[ \t]+\*?([^\r\n]+))?\s*", checksum)
                if not match or (match[2] and match[2].decode("utf-8") != name):
                    raise UpdateError("Invalid release checksum")
                cache["rel"] = {"version": version, "url": url, "sha256_url": sha_url, "sha256": match[1].decode().lower(),
                    "notes": str(release.get("body") or "")[:1500]}
            except Exception as error:
                cache["error"] = _safe_error_text(error, 300)
            _write_json(self.root / "update.json", cache)
        rel = cache.get("rel") if isinstance(cache.get("rel"), dict) else {}
        latest = rel.get("version")
        try:
            available = bool(latest and rel.get("sha256") and _version(latest) > _version(current))
        except UpdateError:
            available = False
        result = {"current": current, "latest": latest, "available": available, "url": rel.get("url"),
            "sha256": rel.get("sha256"), "sha256_url": rel.get("sha256_url"), "notes": rel.get("notes"), "checked_at": cache.get("checked_at")}
        if cache.get("error"):
            result["error"] = cache["error"]
        return result

    def download(self, info):
        self._safe(self.app)
        _marker(self.app)
        version = info.get("latest") or info.get("version")
        _version(version)
        url = _url(info.get("url"))
        sha = str(info.get("sha256", "")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise UpdateError("Invalid release checksum")
        folder = self.root / "downloads"
        self._safe(folder)
        folder.mkdir(exist_ok=True)
        data = self.fetch(url, MAX_DOWNLOAD)
        if len(data) > MAX_DOWNLOAD:
            raise UpdateError("Update download exceeds size limit")
        if hashlib.sha256(data).hexdigest() != sha:
            raise UpdateError("Update checksum mismatch")
        path = folder / f"continue-pc-{version}.zip"
        tmp = folder / (path.name + ".tmp-" + uuid.uuid4().hex)
        try:
            tmp.write_bytes(data)
            self._inspect(tmp, sha, expected_version=version)
            _replace_with_retry(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
        return path

    def _inspect(self, path, sha, expected_version=None):
        if not re.fullmatch(r"[0-9a-fA-F]{64}", str(sha)):
            raise UpdateError("Invalid update checksum")
        release = _ReleaseArchive(path)
        if release.sha256 != sha.lower():
            raise UpdateError("Update checksum mismatch")
        return self._inspect_archive(release, expected_version)

    def _inspect_archive(self, release, expected_version):
        try:
            with zipfile.ZipFile(io.BytesIO(release.data)) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_ENTRIES or sum(item.file_size for item in entries) > MAX_UNPACKED:
                    raise UpdateError("Update archive exceeds unpacked size limit")
                names, seen = {}, set()
                for item in entries:
                    # ZipInfo normalizes backslashes on Windows; validate the
                    # actual central-directory name before that normalization.
                    name = item.orig_filename.removesuffix("/")
                    parts = name.split("/")
                    if (not name or "\\" in name or name.startswith("/") or any(
                            part in ("", ".", "..") or part.endswith((".", " ")) or any(c in '<>:"|?*' for c in part)
                            or any(ord(char) < 32 for char in part)
                            or re.fullmatch(r"(?:CON(?:IN\$|OUT\$)?|PRN|AUX|NUL|(?:COM|LPT)[0-9¹²³])",
                                            part.split(".", 1)[0].rstrip(" "), re.I)
                            for part in parts)):
                        raise UpdateError("Unsafe update archive path")
                    key = name.casefold()
                    if key in seen:
                        raise UpdateError("Duplicate update archive path")
                    seen.add(key)
                    mode = item.external_attr >> 16
                    kind = stat.S_IFMT(mode)
                    if (kind not in (0, stat.S_IFREG, stat.S_IFDIR) or (item.external_attr & 0x400)
                            or (kind == stat.S_IFDIR and not item.is_dir())
                            or (item.is_dir() and item.file_size)
                            or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                        raise UpdateError("Unsupported update archive file type")
                    if item.flag_bits & 1 or item.file_size > MAX_FILE or (item.file_size > 1048576 and item.file_size > max(1, item.compress_size) * 1000):
                        raise UpdateError("Update archive entry exceeds size limit")
                    names[name] = item
                if "RELEASE.json" in names:
                    prefix = ""
                else:
                    roots = {name.split("/", 1)[0] for name in names}
                    if len(roots) != 1:
                        raise UpdateError("Update archive missing release root")
                    prefix = next(iter(roots)) + "/"
                files = {name[len(prefix):]: item for name, item in names.items() if name.startswith(prefix) and not item.is_dir()}
                if not REQUIRED.issubset(files):
                    raise UpdateError("Update archive missing required files")
                if files["RELEASE.json"].file_size > 16384:
                    raise UpdateError("Release marker exceeds size limit")
                marker = json.loads(archive.read(files["RELEASE.json"]).decode("utf-8"))
                version = marker.get("version")
                _version(version)
                if marker.get("channel") != "public" or (expected_version and version != expected_version):
                    raise UpdateError("Release marker version or channel mismatch")
                if _version(version) <= _version(_marker(self.app)):
                    raise UpdateError("Update version must be newer")
                file_keys = {n.casefold() for n, item in names.items() if not item.is_dir()}
                for name in names:
                    if any(parent.as_posix().casefold() in file_keys for parent in Path(name).parents):
                        raise UpdateError("Update archive path conflicts with file")
                if archive.testzip() is not None:
                    raise UpdateError("Invalid update archive CRC")
                release.files = [(name, item.filename) for name, item in files.items()]
                return version, release
        except (zipfile.BadZipFile, ValueError, KeyError, AttributeError, EOFError, RuntimeError, zlib.error) as error:
            raise UpdateError("Invalid update archive") from error

    def _remove(self, path):
        self._safe(path)
        if path.exists():
            shutil.rmtree(path)

    def _stop(self):
        # Only the process this helper itself launched can be terminated.
        if self._child and self._child.poll() is None:
            self._child.terminate()
            try:
                self._child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._child.kill()
                self._child.wait(timeout=5)
        # A cold helper has no Popen handle. Never restore files underneath a
        # surviving service: authenticate the root's endpoint and await its lock.
        if self._service_idle():
            return
        path = self.root / 'service_ready.json'
        if _is_link(path):
            raise UpdateError('Unsafe service readiness record')
        ready = _json(path)
        port, token = ready.get('media_port'), ready.get('token')
        if (type(port) is not int or not 1024 <= port <= 65535
                or not isinstance(token, str) or not 16 <= len(token) <= 512):
            raise UpdateError('Running service ownership cannot be verified; rollback preserved')

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        base = f'http://127.0.0.1:{port}'
        try:
            with opener.open(base + '/__continue_health', timeout=3) as response:
                health = json.loads(response.read(8192))
            if (health.get('service') != 'ContinueBigPicture' or type(ready.get('pid')) is not int
                    or health.get('pid') != ready['pid'] or health.get('version') != ready.get('version')):
                raise UpdateError('Running service identity differs; rollback preserved')
            request = urllib.request.Request(base + '/__continue_stop', data=b'', headers={'X-Continue-Token': token})
            with opener.open(request, timeout=3) as response:
                if response.status != 204:
                    raise UpdateError('Running service refused authenticated stop')
        except UpdateError:
            raise
        except Exception:
            raise UpdateError('Cannot stop owned service; rollback preserved') from None
        until = time.monotonic() + 15
        while not self._service_idle():
            if time.monotonic() >= until:
                raise UpdateError('Service lock was not released; rollback preserved')
            time.sleep(0.1)

    def _service_idle(self):
        path = self.root / 'service.lock'
        if _is_link(path):
            raise UpdateError('Unsafe service lock')
        if not path.exists():
            return True
        with path.open('r+b', buffering=0) as stream:
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
                return True
            except OSError:
                return False

    def _pythonw(self):
        manifest = _json(self.root / "install.json")
        exe = manifest.get("pythonw") or manifest.get("pythonw_path")
        if not isinstance(exe, str) or not Path(exe).is_absolute() or not Path(exe).is_file():
            raise UpdateError("Installation manifest has no usable pythonw path")
        return exe

    def _start(self, app, nonce, version):
        env = os.environ.copy()
        env["CONTINUE_UPDATE_NONCE"] = nonce
        env["CONTINUE_HOME"] = str(self.root)
        self._started_at = self.clock()
        options = {"cwd": str(app), "env": env, "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        self._child = subprocess.Popen([self._pythonw(), str(app / "pc" / "gamehub_bp.py"), "run"], **options)

    def _restart_current(self):
        """Revalidate the installed release after the old service has exited."""
        with self._lock():
            if self._child is not None or _is_link(self.journal) or self.journal.exists():
                return False
            self._safe(self.app)
            _check_components(self.app / "pc" / "gamehub_bp.py")
            version = _marker(self.app)
            nonce = uuid.uuid4().hex
            self._start(self.app, nonce, version)
            return self._health(nonce, version)

    def ready(self, nonce, version, *, since=0):
        state = _json(self.root / "service_ready.json")
        return bool(state.get("nonce") == nonce and state.get("version") == version
            and isinstance(state.get("at"), (int, float)) and since <= state["at"] <= self.clock() + 5
            and pid_alive(state.get("pid")))

    def _health(self, nonce, version):
        until = time.monotonic() + 30
        while time.monotonic() < until:
            if self._child and self._child.poll() is not None:
                return False
            if self.ready(nonce, version, since=self._started_at):
                return True
            time.sleep(0.2)
        return False

    def _journal_paths(self, journal):
        paths = []
        for key, prefix in (("stage", "app.next-"), ("backup", "app.previous-")):
            name = journal.get(key)
            if not isinstance(name, str) or not (re.fullmatch(re.escape(prefix) + r"[a-f0-9]{32}", name)
                    or (key == "backup" and name == "app.prev" and journal.get("retain_backup") is True)):
                raise UpdateError("Unsafe update journal path")
            path = self.root / name
            self._safe(path)
            paths.append(path)
        return paths

    def _set_installed_version(self, version):
        """Keep install.json consistent with the atomically selected app tree."""
        _version(version)
        path = self.root / "install.json"
        if not path.exists():
            return
        if _is_link(path) or not path.is_file():
            raise UpdateError("Unsafe installation manifest")
        manifest = _json(path)
        if not manifest:
            raise UpdateError("Installation manifest is unreadable")
        manifest["version"] = version
        manifest["updated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock()))
        _write_json(path, manifest)

    def recover(self, *, stop=None, start=None, health=None):
        with self._lock():
            return self._recover(stop or self._stop, start or self._start, health or self._health)

    def _recover(self, stop, start, health):
        if _is_link(self.journal):
            raise UpdateError("Unsafe update journal")
        if not self.journal.exists():
            return {"recovered": False}
        journal = _json(self.journal)
        stage, backup = self._journal_paths(journal)
        self._safe(self.app)
        state = journal.get("state")
        if state not in ("staging", "prepared", "backed_up", "swapped", "confirmed", "rolled_back"):
            raise UpdateError("Invalid update journal state")
        if _version(journal.get("next")) <= _version(journal.get("current")):
            raise UpdateError("Invalid update journal versions")
        if state == "staging":
            # Extraction never selected a new app. In particular, app.prev may
            # belong to an older successful update and must not be rolled back.
            current = _marker(self.app)
            if current != journal.get("current"):
                raise UpdateError("Staging recovery found a different application")
            self._remove(stage)
            self.journal.unlink()
            return {"recovered": True, "rolled_back": False, "version": current}
        if state == "confirmed":
            confirmed_version = _marker(self.app)
            if confirmed_version != journal["next"] or stage.exists():
                raise UpdateError("Confirmed update does not match the selected release")
            if (not journal.get("retain_backup") and (backup / "RELEASE.json").exists()
                    and _marker(backup) != journal["current"]):
                raise UpdateError("Confirmed update has an unrelated backup")
            self._set_installed_version(confirmed_version)
            if not journal.get("retain_backup"):
                self._remove(backup)
            self.journal.unlink()
            return {"recovered": True, "rolled_back": False, "version": confirmed_version}
        if backup.exists():
            old_version = _marker(backup)
            if old_version != journal["current"] or state == "rolled_back":
                raise UpdateError("Update backup does not match previous release")
            if self.app.exists() and (stage.exists() or state == "prepared" or _marker(self.app) != journal["next"]):
                raise UpdateError("Update recovery found a different application")
            stop()
            if self.app.exists():
                # Park the entire failed release. A crash during recursive
                # cleanup can no longer leave a markerless app blocking retry.
                os.replace(self.app, stage)
            os.replace(backup, self.app)
            journal["state"] = "rolled_back"
            _write_json(self.journal, journal)
        elif self.app.exists() and _marker(self.app) == journal["current"]:
            # A crash between restoring app and recording rolled_back leaves
            # no backup; its public marker proves the original tree is back.
            old_version = _marker(self.app)
        else:
            raise UpdateError("Update recovery needs the previous application")
        self._remove(stage)
        nonce = uuid.uuid4().hex
        journal["state"] = "rolled_back"
        journal["nonce"] = nonce
        _write_json(self.journal, journal)
        start(self.app, nonce, old_version)
        if not health(nonce, old_version):
            raise UpdateError("Previous service restored but did not become ready")
        self._set_installed_version(old_version)
        self.journal.unlink()
        return {"recovered": True, "rolled_back": True, "version": old_version}

    def apply(self, zip_path, sha256, *, expected_version=None, stop=None, start=None, health=None):
        stop, start, health = stop or self._stop, start or self._start, health or self._health
        with self._lock():
            self._recover(stop, start, health)
            self._safe(self.app)
            current = _marker(self.app)
            path = Path(zip_path)
            version, release = self._inspect(path, sha256, expected_version)
            ident = uuid.uuid4().hex
            stage, backup = self.root / ("app.next-" + ident), self.root / ("app.previous-" + ident)
            journal = {"state": "staging", "stage": stage.name, "backup": backup.name,
                "current": current, "next": version, "nonce": uuid.uuid4().hex}
            self._journal_paths(journal)
            if stage.exists() or backup.exists():
                raise UpdateError("Selected update stage or backup already exists; directory preserved")
            _write_json(self.journal, journal)
            created = False
            try:
                stage.mkdir()
                created = True
                release.extract(stage)
                del release
                journal["state"] = "prepared"
                _write_json(self.journal, journal)
                try:
                    stop()
                    os.replace(self.app, backup)
                    journal["state"] = "backed_up"
                    _write_json(self.journal, journal)
                    os.replace(stage, self.app)
                    journal["state"] = "swapped"
                    _write_json(self.journal, journal)
                    start(self.app, journal["nonce"], version)
                    if not health(journal["nonce"], version):
                        raise UpdateError("New service did not become ready")
                    self._set_installed_version(version)
                    _write_json(self.journal, {**journal, "state": "confirmed"})
                except Exception as error:
                    recovery = self._recover(stop, start, health)
                    return {"ok": False, "version": current, "rolled_back": recovery.get("rolled_back", False),
                        "error": _safe_error_text(error, 300)}
                try:
                    self._remove(backup)
                    self.journal.unlink()
                except OSError:
                    # Confirmation is durable. Retry cleanup on next recovery.
                    return {"ok": True, "version": version, "rolled_back": False, "cleanup_pending": True}
                return {"ok": True, "version": version, "rolled_back": False}
            finally:
                if journal["state"] == "staging":
                    if created:
                        self._remove(stage)
                    self.journal.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Continue? PC release updater")
    parser.add_argument("--root", required=True)
    parser.add_argument("--apply", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--wait-pid", type=int)
    args = parser.parse_args(argv)
    updater = PublicUpdater(args.root)
    result = None
    waited = False
    try:
        if args.wait_pid:
            wait_for_pid(args.wait_pid)
            waited = True
        if args.apply:
            if not args.sha256:
                raise UpdateError("Missing release checksum")
            result = updater.apply(args.apply, args.sha256)
        else:
            result = updater.recover()
            if waited and updater._child is None and not updater._restart_current():
                raise UpdateError("Recovered service did not become ready")
        _write_json(updater.root / "update-result.json", {"at": updater.clock(), **result})
        return 0 if result.get("ok", result.get("recovered", True)) else 1
    except Exception as error:
        previous = False
        if waited and args.apply:
            # The service already exited after prevalidation; if the archive
            # changed meanwhile, restart its unchanged release installation.
            try:
                previous = updater._restart_current()
            except Exception:
                pass
        _write_json(updater.root / "update-result.json", {"at": updater.clock(), "ok": False,
            "error": _safe_error_text(error, 300), "restarted_previous": previous})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
