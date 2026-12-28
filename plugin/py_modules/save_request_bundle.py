"""Bounded, local-only save samples. Metadata is anonymous; save bytes are unmodified.

No network, game execution, or writes to source directories. Archive names are
numbered deliberately: even a relative filename may contain an account identity.
"""
from __future__ import annotations

import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile

MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_FILES = 200
MAX_ENTRIES = 10000
MAX_DEPTH = 20
SKIP_DIRS = frozenset({'cache', 'caches', 'shadercache', 'shader_cache', 'logs', 'log',
                       'crashdumps', 'crashes', 'temp', 'tmp', 'webcache', 'gpucache',
                       'd3dscache', 'node_modules', 'code cache', 'browser', 'windows',
                       'microsoft', 'packages', 'steam', 'cef', '__pycache__'})
SKIP_SUFFIXES = frozenset({'.log', '.dmp', '.tmp', '.exe', '.dll', '.so', '.zip',
                           '.mp4', '.webm', '.mp3', '.wav', '.pak', '.vpk'})
SAFE_SUFFIXES = frozenset({'.sav', '.save', '.dat', '.bin', '.json', '.ini', '.db',
                           '.sqlite', '.xml', '.prefs', '.info', '.bak'})
SHARE_README = '''Continue? community save request
https://github.com/Alexsander720/continue/discussions/6

Share 2-3 saves from different stages of ONE playthrough, in stage order.
Describe what changed in the game between stages (chapter, quest, inventory).
This bundle is one snapshot; collect later stages separately and rename the ZIP
or choose another output directory before collecting again.

MANIFEST.json lists anonymous archive paths, byte sizes and SHA-256 hashes.
Original filenames and directory names are omitted to protect account identities.
Files in saves/ are UNMODIFIED and may themselves contain personal information.
Inspect them before posting publicly. No files are uploaded automatically.
Auto-discovery uses Steam remote saves and matching game-specific directories.
If the game's save directory is unknown, select it explicitly with --save-dir.
'''


def is_windows():
    return sys.platform == 'win32'


def _appid(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(r'[0-9]{1,10}', str(value)):
        raise ValueError('AppID must contain ASCII digits only')
    if not 0 < int(value) < 2**32:
        raise ValueError('AppID is outside the Steam range')
    return str(int(value))


_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, 'IO_REPARSE_TAG_SYMLINK', 0xA000000C),
        getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', 0xA0000003),
    ) if tag
)


def _stat_is_link(info):
    if stat.S_ISLNK(getattr(info, 'st_mode', 0)):
        return True
    tag = getattr(info, 'st_reparse_tag', 0)
    if tag:
        return bool(tag & 0x20000000) or (tag in _WIN_LINK_TAGS)
    return bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def _safe(path):
    """Refuse symlinks and NTFS junction ancestors while allowing OneDrive cloud placeholders."""
    path = Path(os.path.abspath(path))
    try:
        for part in (path, *path.parents):
            info = part.lstat()
            if _stat_is_link(info):
                return False
        return True
    except OSError:
        return False


def _children(path):
    if not _safe(path) or not path.is_dir():
        return []
    try:
        # Bound enumeration as well as the number of copied files.
        with os.scandir(path) as entries:
            children = []
            for entry in entries:
                if len(children) >= MAX_ENTRIES:
                    raise ValueError('Too many entries; choose a narrower --save-dir')
                children.append(Path(entry.path))
        return sorted(children)
    except OSError:
        return []


def _read(path, limit):
    if not _safe(path):
        raise ValueError('Linked or inaccessible source refused')
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('Nonregular source refused')
    if before.st_size > limit:
        raise ValueError('Save request exceeds 32 MiB; choose a narrower --save-dir')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        current = os.fstat(stream.fileno())
        if (not stat.S_ISREG(current.st_mode) or (current.st_dev, current.st_ino) != (before.st_dev, before.st_ino)
                or not _safe(path)):
            raise ValueError('Source changed during collection; retry when saving has finished')
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    if len(data) > limit:
        raise ValueError('Save request exceeds 32 MiB; choose a narrower --save-dir')
    if len(data) != before.st_size or after.st_mtime_ns != before.st_mtime_ns:
        raise ValueError('Source changed during collection; retry when saving has finished')
    return data


def _game_name(appid, libraries):
    for library in libraries:
        path = library / 'steamapps' / ('appmanifest_' + appid + '.acf')
        try:
            text = _read(path, 256 * 1024).decode('utf-8', errors='replace')
        except (OSError, ValueError):
            continue
        match = re.search(r'"name"\s+"((?:\\.|[^"\\])*)"', text)
        if match:
            return match[1].replace('\\\\', '\\').replace('\\"', '"')[:512]
    return None


