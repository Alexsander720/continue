"""Explicit Windows release updates; stdlib only, no Steam/game process control.

Downloads and every redirect are restricted to the project's GitHub path or
GitHub's release asset CDNs (objects.githubusercontent.com and
release-assets.githubusercontent.com). A checksum is required, including offline use.
The detached helper reuses public_update's service start and health handshake.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid

from public_update import (PublicUpdater, UpdateError, MAX_DOWNLOAD, _is_link, _ReleaseArchive,
                           _marker, _write_json, wait_for_pid)


def verify_sha256_file(zip_path, sha256_path):
    """Return True or raise; accept a digest alone or sha256sum's named form."""
    _verified_digest(zip_path, sha256_path)
    return True


def _verified_digest(zip_path, sha256_path, expected=None):
    zip_path, sha256_path = Path(zip_path), Path(sha256_path)
    for path in (zip_path, sha256_path):
        path = path.absolute()
        if any(_is_link(part) for part in (path, *path.parents)) or not path.is_file():
            raise ValueError('Unsafe or missing update asset')
    if zip_path.stat().st_size > MAX_DOWNLOAD:
        raise ValueError('Update archive exceeds size limit')
    if sha256_path.stat().st_size > 4096:
        raise ValueError('Checksum file exceeds size limit')
    with sha256_path.open('r', encoding='ascii') as stream:
        text = stream.read(4097)
    match = re.fullmatch(r'([0-9a-fA-F]{64})(?:[ \t]+\*?([^\r\n]+))?\r?\n?', text)
    if not match or (match[2] is not None and match[2] != zip_path.name):
        raise ValueError('Missing or malformed SHA-256 checksum')
    digest = hashlib.sha256()
    total = 0
    with zip_path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            total += len(chunk)
            if total > MAX_DOWNLOAD:
                raise ValueError('Update archive exceeds size limit')
            digest.update(chunk)
    if not hmac.compare_digest(digest.hexdigest(), match[1].lower()) or (
            expected is not None and digest.hexdigest() != expected):
        raise ValueError('SHA-256 checksum mismatch')
    return digest.hexdigest()


def _safe_tree(path):
    """Reject symlinks and Windows junctions before copying/removing any tree."""
    path = Path(path).absolute()
    for parent in (path, *path.parents):
        if _is_link(parent):
            raise ValueError('Update path contains a link or junction')
    if path.is_dir():
        for base, dirs, files in os.walk(path, followlinks=False):
            if any(_is_link(Path(base) / name) for name in dirs + files):
                raise ValueError('Installation contains a link or junction')
    return path


def _remove_tree(path):
    path = _safe_tree(path)
    if path.exists():
        if not path.is_dir():
            raise ValueError('Expected an update directory')
        receipt = path / '.continue-update-owner.json'
        saved = receipt.read_bytes() if _owned_artifact(path, 'backup') else None
        identity = path.stat()
        hidden = bool(saved is not None and getattr(receipt.stat(), 'st_file_attributes', 0) & 2)

        def retry_readonly(function, name, exc_info):
            error = exc_info[1]
            if (not isinstance(error, PermissionError) or getattr(error, 'winerror', None) != 5
                    or function not in (os.unlink, os.rmdir)):
                raise error
            _safe_tree(name)
            os.chmod(name, stat.S_IREAD | stat.S_IWRITE)
            function(name)  # One retry only; sharing/persistent denials still propagate.

        try:
            shutil.rmtree(path, onerror=retry_readonly)
        except OSError:
            if saved is not None and _safe_tree(path).is_dir():
                remaining = path.stat()
                if (remaining.st_dev, remaining.st_ino) == (identity.st_dev, identity.st_ino):
                    if not receipt.exists():
                        temporary = receipt.with_name(receipt.name + '.tmp-' + uuid.uuid4().hex)
                        try:
                            with temporary.open('xb') as stream:
                                stream.write(saved)
                                stream.flush()
                                os.fsync(stream.fileno())
                            os.replace(temporary, receipt)
                        finally:
                            temporary.unlink(missing_ok=True)
                    if hidden and os.name == 'nt':
                        import ctypes
                        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                        kernel.SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong]
                        if not kernel.SetFileAttributesW(str(receipt), 2):
                            raise ctypes.WinError(ctypes.get_last_error())
            raise


def _artifact_owner(root):
    root = _safe_tree(root)
    manifest = root / 'install.json'
    if _is_link(manifest):
        raise ValueError('Unsafe installation ownership')
    if not manifest.exists():
        return None
    value = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict) or not isinstance(value.get('install_id'), str) or not value['install_id']:
        raise ValueError('Invalid installation ownership')
    return value['install_id']


