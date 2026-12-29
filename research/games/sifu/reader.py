"""Read-only sifu research. Diagnostics only, no gameplay facts."""
from collections import Counter
import math
import os
from pathlib import Path
import stat

if __package__:
    from .tables import ROLES
else:
    from tables import ROLES

APPID = 2138710
MAX_BYTES = 8 * 1024 * 1024
OVERRIDE = "CONTINUE_SIFU_SAVE_DIR"
WINDOWS_ENV = "LOCALAPPDATA"
WINDOWS_SUBDIR = Path("Sifu/Saved/SaveGames")
PROTON_SUBDIR = Path("AppData/Local/Sifu/Saved/SaveGames")
SAVE_NAMES = tuple(ROLES)
BLOCK = 16
SAMPLE_BYTES = 200 * 1024


def inspect_bytes(name, raw):
    """Only measure aligned candidates. No signature or integrity is established."""
    if (name not in ROLES or not isinstance(raw, bytes) or not 2 * BLOCK <= len(raw) <= MAX_BYTES
            or len(raw) % BLOCK or raw.startswith(b"GVAS")):
        raise ValueError("outside the observed opaque layout")
    sample = raw[:SAMPLE_BYTES]
    entropy = -sum((n / len(sample)) * math.log2(n / len(sample))
                   for n in Counter(sample).values())
    distinct = {sample[pos:pos + BLOCK] for pos in range(0, len(sample), BLOCK)}
    return {"role": ROLES[name], "container": "opaque", "serialization_verified": False,
            "stored_bytes": len(raw), "blocks": len(raw) // BLOCK,
            "sample_bytes": len(sample), "entropy_bits_per_byte": round(entropy, 6),
            "repeated_sample_blocks": len(sample) // BLOCK - len(distinct)}


def _checked(path):
    raw = Path(path)
    if ".." in raw.parts or any(":" in part for part in raw.parts if part != raw.anchor):
        raise ValueError("unsafe path")
    absolute = Path(os.path.abspath(raw))
    for part in (*reversed(absolute.parents), absolute):
        info = part.lstat()
        tag = getattr(info, "st_reparse_tag", 0)
        if (stat.S_ISLNK(info.st_mode)
                or (bool(tag & 0x20000000) if tag else bool(getattr(info, "st_file_attributes", 0) & 0x400))):
            raise ValueError("linked input")
    return absolute, info


def _identity(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not 0 < info.st_size <= MAX_BYTES):
        raise ValueError("unsafe file or size")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def snapshot(path):
    """Read one bounded in-memory copy, checking both the handle and path."""
    path, info = _checked(path)
    expected = _identity(info)
    with path.open("rb") as stream:
        if _identity(os.fstat(stream.fileno())) != expected:
            raise ValueError("changed before read")
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size or _identity(os.fstat(stream.fileno())) != expected:
            raise ValueError("changed during read")
    if _identity(_checked(path)[1]) != expected:
        raise ValueError("replaced after read")
    return data


def candidate_directories():
    override = os.environ.get(OVERRIDE)
    if override:
        return [Path(override)]
    roots = []
    local = os.environ.get(WINDOWS_ENV)
    if local:
        roots.append(Path(local) / WINDOWS_SUBDIR)
    try:
        from ddsaves._common import proton_user
        roots.extend(user / PROTON_SUBDIR for user in proton_user(APPID))
    except (ImportError, OSError, ValueError):
        pass
    return list(dict.fromkeys(roots))


def _files(root):
    files = []
    for name in SAVE_NAMES:
        try:
            path, info = _checked(root / name)
        except FileNotFoundError:
            continue
        _identity(info)
        files.append(path)
    return files


def _account_files(root):
    found = []
    with os.scandir(root) as entries:
        for count, entry in enumerate(entries, 1):
            if count > 128:
                raise ValueError("directory limit")
            if not (entry.name.isascii() and entry.name.isdecimal() and len(entry.name) <= 20):
                continue
            folder, info = _checked(entry.path)
            if stat.S_ISDIR(info.st_mode):
                files = _files(folder)
                if files and found:
                    raise ValueError("select one account explicitly")
                found.extend(files)
    return found


def discover(path_or_dir=None):
    """Select a single directory. Never combine accounts or use mtime as order."""
    roots = candidate_directories() if path_or_dir is None else [path_or_dir]
    for supplied in roots[:32]:
        try:
            root, info = _checked(supplied)
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode) and path_or_dir is not None and root.name in SAVE_NAMES:
            _identity(info)
            return [root]
        if stat.S_ISDIR(info.st_mode):
            files = _files(root) or _account_files(root)
            if files:
                return files
    return []


def read(path_or_dir=None):
    card = {"place": None, "chapter": None, "objective": None, "progress": {},
            "facts": [], "proven": [], "unproven": [], "fact_sources": {},
            "status": "blocked", "diagnostics": {}}
    try:
        card["diagnostics"] = {path.name: inspect_bytes(path.name, snapshot(path))
                               for path in discover(path_or_dir)}
    except (OSError, ValueError, TypeError, OverflowError):
        card["reason"] = "unsafe_or_unsupported_input"
    return card