def _redact_name(value, home, libraries, extra_userdata=None):
    if value is None:
        return None
    try:
        runtime_home = Path.home()
    except RuntimeError:
        runtime_home = home
    names = {home.name, runtime_home.name, os.environ.get('USER', ''), os.environ.get('USERNAME', '')}
    try:
        names.add(getpass.getuser())
    except (OSError, KeyError):
        pass
    for library in libraries:
        names.update(p.name for p in _children(library / 'userdata'))
    for ud in (extra_userdata or ()):
        names.update(p.name for p in _children(ud))
    # Remove full home/Steam roots before shorter identity fragments.
    for path in (home, runtime_home, *libraries):
        for form in (str(path), path.as_posix()):
            value = re.sub(re.escape(form), '[redacted]', value, flags=re.I)
    value = re.sub(r'(?:[A-Za-z]:[\\/]|/)[^\r\n]*', '[redacted]', value)
    value = re.sub(r'\d{7,}', '[redacted]', value)
    for name in sorted(filter(None, names), key=len, reverse=True):
        value = re.sub(re.escape(name), '[redacted]', value, flags=re.I)
    return ''.join(c for c in value if c.isprintable())[:256]


def _is_actual_home(home):
    try:
        return home == Path.home()
    except (RuntimeError, OSError):
        return False


def _profile_roots(home):
    actual_profile = _is_actual_home(home)
    roots = [home / 'Documents', home / 'Saved Games',
            Path(os.environ.get('LOCALAPPDATA') or home / 'AppData/Local') if actual_profile else home / 'AppData/Local',
            Path(os.environ.get('APPDATA') or home / 'AppData/Roaming') if actual_profile else home / 'AppData/Roaming',
            home / 'AppData/LocalLow']
    # Respect redirected Documents (e.g. OneDrive) for the actual Windows profile.
    # Injected fixture homes never consult another account's registry paths.
    if actual_profile and os.environ.get('USERPROFILE') and Path(os.environ['USERPROFILE']) == home:
        from ddsaves._common import documents_dirs
        roots.extend(documents_dirs())
    return list(dict.fromkeys(roots))


def _discover(appid, libraries, home, game_name, extra_userdata=None):
    sources = []
    profiles = []
    for ud in (extra_userdata or ()):
        sources.extend(p / appid / 'remote' for p in _children(ud))
    for library in libraries:
        sources.extend(p / appid / 'remote' for p in _children(library / 'userdata'))
        user = library / 'steamapps/compatdata' / appid / 'pfx/drive_c/users/steamuser'
        profiles.extend(_profile_roots(user))
    if is_windows():
        profiles.extend(_profile_roots(home))
    normalize = lambda text: re.sub(r'[^a-z0-9]', '', text.casefold())
    keys = {appid}
    if game_name and len(normalize(game_name)) >= 3:
        keys.add(normalize(game_name))
    # Inspect at most game/publisher directory names. Never recursively collect a
    # profile root: a game's Proton prefix can also contain launcher credentials.
    for base in profiles:
        for path in _children(base):
            if normalize(path.name) in keys:
                sources.append(path)
            elif _safe(path) and path.is_dir() and path.name.casefold() not in SKIP_DIRS:
                sources.extend(child for child in _children(path) if normalize(child.name) in keys)
    return list(dict.fromkeys(p for p in sources if _safe(p) and p.is_dir()))


def _files(sources, skip=frozenset()):
    """`skip`: folder names of the other Steam accounts of this device; their saves are not this player's to send."""
    seen, entries = set(), 0
    for source_index, source in enumerate(sources, 1):
        stack = [(source, 0)]
        while stack:
            directory, depth = stack.pop()
            for path in _children(directory):
                entries += 1
                if entries > MAX_ENTRIES or depth > MAX_DEPTH:
                    raise ValueError('Save scan limit reached; choose a narrower --save-dir')
                if not _safe(path) or path.name.startswith('.') or path.name in skip:
                    continue
                info = path.lstat()
                if stat.S_ISDIR(info.st_mode):
                    name = path.name.casefold()
                    if name not in SKIP_DIRS and not any(part in name for part in ('cache', 'shader', 'crash')):
                        stack.append((path, depth + 1))
                elif stat.S_ISREG(info.st_mode) and path.suffix.casefold() not in SKIP_SUFFIXES:
                    stem = path.stem.casefold()
                    if (any(word in stem for word in ('cache', 'shader', 'crash')) or stem in ('log', 'logs')
                            or stem.startswith('log_') or stem.endswith('_log')):
                        continue
                    identity = (info.st_dev, info.st_ino)
                    if identity not in seen:
                        seen.add(identity)
                        yield source_index, path, info.st_size


def _default_out(home):
    candidates = [home / 'Desktop']
    if is_windows():
        from tester_report import windows_known_folder
        for folder in ('B4BFCC3A-DB2C-424C-B029-7FE99A87C641', '374DE290-123F-4565-9164-39C4925E467B'):
            try:
                directory = windows_known_folder(folder)
                # Redirected known folders (e.g. OneDrive Desktop) only apply when
                # home is the actual profile and home/Desktop is absent, or inside home.
                if directory and (_is_actual_home(home) or directory.is_relative_to(home)):
                    candidates.append(directory)
            except (OSError, AttributeError, ValueError):
                pass
    candidates.append(home / 'Downloads')
    for path in candidates:
        if path.is_dir() and os.access(path, os.W_OK):
            return path
    raise ValueError('No writable Desktop/Downloads directory; choose --out')