def _owned_artifact(path, kind):
    """Names alone never authorize removal of a previous app/helper directory."""
    path = _safe_tree(path)
    receipt = path / '.continue-update-owner.json'
    try:
        if _is_link(receipt) or receipt.stat().st_size > 4096:
            return False
        value = json.loads(receipt.read_text(encoding='utf-8'))
        return (isinstance(value, dict) and value.get('schema') == 1 and value.get('root') == str(path.parent)
                and value.get('install_id') == _artifact_owner(path.parent)
                and value.get('kind') == kind and re.fullmatch(r'[a-f0-9]{32}', value.get('token', '')) is not None)
    except (OSError, ValueError, TypeError):
        return False


def _claim_artifact(path, kind):
    path = _safe_tree(path)
    _write_json(path / '.continue-update-owner.json', {
        'schema': 1, 'root': str(path.parent), 'install_id': _artifact_owner(path.parent),
        'kind': kind, 'token': uuid.uuid4().hex,
    })


def _preserve_user_data(source, destination):
    # Normal releases keep data beside app/. Also preserve legacy/portable data
    # stored inside app/. Release defaults must never overwrite existing values.
    kept = set()
    for item in source.iterdir():
        key = item.name.casefold()
        if key not in {'data', 'cache', 'resume_notes.json', 'card_layout.json', 'settings', 'settings.json',
                       'config.json', 'preferences.json'}:
            continue
        output = destination / item.name
        # Windows names are case insensitive; handle the same collision on Linux.
        for old in list(destination.iterdir()):
            if old.name.casefold() == key and old.name not in kept:
                if old.is_dir():
                    shutil.rmtree(old)
                else:
                    old.unlink()
        if item.is_dir():
            shutil.copytree(item, output)
        else:
            shutil.copy2(item, output)
        kept.add(item.name)


def _inspect(zip_path, target):
    validator = PublicUpdater.__new__(PublicUpdater)
    validator.app = target
    try:
        # Includes Windows path aliases, symlinks, duplicates, size limits,
        # required files and public/newer RELEASE.json validation.
        name = re.fullmatch(r'continue-pc-(\d+\.\d+\.\d+)\.zip', Path(zip_path).name)
        return validator._inspect_archive(_ReleaseArchive(Path(zip_path)), name[1] if name else None)
    except UpdateError as error:
        raise ValueError(str(error)) from error


def stage_update_zip(zip_path, sha256_path, target_dir, *, _journal=None, _expected=None):
    """Verify, prepare a clean tree, preserve data, and swap; retain target.prev.

    No installation files change until extraction and data copies succeed.
    Any failed rename restores the old tree. Call with the service stopped.
    Direct calls clear their journal after the swap; the lifecycle helper keeps
    its journal until the new service passes the health check.
    """
    expected = _verified_digest(zip_path, sha256_path, _expected)
    target = _safe_tree(target_dir)
    if not target.is_dir() or target == target.parent:
        raise ValueError('Existing installation directory required')
    own_journal = _journal is None
    _journal = _safe_tree(Path(_journal) if _journal is not None else target.parent / 'update-journal.json')
    if own_journal and _journal.exists():
        raise ValueError('Update recovery is pending; recover before staging another update')
    backup = _safe_tree(target.with_name(target.name + '.prev'))
    if backup.exists() and not _owned_artifact(backup, 'backup'):
        raise ValueError('Previous backup ownership is unknown; directory preserved')
    version, release = _inspect(zip_path, target)
    if release.sha256 != expected:
        raise ValueError('Update archive changed after verification')
    stage = _safe_tree(target.with_name(target.name + '.next-' + uuid.uuid4().hex))
    if stage.exists():
        raise ValueError('Selected update stage already exists; directory preserved')
    journal = {'state': 'staging', 'stage': stage.name, 'backup': backup.name,
               'current': _marker(target), 'next': version, 'nonce': uuid.uuid4().hex,
               'retain_backup': True}
    _write_json(_journal, journal)
    created = moved = swapped = False
    try:
        stage.mkdir()
        created = True
        release.extract(stage)
        del release
        # Refuse a replaced/changed download before selecting any extracted code.
        _verified_digest(zip_path, sha256_path, expected)
        _preserve_user_data(target, stage)
        _remove_tree(backup)
        journal['state'] = 'prepared'
        _write_json(_journal, journal)
        os.replace(target, backup)
        moved = True
        _claim_artifact(backup, 'backup')
        journal['state'] = 'backed_up'
        _write_json(_journal, journal)
        os.replace(stage, target)
        swapped = True
        journal['state'] = 'swapped'
        _write_json(_journal, journal)
        if own_journal:
            _journal.unlink()
        return {'ok': True, 'version': version}
    except BaseException:
        if moved:
            # The second rename either succeeded atomically or left no target.
            if swapped:
                os.replace(target, stage)
            elif target.exists():
                raise ValueError('Unexpected application during rollback; backup preserved')
            os.replace(backup, target)
        if created:
            _remove_tree(stage)
        _journal.unlink(missing_ok=True)
        raise


