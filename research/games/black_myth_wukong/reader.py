"""Wukong protobuf envelope only; opaque gameplay bytes are never transformed.

decode_wire/decode_archive raise ValueError for malformed buffers; read fails closed.
No semantic fields are proven. See proof.md for measured source offsets.
"""
from __future__ import annotations

from collections import Counter
import math
import os
from pathlib import Path
import re
import stat
import tempfile

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 2358720
MAX_BYTES = 64 * 1024 * 1024
MAX_FIELDS = 100_000
ARCHIVE = re.compile(r"ArchiveSaveFile\.([1-9][0-9]{0,3})\.sav\Z")


def linked(path):
    """Reject all links/reparse points, including ancestors, before resolving."""
    raw = Path(path)
    if ".." in raw.parts:
        raise ValueError("parent traversal")
    p = Path(os.path.abspath(raw))
    for part in (p, *p.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse_link(info):
            return True
    return False


def load(path):
    """Copy a regular bounded save before parsing; sources are never written."""
    p = Path(path)
    if linked(p):
        raise ValueError("linked path")
    info = p.stat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
        raise ValueError("nonregular, empty or oversized file")
    with tempfile.TemporaryDirectory(prefix="continue-wukong-") as temporary:
        snapshot = Path(temporary) / "snapshot.bin"
        if linked(p):
            raise ValueError("linked path")
        with p.open("rb") as stream, snapshot.open("xb") as output:
            opened = os.fstat(stream.fileno())
            if (not stat.S_ISREG(opened.st_mode) or opened.st_size != info.st_size
                    or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)):
                raise ValueError("source changed before copy")
            remaining = info.st_size
            while remaining:
                block = stream.read(min(1024 * 1024, remaining))
                if not block:
                    raise ValueError("truncated copy")
                remaining -= len(block)
                output.write(block)
            after = os.fstat(stream.fileno())
            if (after.st_size != opened.st_size
                    or after.st_mtime_ns != info.st_mtime_ns):
                raise ValueError("source changed during copy")
        with snapshot.open("rb") as stream:
            return stream.read(MAX_BYTES)


def _varint(data, offset):
    value = 0
    for index in range(10):
        if offset >= len(data):
            raise ValueError("truncated varint")
        byte = data[offset]
        offset += 1
        if index == 9 and byte > 1:
            raise ValueError("uint64 overflow")
        value |= (byte & 127) << (index * 7)
        if byte < 128:
            if index and byte == 0:
                raise ValueError("noncanonical varint")
            return value, offset
    raise ValueError("unterminated varint")


def decode_wire(data):
    """Return (field, wire_type, value); never guess length-delimited types.

    Bytes remain memoryviews. Groups are rejected, not recursively interpreted.
    Unknown fields and repeated records are retained. No object deserialization.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)) or len(data) > MAX_BYTES:
        raise ValueError("invalid protobuf buffer")
    data = memoryview(data)
    offset, rows = 0, []
    while offset < len(data):
        if len(rows) >= MAX_FIELDS:
            raise ValueError("protobuf field limit")
        tag, offset = _varint(data, offset)
        field, wire = tag >> 3, tag & 7
        if not 0 < field < 2**29 or wire not in (0, 1, 2, 5):
            raise ValueError("invalid tag or unsupported protobuf group")
        if wire == 0:
            value, offset = _varint(data, offset)
        else:
            if wire == 2:
                size, offset = _varint(data, offset)
            else:
                size = 8 if wire == 1 else 4
            if size > len(data) - offset:
                raise ValueError("truncated protobuf value")
            value = data[offset:offset + size]
            offset += size
        rows.append((field, wire, value))
    return rows


def _unique(rows):
    result = {}
    for field, wire, value in rows:
        if field in result:
            raise ValueError("duplicate envelope field")
        result[field] = (wire, value)
    return result


def entropy(data):
    sample = data[:204800]
    count = len(sample)
    return -sum(n / count * math.log2(n / count) for n in Counter(sample).values()) if count else 0.0


def decode_archive(data):
    """Decode observed envelope with identifier fields redacted.

    Numeric keys deliberately retain field numbers: semantics and monotonicity
    are unverified. Opaque is not a claim of encryption. No XOR or decryption.
    """
    outer = _unique(decode_wire(data))
    if set(outer) != {1, 2} or any(wire != 2 for wire, _ in outer.values()):
        raise ValueError("not the observed archive envelope")
    header, payload = outer[1][1], outer[2][1]
    fields = _unique(decode_wire(header))
    lengths = {1: 32, 9: 36, 12: 17, 13: 36}
    numbers = (4, 5, 6, 7, 8, 10, 11)
    if set(fields) != set(lengths) | set(numbers) or not payload:
        raise ValueError("unsupported archive header")
    for field, size in lengths.items():
        wire, value = fields[field]
        if wire != 2 or len(value) != size:
            raise ValueError("invalid header identifier shape")
    if any(fields[field][0] != 0 for field in numbers):
        raise ValueError("invalid numeric header wire type")
    progress = {f"header_field_{field}": fields[field][1] for field in numbers}
    progress.update(header_bytes=len(header), payload_bytes=len(payload),
                    payload_entropy=round(entropy(payload), 6))
    return progress


def _children(folder):
    try:
        if linked(folder) or not folder.is_dir():
            return []
        out = []
        with os.scandir(folder) as entries:
            for index, entry in enumerate(entries):
                if index >= 4096:
                    return []
                out.append(Path(entry.path))
        return out
    except (OSError, ValueError):
        return []


def _archives(folder):
    out = []
    for child in _children(folder):
        if ARCHIVE.fullmatch(child.name):
            out.append(child)
        elif child.name.isdecimal():
            out.extend(p for p in _children(child) if ARCHIVE.fullmatch(p.name))
    return out


def game_dirs(name):
    try:
        from ddsaves._common import game_dirs as find
        return find(name)
    except ImportError:
        return []


def proton_user(appid):
    try:
        from ddsaves._common import proton_user as find
        return find(appid)
    except ImportError:
        return []


def candidates():
    """Installed SaveGames path; LocalAppData/Proton fallbacks are unverified."""
    folders = []
    override = os.environ.get("CONTINUE_WUKONG_SAVES")
    if override:
        folders.append(Path(override))
    folders.extend(p / "b1/Saved/SaveGames" for p in game_dirs("BlackMythWukong"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        folders.append(Path(local) / "b1/Saved/SaveGames")
    folders.extend(p / "AppData/Local/b1/Saved/SaveGames" for p in proton_user(APPID))
    out = []
    for folder in folders:
        out.extend(_archives(folder))
    return out


def read(path_or_dir=None):
    card = {"place": None, "chapter": None, "objective": None, "progress": {},
            "facts": [], "proven": [], "unproven": [], "fact_sources": {}}
    try:
        if path_or_dir is None:
            paths = candidates()
        else:
            p = Path(path_or_dir)
            paths = _archives(p) if p.is_dir() else [p]
        eligible = []
        for p in paths:
            try:
                if not linked(p) and stat.S_ISREG(p.stat().st_mode) and p.stat().st_size <= MAX_BYTES:
                    eligible.append((p.stat().st_mtime_ns, str(p), p))
            except (OSError, ValueError):
                continue
        for _, _, p in sorted(eligible, reverse=True):
            try:
                card["progress"] = decode_archive(load(p))
                card["unproven"] = sorted(card["progress"])
                break
            except (OSError, ValueError, TypeError, OverflowError):
                continue
    except (OSError, ValueError, TypeError, OverflowError):
        pass
    return card