def _expand_steam_root(steam_root):
    libs = []
    if not steam_root:
        return libs
    root = Path(steam_root)
    if _safe(root) and root.is_dir():
        libs.append(root)
        vdf = root / 'steamapps' / 'libraryfolders.vdf'
        try:
            if _safe(vdf) and vdf.is_file():
                text = _read(vdf, 256 * 1024).decode('utf-8', errors='replace')
                for match in re.findall(r'"path"\s+"([^"\n]+)"', text):
                    cand = Path(match.replace('\\\\', '\\'))
                    if _safe(cand) and cand.is_dir():
                        libs.append(cand)
        except (OSError, ValueError):
            pass
    return libs


def collect_bundle(appid, *, out=None, save_dir=None, dry_run=False, libraries=None, home=None, steam_root=None):
    """Return redacted summary only. Explicit directories replace auto-discovery.

    libraries/home are injectable for offline synthetic tests. Caps apply to all
    selected saves together; exceeding them fails rather than silently truncating.
    """
    appid = _appid(appid)
    extra_userdata = []
    if home is None or libraries is None:
        from ddsaves._common import deck_home, steam_libraries
        home = Path(home) if home is not None else (Path.home() if is_windows() else deck_home())
        if libraries is None:
            discovered = _expand_steam_root(steam_root)
            explicit_ud = os.environ.get('CONTINUE_STEAM_USERDATA_DIR', '').strip()
            if explicit_ud:
                for part in explicit_ud.split(os.pathsep):
                    if part.strip():
                        p_ud = Path(part.strip())
                        extra_userdata.append(p_ud)
                        discovered.extend(_expand_steam_root(p_ud.parent))
            discovered.extend(steam_libraries())
            libraries = discovered
    home, libraries = Path(home), list(dict.fromkeys(Path(p) for p in libraries))
    game_name = _game_name(appid, libraries)
    if save_dir is not None:
        source = Path(save_dir).absolute()
        if not _safe(source) or not source.is_dir():
            raise ValueError('Save directory must exist without symlinks or junctions')
        sources, skip = [source], frozenset()
    else:
        import steam_account
        skip = steam_account.others([*libraries, *(ud.parent for ud in extra_userdata)])
        sources = [p for p in _discover(appid, libraries, home, game_name, extra_userdata=extra_userdata)
                   if skip.isdisjoint(p.parts)]
        if not sources:
            raise ValueError('No game-specific save location found. Use --save-dir with the directory containing this game\'s saves; Proton profile roots are never collected automatically')
    files, total = [], 0
    for source_index, path, size in _files(sources, skip):
        if len(files) >= MAX_FILES or total + size > MAX_TOTAL_BYTES:
            raise ValueError('Save request exceeds 32 MiB or 200 files; choose a narrower --save-dir')
        files.append((source_index, path))
        total += size
    if not files:
        raise ValueError('No save files found; specify --save-dir')
    # Read bounded copies before opening output. Sources are never modified.
    payloads, listing, total = [], [], 0
    for index, (source_index, path) in enumerate(files, 1):
        data = _read(path, MAX_TOTAL_BYTES - total)
        total += len(data)
        suffix = path.suffix.casefold() if path.suffix.casefold() in SAFE_SUFFIXES else '.bin'
        relative = 'saves/source-%03d/file-%04d%s' % (source_index, index, suffix)
        listing.append({'path': relative, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
        payloads.append((relative, data))
    manifest = {'appid': appid, 'game_name': _redact_name(game_name, home, libraries, extra_userdata=extra_userdata),
                'platform': 'windows' if is_windows() else 'linux' if sys.platform.startswith('linux') else 'other',
                'file_count': len(listing), 'files': listing}
    archive_name = 'continue-save-request-' + appid + '.zip'
    summary = {'ok': True, 'appid': appid, 'game_name': manifest['game_name'],
               'file_count': len(listing), 'total_bytes': total, 'archive': archive_name,
               'dry_run': bool(dry_run), 'files': listing}
    if dry_run:
        return summary
    directory = Path(out) if out is not None else _default_out(home)
    if not directory.is_dir():
        raise ValueError('Output directory must already exist')
    if any(directory.resolve().is_relative_to(source.resolve()) for source in sources):
        raise ValueError('Output must be outside save directories')
    destination = directory / archive_name
    # Exclusive creation refuses existing files and symlinks. Clean only our output.
    with destination.open('xb') as output:
        try:
            with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zipped:
                zipped.writestr('MANIFEST.json', json.dumps(manifest, ensure_ascii=True, indent=2) + '\n')
                zipped.writestr('README_HOW_TO_SHARE.txt', SHARE_README)
                for relative, data in payloads:
                    zipped.writestr(relative, data)
            if output.tell() > MAX_TOTAL_BYTES:
                raise ValueError('ZIP exceeds 32 MiB; choose a narrower --save-dir')
        except BaseException:
            output.close()
            destination.unlink(missing_ok=True)
            raise
    summary['output_location'] = directory.name if directory.name in ('Desktop', 'Downloads') else 'chosen directory'
    return summary
