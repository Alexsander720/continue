"""Bounded, data-only save helpers. Python 3.11+, standard library only.

No discovery, network, mutation of saves, class deserialization, or logging of
private paths. All byte limits are inclusive. Format parsers raise SaveFormatError;
SQLite may also raise sqlite3.DatabaseError and file I/O may raise OSError.
Callers must keep missing saves distinct from malformed saves. SQLite is a
context manager; its only writes are an owned temporary fallback snapshot.
Optional GVAS/NRBF decoders are the project's existing data-only modules.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import importlib
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import struct
import tempfile

DEFAULT_MAX_BYTES = 8 * 1024 * 1024
HARD_MAX_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 64
MAX_ENTRIES = 100_000


class SaveFormatError(ValueError):
    """Malformed, ambiguous, or unsupported save data."""


class SizeLimitError(SaveFormatError):
    """Configured resource bound exceeded."""


class UnsafePathError(SaveFormatError):
    """Not a regular file, or a symlink/junction in the path."""


class ParserUnavailableError(SaveFormatError):
    """An optional stdlib or project decoder is unavailable."""


def _limit(value, ceiling=HARD_MAX_BYTES):
    if type(value) is not int or not 0 < value <= ceiling:
        raise ValueError("limit must be a positive integer within the hard bound")
    return value


_WIN_NAME_SURROGATE_BIT = 0x20000000
_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
    ) if tag
)


def _linked(info):
    if stat.S_ISLNK(getattr(info, "st_mode", 0)):
        return True
    # Reject all Microsoft Name Surrogate reparse tags (bit 0x20000000: symlinks,
    # junctions, WSL LX symlinks); allow Windows OneDrive cloud placeholders (0x9000xxxx).
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & _WIN_NAME_SURROGATE_BIT) or (tag in _WIN_LINK_TAGS)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _checked_path(path):
    # Do not resolve(): it hides symlinks. Check each lexical component instead.
    try:
        raw = os.fspath(path)
    except TypeError as exc:
        raise UnsafePathError("invalid save path") from exc
    if (isinstance(raw, str) and "\x00" in raw) or (isinstance(raw, bytes) and b"\x00" in raw):
        raise UnsafePathError("NUL byte in save path is unsupported")
    if ".." in Path(path).parts:
        raise UnsafePathError("parent traversal in save path is unsupported")
    path = Path(os.path.abspath(raw))
    for component in [*reversed(path.parents), path]:
        if _linked(component.lstat()):
            raise UnsafePathError("linked save paths are unsupported")
    if not stat.S_ISREG(path.lstat().st_mode):
        raise UnsafePathError("save must be a regular file")
    return path


@contextmanager
def _open_regular(path):
    target = _checked_path(path)
    descriptors = []
    try:
        if os.name == "posix" and os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
            # Pin every directory. Replacing a parent after this cannot redirect
            # the read; O_NONBLOCK also protects against a raced-in FIFO.
            parent = os.open(target.anchor, os.O_RDONLY | os.O_DIRECTORY)
            descriptors.append(parent)
            for part in target.parts[1:-1]:
                parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                descriptors.append(parent)
            fd = os.open(target.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        elif os.name == "nt":
            # Open with FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE (0x7) so a running
            # game's atomic MoveFileExW/os.replace save write NEVER gets WinError 5 while we read.
            import ctypes
            import msvcrt
            from ctypes import wintypes
            before = target.lstat()
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            create_file = kernel32.CreateFileW
            create_file.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
            ]
            create_file.restype = wintypes.HANDLE
            close_handle = kernel32.CloseHandle
            close_handle.argtypes = [wintypes.HANDLE]
            handle = create_file(
                str(target),
                0x80000000,   # GENERIC_READ
                0x00000007,   # FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE
                None,
                3,            # OPEN_EXISTING
                0x08000000,   # FILE_FLAG_SEQUENTIAL_SCAN
                None,
            )
            if handle == wintypes.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            except Exception:
                close_handle(handle)
                raise
            descriptors.append(fd)
            opened = os.fstat(fd)
            _checked_path(target)
            if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
                raise UnsafePathError("save changed during open")
            descriptors.pop()
        else:
            before = target.lstat()
            fd = os.open(target, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))
            descriptors.append(fd)
            opened = os.fstat(fd)
            _checked_path(target)
            if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
                raise UnsafePathError("save changed during open")
            descriptors.pop()
        descriptors.append(fd)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise UnsafePathError("save must be a regular file")
        yield fd
    finally:
        for fd in reversed(descriptors):
            os.close(fd)


def bounded_read_bytes(path, *, max_bytes=DEFAULT_MAX_BYTES):
    """Read at most max_bytes+1; reject links, nonregular files and growth past cap."""
    _limit(max_bytes)
    with _open_regular(path) as fd:
        if os.fstat(fd).st_size > max_bytes:
            raise SizeLimitError("save exceeds byte limit")
        parts, size = [], 0
        while size <= max_bytes:
            chunk = os.read(fd, min(65536, max_bytes + 1 - size))
            if not chunk:
                break
            parts.append(chunk)
            size += len(chunk)
        if size > max_bytes or os.fstat(fd).st_size > max_bytes:
            raise SizeLimitError("save exceeds byte limit")
        return b"".join(parts)


def _decode(raw, encodings):
    if raw.startswith((b"\xff\xfe\0\0", b"\0\0\xfe\xff")):
        encodings = ("utf-32",)
    elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ("utf-16",)
    elif raw.startswith(b"\xef\xbb\xbf"):
        encodings = ("utf-8-sig",)
    for encoding in encodings:
        try:
            return raw.decode(encoding, errors="strict")
        except UnicodeError:
            pass
    raise SaveFormatError("save text encoding is unsupported")


def bounded_read_text(path, *, max_bytes=DEFAULT_MAX_BYTES, encodings=("utf-8-sig",)):
    """BOM-aware, strict decoding; legacy fallbacks must be explicitly opted in."""
    return _decode(bounded_read_bytes(path, max_bytes=max_bytes), encodings)


def _text(data, max_bytes):
    _limit(max_bytes)
    if isinstance(data, bytes):
        if len(data) > max_bytes:
            raise SizeLimitError("input exceeds byte limit")
        return _decode(data, ("utf-8-sig",))
    if not isinstance(data, str):
        raise TypeError("parser expects text or bytes, not a file path")
    if len(data) > max_bytes:
        raise SizeLimitError("input exceeds byte limit")
    try:
        length = len(data.encode("utf-8"))
    except UnicodeError as exc:
        raise SaveFormatError("invalid Unicode text") from exc
    if length > max_bytes:
        raise SizeLimitError("input exceeds byte limit")
    return data.lstrip("\ufeff")


def parse_ini_kv(data, *, max_bytes=DEFAULT_MAX_BYTES, max_entries=MAX_ENTRIES):
    """GameMaker/Unreal scalar INI subset: case-sensitive, duplicate last wins.

    Root section is ''. No interpolation, implicit types, multiline values,
    inline comments, DEFAULT inheritance, or Unreal array operation evaluation.
    +Key/-Key/!Key are literal keys; quoted strings lose only their outer pair.
    """
    _limit(max_entries, MAX_ENTRIES)
    text = _text(data, max_bytes)
    if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        raise SaveFormatError("INI contains control characters")
    result, section, entries = {"": {}}, "", 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue
        entries += 1
        if entries > max_entries:
            raise SizeLimitError("INI exceeds entry limit")
        if line.startswith("["):
            if not line.endswith("]") or not line[1:-1].strip() or "[" in line[1:-1] or "]" in line[1:-1]:
                raise SaveFormatError("invalid INI section")
            section = line[1:-1].strip()
            result.setdefault(section, {})
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not key:
            raise SaveFormatError("invalid INI assignment")
        if value.startswith(('"', "'")):
            if len(value) < 2 or value[-1] != value[0]:
                raise SaveFormatError("unclosed INI quoted value")
            value = value[1:-1]
        result[section][key] = value
    return result


def parse_json_safe(data, *, max_bytes=DEFAULT_MAX_BYTES, max_depth=MAX_DEPTH, max_nodes=MAX_ENTRIES):
    """Unity JSON subset: BOM/null-padded, finite numbers, unique object keys."""
    _limit(max_depth, MAX_DEPTH)
    _limit(max_nodes, MAX_ENTRIES)
    text = _text(data, max_bytes).rstrip("\x00 \t\r\n")
    depth, quoted, escaped, tokens = 0, False, False, 0
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > max_depth:
                raise SaveFormatError("JSON exceeds nesting limit")
        elif char in "]}":
            depth -= 1
        if not quoted and char in ",:":
            tokens += 1
            if tokens > max_nodes * 2:
                raise SizeLimitError("JSON exceeds node limit")

    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise SaveFormatError("JSON has duplicate keys")
            out[key] = value
        return out

    def constant(_):
        raise SaveFormatError("JSON contains nonfinite number")

    try:
        result = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, RecursionError) as exc:
        raise SaveFormatError("invalid JSON save") from exc
    pending, count = [result], 0
    while pending:
        item = pending.pop()
        count += 1
        if count > max_nodes:
            raise SizeLimitError("JSON exceeds node limit")
        if isinstance(item, float) and not math.isfinite(item):
            raise SaveFormatError("JSON contains nonfinite number")
        if isinstance(item, dict):
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return result


def read_playerprefs_xml(path, *, max_bytes=DEFAULT_MAX_BYTES, max_entries=MAX_ENTRIES, string_encoding="text"):
    """Unity Linux XML prefs using pyexpat directly (no xml/etree dependency).

    string_encoding='base64' is explicit for Unity versions storing string prefs
    as base64. Per-pref encoding='text'/'base64' overrides it. Never guess from
    string content. DTDs, entities, nested elements and unknown types fail closed.
    Windows registry and Apple plist PlayerPrefs are separate formats.
    """
    _limit(max_entries, MAX_ENTRIES)
    if string_encoding not in ("text", "base64"):
        raise ValueError("invalid PlayerPrefs string encoding")
    raw = bounded_read_bytes(path, max_bytes=max_bytes)
    try:
        import pyexpat
    except ImportError as exc:
        raise ParserUnavailableError("stdlib pyexpat is unavailable") from exc
    parser = pyexpat.ParserCreate()
    result, stack, chunks = {}, [], []
    current = None

    def reject(*_):
        raise SaveFormatError("unsafe PlayerPrefs XML declaration")

    def start(tag, attrs):
        nonlocal current
        if not stack:
            if tag != "unity_prefs" or attrs:
                raise SaveFormatError("expected unity_prefs root")
        elif stack == ["unity_prefs"] and tag == "pref":
            if set(attrs) - {"name", "type", "encoding"} or not attrs.get("name") or attrs.get("type") not in ("string", "int", "float"):
                raise SaveFormatError("invalid PlayerPrefs entry")
            if attrs["name"] in result:
                raise SaveFormatError("duplicate PlayerPrefs name")
            if len(result) >= max_entries:
                raise SizeLimitError("PlayerPrefs exceeds entry limit")
            current = attrs
            chunks.clear()
        else:
            raise SaveFormatError("nested or unknown PlayerPrefs element")
        stack.append(tag)

    def text(value):
        if stack == ["unity_prefs", "pref"]:
            chunks.append(value)
        elif value.strip():
            raise SaveFormatError("unexpected PlayerPrefs text")

    def end(tag):
        if tag == "pref":
            value, kind = "".join(chunks), current["type"]
            try:
                if kind == "int":
                    value = int(value)
                    if not -(2**31) <= value < 2**31:
                        raise ValueError("int32 range")
                elif kind == "float":
                    value = float(value)
                    if not math.isfinite(value):
                        raise ValueError("nonfinite float")
                else:
                    encoding = current.get("encoding", string_encoding)
                    if encoding == "base64":
                        value = base64.b64decode(value.encode("ascii"), validate=True).decode("utf-8")
                    elif encoding != "text":
                        raise ValueError("unknown string encoding")
            except (ValueError, UnicodeError) as exc:
                raise SaveFormatError("invalid PlayerPrefs value") from exc
            result[current["name"]] = value
        stack.pop()

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = text
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(raw, True)
    except pyexpat.ExpatError as exc:
        raise SaveFormatError("malformed PlayerPrefs XML") from exc
    return result


def _no_sidecars(path):
    # immutable ignores journals. Refuse rather than silently report stale data.
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        if os.path.lexists(sidecar):
            raise SaveFormatError("SQLite save has live or recovery sidecars; retry after game exits")


def _sqlite_connect(path, max_steps):
    c = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=0, isolation_level=None)
    try:
        c.enable_load_extension(False)
        c.execute("PRAGMA query_only=ON")
        c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, DEFAULT_MAX_BYTES)
        c.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 65536)
        remaining = max_steps

        def progress():
            nonlocal remaining
            remaining -= 100
            return int(remaining < 0)

        c.set_progress_handler(progress, 100)
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}

        def authorize(action, arg1, arg2, db, source):
            if action not in allowed or (action == sqlite3.SQLITE_FUNCTION and str(arg2).lower() in {"load_extension", "readfile", "writefile"}):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        c.set_authorizer(authorize)
        c.execute("SELECT name FROM sqlite_schema LIMIT 1").fetchall()
        return c
    except BaseException:
        c.close()
        raise


@contextmanager
def open_sqlite_ro(path, *, max_bytes=DEFAULT_MAX_BYTES, max_steps=1_000_000):
    """Strict read-only immutable connection, closing deterministically on exit.

    Busy/locked opening falls back to a bounded owned temporary copy. Both URIs
    use mode=ro&immutable=1. A live WAL/journal is deliberately unsupported; a
    read-only immutable connection cannot promise the latest WAL transaction.
    This API expects a quiescent save. It is not an atomic live-game snapshot.
    """
    _limit(max_steps, 100_000_000)
    target = _checked_path(path)
    _no_sidecars(target)
    raw = bounded_read_bytes(target, max_bytes=max_bytes)
    if not raw.startswith(b"SQLite format 3\0") or len(raw) < 100:
        raise SaveFormatError("not a SQLite database")
    _no_sidecars(target)
    c, owned = None, None
    try:
        try:
            c = _sqlite_connect(target, max_steps)
        except sqlite3.OperationalError as exc:
            if not any(word in str(exc).lower() for word in ("locked", "busy")):
                raise
            _no_sidecars(target)
            owned = tempfile.TemporaryDirectory(prefix="save-snapshot-")
            snapshot = Path(owned.name) / "snapshot.db"
            snapshot.write_bytes(raw)
            c = _sqlite_connect(snapshot, max_steps)
        _no_sidecars(target)
        yield c
    finally:
        if c is not None:
            c.close()
        if owned is not None:
            owned.cleanup()


def _bridge(module, function, decoder):
    if decoder is not None:
        return decoder
    try:
        return getattr(importlib.import_module("ddsaves." + module), function)
    except (ImportError, AttributeError) as exc:
        raise ParserUnavailableError("project data-only decoder is unavailable") from exc


def _call_decoder(decoder, raw):
    try:
        return decoder(raw)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError, struct.error, RecursionError) as exc:
        raise SaveFormatError("project decoder rejected save") from exc


def read_gvas(path, *, max_bytes=DEFAULT_MAX_BYTES, decoder=None):
    """Bounded bytes -> existing gvas.read. No automatic decompression or guesses."""
    raw = bounded_read_bytes(path, max_bytes=max_bytes)
    if not raw.startswith(b"GVAS"):
        raise SaveFormatError("not a GVAS save")
    return _call_decoder(_bridge("gvas", "read", decoder), raw)


def read_nrbf(path, *, max_bytes=DEFAULT_MAX_BYTES, decoder=None):
    """AC Binary<Base64>[||<Base64>] -> existing _nrbf.decode, data only.

    One stream returns its decoded root; two return a tuple. Validate every
    stream before decoding any; never silently ignore a corrupt scene cache.
    Zero-filled MemoryStream capacity remains for the existing decoder to check.
    """
    raw = bounded_read_bytes(path, max_bytes=max_bytes)
    if not raw.startswith(b"Binary"):
        raise SaveFormatError("not an AC Binary save")
    parts = raw[6:].rstrip(b"\0\r\n ").split(b"||")
    if len(parts) not in (1, 2) or not all(parts):
        raise SaveFormatError("expected one or two AC streams")
    for part in parts:
        try:
            data = base64.b64decode(part, validate=True)
        except ValueError as exc:
            raise SaveFormatError("invalid AC base64") from exc
        if len(data) < 17 or data[0] != 0 or struct.unpack_from("<ii", data, 9) != (1, 0):
            raise SaveFormatError("invalid NRBF serialization header")
    decode = _bridge("_nrbf", "decode", decoder)
    roots = tuple(_call_decoder(decode, b"Binary" + part) for part in parts)
    return roots[0] if len(roots) == 1 else roots
