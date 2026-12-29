"""Read the observed ENSLAVED Steam Cloud layout. No gameplay claims."""
from __future__ import annotations

from collections import Counter
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import sys

try:
    from ddsaves._common import _stat_is_link, steam_userdata
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin/py_modules"))
    from ddsaves._common import _stat_is_link, steam_userdata

APPID = 245280
SAVE_NAMES = ("MAINSAVE", "DLC1SAVE")
MAX_BYTES = 4 * 1024 * 1024
MAX_NAMES = 4096
MAX_OBJECTS = 1024
MAX_TAGS = 16384
PADDING_END = 428


def checked_path(path) -> Path:
    raw = Path(path)
    if ".." in raw.parts:
        raise ValueError("parent traversal")
    candidate = Path(os.path.abspath(raw))
    for part in (*reversed(candidate.parents), candidate):
        if _stat_is_link(part.lstat()):
            raise ValueError("linked input")
    return candidate


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_nlink", 1) > 1:
        raise ValueError("expected a single-link regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def snapshot_bytes(path) -> bytes:
    source = checked_path(path)
    info = source.lstat()
    identity = _identity(info)
    if not 0 < info.st_size <= MAX_BYTES:
        raise ValueError("invalid save size")
    with source.open("rb") as stream:
        if _identity(os.fstat(stream.fileno())) != identity:
            raise ValueError("source changed before read")
        data = stream.read(info.st_size)
        if len(data) != info.st_size or _identity(os.fstat(stream.fileno())) != identity:
            raise ValueError("source changed during read")
    return data


class _Cursor:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, size):
        if size < 0 or self.pos + size > len(self.data):
            raise ValueError("invalid extent")
        start = self.pos
        self.pos += size
        return self.data[start:self.pos]

    def integer(self):
        return struct.unpack("<i", self.take(4))[0]

    def string(self, limit):
        size = self.integer()
        if not 1 <= size <= limit:
            raise ValueError("invalid string size")
        value = self.take(size)
        if value[-1] or 0 in value[:-1]:
            raise ValueError("invalid string termination")
        return value[:-1]


def _object(chunk, names, counts):
    def name():
        index = chunk.integer()
        if not 0 <= index < len(names):
            raise ValueError("invalid name reference")
        return names[index]

    if chunk.integer() != -1:
        raise ValueError("unknown object prefix")
    while name() != b"None":
        kind = name()
        size = chunk.integer()
        if chunk.integer() != 0 or counts.total() >= MAX_TAGS:
            raise ValueError("unsupported array index or too many tags")
        if kind == b"ByteProperty":
            name()  # enum type precedes the size-counted value
        elif kind == b"BoolProperty":
            if size or chunk.take(1)[0] not in (0, 1):
                raise ValueError("invalid boolean")
        value = _Cursor(chunk.take(size))
        if kind == b"StrProperty":
            value.string(65536)
        elif kind == b"ArrayProperty":
            length = value.integer()
            if length < 0 or 4 + 4 * length != size:
                raise ValueError("unsupported array stride")
            value.take(4 * length)
        elif kind in (b"IntProperty", b"FloatProperty"):
            value.take(4)
        elif kind == b"ByteProperty":
            index = value.integer()
            if not 0 <= index < len(names):
                raise ValueError("bad enum reference")
        elif kind == b"ObjectProperty" and size:
            value.take(size)  # opaque reference data
        elif kind != b"BoolProperty":
            raise ValueError("unsupported property")
        if value.pos != size:
            raise ValueError("property length mismatch")
        counts[kind.decode("ascii")] += 1
    if chunk.pos != len(chunk.data):
        raise ValueError("trailing object bytes")


def inspect_bytes(data: bytes) -> dict:
    if not isinstance(data, bytes) or not 436 <= len(data) <= MAX_BYTES:
        raise ValueError("unsupported input")
    if hashlib.sha1(data[20:]).digest() != data[:20] or any(data[20:PADDING_END]):
        raise ValueError("checksum or padding mismatch")
    body = _Cursor(data[PADDING_END:])
    if body.integer() != len(data) - PADDING_END - 4:
        raise ValueError("payload size mismatch")
    count = body.integer()
    if not 1 <= count <= MAX_NAMES:
        raise ValueError("invalid name count")
    names = [body.string(256) for _ in range(count)]
    if len(set(names)) != count or any(not re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]*", n)
                                       for n in names):
        raise ValueError("unsupported name table")
    if body.integer() != len(body.data) - body.pos:
        raise ValueError("archive size mismatch")
    # Only the observed fixed preamble is supported. Its contents are private.
    preamble = body.take(362)
    if struct.unpack_from("<i", preamble)[0] != 14 or struct.unpack_from("<i", preamble, 60)[0] != 22:
        raise ValueError("unknown archive layout")
    counts = Counter()
    objects = 0
    for group in range(3):
        number = 1 if group == 0 else body.integer()
        if number < 0 or objects + number > MAX_OBJECTS:
            raise ValueError("invalid group count")
        for _ in range(number):
            _object(_Cursor(body.take(body.integer())), names, counts)
        objects += number
    if not counts or body.pos != len(body.data):
        raise ValueError("empty or trailing archive")
    return {"container": "ue3_tagged", "stored_bytes": len(data),
            "checksum_verified": True, "name_count": count,
            "object_count": objects, "property_counts": dict(counts)}


def save_directories():
    return steam_userdata(APPID, "remote")


def _candidates(path_or_dir):
    roots = save_directories() if path_or_dir is None else [path_or_dir]
    for root in roots:
        try:
            directory = checked_path(root)
            if path_or_dir is not None and directory.is_file():
                yield directory
                continue
        except (OSError, ValueError):
            continue
        for filename in SAVE_NAMES:
            yield directory / filename


def read(path_or_dir=None) -> dict:
    card = {"place": None, "chapter": None, "objective": None, "progress": {},
            "facts": [], "proven": [], "unproven": [], "fact_sources": {},
            "status": "blocked", "diagnostics": {}}
    try:
        # Inspect a single directory at a time. Never pair different accounts.
        selected = None
        for path in _candidates(path_or_dir):
            if selected is not None and path.parent != selected:
                break
            key = path.name.upper()
            if key not in SAVE_NAMES:
                continue
            try:
                card["diagnostics"][key] = inspect_bytes(snapshot_bytes(path))
                selected = path.parent
            except (OSError, ValueError):
                continue
    except (OSError, TypeError, ValueError):
        pass
    return card
