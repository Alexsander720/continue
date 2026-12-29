"""Read-only bleach_rebirth_of_souls research. Diagnostics only, no gameplay facts."""
from collections import Counter
import os
from pathlib import Path
import stat
import struct

if __package__:
    from .tables import CHILDREN, WIDTHS
else:
    from tables import CHILDREN, WIDTHS

APPID = 1689620
MAX_BYTES = 1_800_787
OVERRIDE = "CONTINUE_BLEACH_REBIRTH_OF_SOULS_SAVE_DIR"
WINDOWS_ENV = "APPDATA"
WINDOWS_SUBDIR = Path("BLEACH Rebirth of Souls/Savedata")
PROTON_SUBDIR = Path("AppData/Roaming/BLEACH Rebirth of Souls/Savedata")
SAVE_NAMES = ("savedata.bin",)
_HEADER = struct.Struct("<III")
_WORD = struct.Struct("<I")


def inspect_bytes(name, raw):
    """Validate the complete observed shape without trusting file-supplied sizes."""
    if name not in SAVE_NAMES or not isinstance(raw, bytes) or len(raw) != MAX_BYTES:
        raise ValueError("unsupported name or container size")
    tags, fields = {}, {}
    used_tags = set()
    widths = Counter()
    position = 0
    nodes = 0

    def children(parent):
        nonlocal position, nodes
        shape = CHILDREN[parent]
        count, = _WORD.unpack_from(raw, position)
        position += _WORD.size
        if count != sum(n for _, n in shape):
            raise ValueError("incorrect child count")
        seen_fields = set()
        for ordinal, (kind, repetitions) in enumerate(shape):
            for index in range(repetitions):
                tag, field, actual = _HEADER.unpack_from(raw, position)
                position += _HEADER.size
                nodes += 1
                if not tag or not field or actual != index:
                    raise ValueError("invalid record header")
                if kind not in tags:
                    if tag in used_tags:
                        raise ValueError("aliased type")
                    used_tags.add(tag)
                    tags[kind] = tag
                if tags[kind] != tag or fields.setdefault((parent, ordinal), field) != field:
                    raise ValueError("inconsistent tag or field")
                if index == 0:
                    if field in seen_fields:
                        raise ValueError("duplicate field")
                    seen_fields.add(field)
                if kind in CHILDREN:
                    children(kind)
                else:
                    width = WIDTHS[kind]
                    widths[width] += 1
                    position += width
        return count

    roots = children("root")
    if position != len(raw):
        raise ValueError("incomplete layout")
    return {"stored_bytes": position, "root_records": roots, "records": nodes,
            "distinct_tags": len(tags), "leaf_counts_by_width": dict(widths)}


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