def rollback_update(target_dir):
    """Restore target.prev without deleting the active tree before the rename."""
    target = _safe_tree(target_dir)
    backup = _safe_tree(target.with_name(target.name + '.prev'))
    if not backup.is_dir():
        raise ValueError('Previous installation is unavailable')
    if not _owned_artifact(backup, 'backup'):
        raise ValueError('Previous backup ownership is unknown; directory preserved')
    _marker(backup)
    if target.is_dir():
        _preserve_user_data(target, backup)
    displaced = target.with_name(target.name + '.failed-' + uuid.uuid4().hex)
    moved = False
    try:
        if target.exists():
            os.replace(target, displaced)
            moved = True
        os.replace(backup, target)
    except BaseException:
        if moved:
            os.replace(displaced, target)
        raise
    if moved:
        _remove_tree(displaced)
    return {'ok': True, 'version': _marker(target)}


def _url(value):
    if not isinstance(value, str) or any(ord(c) <= 32 for c in value) or '\\' in value:
        raise ValueError('Invalid release URL')
    try:
        parsed = urllib.parse.urlsplit(value)
        path = urllib.parse.unquote(parsed.path)
        if (parsed.scheme != 'https' or parsed.port not in (None, 443)
                or parsed.username or parsed.password or parsed.fragment
                or parsed.hostname not in {'github.com', 'objects.githubusercontent.com', 'release-assets.githubusercontent.com'}
                or (parsed.hostname == 'github.com' and not path.startswith('/Alexsander720/continue/'))
                or '%' in path or '\\' in path or any(p in ('.', '..') for p in path.split('/'))):
            raise ValueError()
    except ValueError:
        raise ValueError('Release download requires an approved HTTPS GitHub URL') from None
    return value


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        _url(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


METADATA_URL = 'https://api.github.com/repos/Alexsander720/continue/releases/latest'


def _fetch_release(url, limit):
    # Only release discovery may contact the exact API endpoint. The checksum
    # fetched during check() must obey the same policy as the later ZIP download.
    if url != METADATA_URL:
        _url(url)
    opener = urllib.request.build_opener(_Redirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    request = urllib.request.Request(url, headers={'User-Agent': 'Continue-PC', 'Accept': 'application/vnd.github+json'})
    with opener.open(request, timeout=20) as response:
        if response.geturl() != METADATA_URL:
            _url(response.geturl())
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError('Release metadata exceeds size limit')
        return data


def _download(url, destination, limit):
    _url(url)
    opener = urllib.request.build_opener(_Redirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    request = urllib.request.Request(url, headers={'User-Agent': 'Continue-PC'})
    deadline = time.monotonic() + 120
    with opener.open(request, timeout=20) as response, destination.open('xb') as output:
        _url(response.geturl())
        length = response.headers.get('Content-Length')
        if length and (not length.isdigit() or int(length) > limit):
            raise ValueError('Release download exceeds size limit')
        total = 0
        while True:
            if time.monotonic() >= deadline:
                raise ValueError('Release download timed out')
            block = response.read(min(65536, limit + 1 - total))
            if not block:
                break
            total += len(block)
            if total > limit:
                raise ValueError('Release download exceeds size limit')
            output.write(block)


def download_verified_release(release_info, staging_dir):
    """Download both assets; return (zip_path, checksum_path) only after verification."""
    url = _url(release_info.get('url'))
    sha_url = _url(release_info.get('sha256_url'))
    name = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit('/', 1)[-1])
    if not re.fullmatch(r'continue-pc-\d+\.\d+\.\d+\.zip', name):
        raise ValueError('Unexpected PC release asset name')
    version = release_info.get('latest') or release_info.get('version')
    if version and name != 'continue-pc-' + str(version) + '.zip':
        raise ValueError('Release version and asset name disagree')
    folder = _safe_tree(staging_dir)
    folder.mkdir(parents=True, exist_ok=True)
    # A private unique subdirectory prevents concurrent or stale-file collisions.
    work = Path(tempfile.mkdtemp(prefix='release-', dir=folder))
    archive, checksum = work / name, work / (name + '.sha256')
    try:
        _download(sha_url, checksum, 4096)
        _download(url, archive, MAX_DOWNLOAD)
        verify_sha256_file(archive, checksum)
        expected = release_info.get('sha256')
        if expected and not hmac.compare_digest(hashlib.sha256(archive.read_bytes()).hexdigest(), str(expected).lower()):
            raise ValueError('Release metadata checksum mismatch')
        return archive, checksum
    except BaseException:
        _remove_tree(work)
        raise


class VerifiedUpdater(PublicUpdater):
    """Existing service lifecycle with the explicit verified-swap implementation."""

    def __init__(self, root, *, fetch=None, clock=None):
        super().__init__(root, fetch=fetch or _fetch_release, clock=clock)

    def apply_verified(self, archive, checksum, *, start=None, health=None, stop=None, expected_sha256=None):
        start, health, stop = start or self._start, health or self._health, stop or self._stop
        with self._lock():
            self._recover(stop, start, health)
            self._safe(self.app)
            current = _marker(self.app)
            expected = _verified_digest(archive, checksum, expected_sha256)
            _inspect(archive, self.app)
            nonce = uuid.uuid4().hex
            try:
                stop()
                result = stage_update_zip(archive, checksum, self.app, _journal=self.journal, _expected=expected)
                start(self.app, nonce, result['version'])
                if not health(nonce, result['version']):
                    raise UpdateError('Updated service did not become ready')
                self._set_installed_version(result['version'])
                journal = json.loads(self.journal.read_text(encoding='utf-8'))
                journal['state'] = 'confirmed'
                _write_json(self.journal, journal)
                try:
                    self.journal.unlink()
                except OSError:
                    return {**result, 'restarted': True, 'error': None, 'cleanup_pending': True}
                return {**result, 'restarted': True, 'error': None}
            except Exception:
                if self.journal.exists():
                    restored = self._recover(stop, start, health)
                    if restored.get('rolled_back'):
                        return {'ok': False, 'version': restored['version'], 'restarted': True,
                                'error': 'Update failed; previous installation restored'}
                    # Staging recovery only cleans up. This helper already
                    # stopped the service, so it must also restart it below.
                stop()
                if _marker(self.app) != current:
                    rollback_update(self.app)
                nonce = uuid.uuid4().hex
                start(self.app, nonce, current)
                restarted = bool(health(nonce, current))
                return {'ok': False, 'version': current, 'restarted': restarted,
                        'error': 'Update failed; previous installation restored'}

    def spawn_verified_helper(self, archive, checksum, *, wait_pid):
        self._safe(self.app)
        expected = _verified_digest(archive, checksum)
        _inspect(archive, self.app)
        recovery = self.root / 'update-helper.py'
        if _is_link(recovery) or _is_link(self.journal) or self.journal.exists():
            raise ValueError('Update recovery is pending or unsafe')
        temporary = recovery.with_name(recovery.name + '.tmp-' + uuid.uuid4().hex)
        output = temporary.open('xb')
        try:
            with output, Path(__file__).with_name('public_update.py').open('rb') as source:
                shutil.copyfileobj(source, output)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, recovery)
        finally:
            temporary.unlink(missing_ok=True)
        # Both trusted local modules live outside app/ while it is renamed.
        helper = Path(tempfile.mkdtemp(prefix='self-update-', dir=self.root))
        try:
            _claim_artifact(helper, 'helper')
            for name in ('self_update.py', 'public_update.py'):
                shutil.copyfile(Path(__file__).with_name(name), helper / name)
            options = {'cwd': str(self.root), 'stdin': subprocess.DEVNULL,
                       'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
            if os.name == 'nt':
                options['creationflags'] = subprocess.CREATE_NO_WINDOW
            return subprocess.Popen([self._pythonw(), str(helper / 'self_update.py'),
                '--root', str(self.root), '--archive', str(archive), '--checksum', str(checksum),
                '--sha256', expected, '--wait-pid', str(wait_pid)], **options)
        except BaseException:
            _remove_tree(helper)
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--archive', required=True, type=Path)
    parser.add_argument('--checksum', required=True, type=Path)
    parser.add_argument('--sha256')
    parser.add_argument('--wait-pid', required=True, type=int)
    args = parser.parse_args(argv)
    updater = VerifiedUpdater(args.root)
    waited = False
    try:
        # Older local launchers only pass a checksum file. Pin it before waiting.
        expected = args.sha256 if args.sha256 is not None else _verified_digest(args.archive, args.checksum)
        wait_for_pid(args.wait_pid)
        waited = True
        result = updater.apply_verified(args.archive, args.checksum, expected_sha256=expected)
    except Exception:
        restarted = False
        # Prevalidation may fail after service exit (for example a removed ZIP).
        if waited and updater._child is None and not updater.journal.exists():
            try:
                version, nonce = _marker(updater.app), uuid.uuid4().hex
                updater._start(updater.app, nonce, version)
                restarted = updater._health(nonce, version)
            except Exception:
                pass
        result = {'ok': False, 'version': None, 'restarted': restarted, 'error': 'PC update failed'}
    _write_json(updater.root / 'update-result.json', {**result, 'at': updater.clock()})
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
