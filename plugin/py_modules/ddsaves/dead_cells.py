"""Bounded data-only Dead Cells legacy HXS reader; see games/dead_cells/proof.md."""
from __future__ import annotations
import os
from pathlib import Path
import re
import struct
import zlib
from ddsaves._common import LANGUAGES, empty, finish, game_dirs, labels, lang, newest, steam_userdata
from ddsaves._engines import bounded_read_bytes

APPID = 588650
MAX_COMPRESSED = 8 * 1024 * 1024
MAX_DECOMPRESSED = 16 * 1024 * 1024
MAX_ITEMS = 100_000
MAX_DEPTH = 48
_SLOT = re.compile(r"user_[0-9]+\.dat\Z")
_FIELDS = {"runs": "runs", "cells_earned": "cellsEarned", "gold_earned": "goldEarned"}


class HXS:
    """Restricted hxbit interpreter. References are dictionaries, never classes.

    Type tags are one-based PropTypeDesc constructor IDs. Cursor movements,
    nesting, strings, schema fields, references and total work have hard caps.
    Unknown constructs fail closed; no class resolution or game code execution.
    """
    def __init__(self, data):
        self.data, self.pos = data, 0
        self.schemas, self.refs = {}, {}
        self.budget = 250_000

    def take(self, size):
        if size < 0 or size > len(self.data) - self.pos:
            raise ValueError("truncated HXS")
        start = self.pos
        self.pos += size
        return self.data[start:self.pos]

    def byte(self):
        return self.take(1)[0]

    def integer(self):
        value = self.byte()
        return struct.unpack("<i", self.take(4))[0] if value == 128 else value

    def count(self, maximum=MAX_ITEMS):
        size = self.integer()
        if not 0 <= size <= maximum:
            raise ValueError("HXS collection bound")
        return size

    def string(self):
        size = self.count(65537)
        return None if size == 0 else self.take(size - 1).decode("utf-8")

    def guard(self, depth):
        self.budget -= 1
        if depth > MAX_DEPTH or self.budget < 0:
            raise ValueError("HXS complexity bound")

    def boolean(self):
        value = self.byte()
        if value not in (0, 1):
            raise ValueError("invalid boolean")
        return bool(value)

    def descriptor(self, depth=0):
        self.guard(depth)
        tag = self.byte()
        if tag in (1, 2, 3, 4, 5, 16):
            return (tag,)
        if tag in (6, 7):
            name = self.string()
            if not name:
                raise ValueError("missing type name")
            return tag, name
        if tag == 8:
            return tag, self.descriptor(depth + 1), self.descriptor(depth + 1)
        if tag in (9, 11, 12, 13, 17, 21):
            return tag, self.descriptor(depth + 1)
        raise ValueError("unsupported schema descriptor")

    def ref(self, name, depth):
        self.guard(depth)
        uid = self.integer()
        if not uid:
            return None
        if uid in self.refs:
            old_name, value = self.refs[uid]
            if old_name != name:
                raise ValueError("reference type mismatch")
            return value
        if len(self.refs) >= MAX_ITEMS:
            raise ValueError("object bound")
        final, fields = self.schemas[name]
        if not final:
            raise ValueError("polymorphic reference unsupported")
        value = {}
        self.refs[uid] = name, value
        for field, descriptor in fields:
            value[field] = self.value(descriptor, depth + 1)
        return value

    def value(self, descriptor, depth=0):
        self.guard(depth)
        tag = descriptor[0]
        if tag in (1, 17):
            return self.integer()
        if tag == 2:
            return struct.unpack("<f", self.take(4))[0]
        if tag == 3:
            return self.boolean()
        if tag in (4, 5):
            return self.string()
        if tag == 7 and descriptor[1] == "NpcId":
            return self.byte()  # observed parameterless enum constructor
        if tag == 6:
            return self.ref(descriptor[1], depth + 1)
        if tag in (9, 12):
            return [self.value(descriptor[1], depth + 1) for _ in range(max(0, self.count() - 1))]
        if tag == 8:
            # Pairs support all key types without hashing attacker objects.
            return [(self.value(descriptor[1], depth + 1), self.value(descriptor[2], depth + 1))
                    for _ in range(max(0, self.count() - 1))]
        if tag in (11, 21):
            return self.value(descriptor[1], depth + 1)
        if tag == 13:
            return self.value(descriptor[1], depth + 1) if self.boolean() else None
        if tag == 16:
            return struct.unpack("<q", self.take(8))[0]
        raise ValueError("unsupported HXS value")

    def user(self):
        if self.string() != "HXS" or self.byte() != 1:
            raise ValueError("unknown HXS version")
        classes, checksums = [], {}
        while True:
            name = self.string()
            if name is None:
                break
            if not name or name in classes or len(classes) >= 128:
                raise ValueError("class bound or duplicate")
            classes.append(name)
            self.take(2)  # BE class index, not a class to import
            checksums[name] = struct.unpack("<I", self.take(4))[0]
        size = self.count(1024 * 1024)
        end = self.pos + size
        if end > len(self.data):
            raise ValueError("schema exceeds input")
        for name in classes:
            if not self.integer():
                raise ValueError("null schema")
            schema_start = self.pos
            final = self.boolean()
            names = [self.string() for _ in range(max(0, self.count(257) - 1))]
            types = [self.descriptor() for _ in range(max(0, self.count(257) - 1))]
            if len(names) != len(types) or any(not n for n in names) or len(set(names)) != len(names):
                raise ValueError("invalid schema fields")
            if zlib.crc32(b"\0" + self.data[schema_start:self.pos]) != checksums[name]:
                raise ValueError("schema checksum mismatch")
            self.schemas[name] = final, list(zip(names, types))
        if self.pos != end or "User" not in self.schemas:
            raise ValueError("invalid schema boundary")
        root = self.ref("User", 0)
        if self.pos != len(self.data) or root is None:
            raise ValueError("invalid User boundary")
        return root


def _decode(raw):
    if len(raw) < 61 or raw[:5] != b"\xde\xad\xce\x11\x01":
        raise ValueError("unknown save header")
    # Observed envelope: 40 opaque digest bytes, build date, LE build number.
    # Never scan arbitrary input for a lucky zlib stream.
    if not re.fullmatch(rb"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw[45:55]):
        raise ValueError("unknown build header")
    compressed = raw[59:]
    if len(compressed) > MAX_COMPRESSED:
        raise ValueError("compressed bound")
    decoder = zlib.decompressobj()
    data = decoder.decompress(compressed, MAX_DECOMPRESSED + 1)
    if len(data) > MAX_DECOMPRESSED or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError("invalid bounded zlib stream")
    if len(data) < 8:
        raise ValueError("missing User segment")
    size = struct.unpack_from("<I", data)[0]
    if size < 8 or size > len(data) - 4:
        raise ValueError("invalid User segment size")
    # Validate the four length-prefixed envelope sections; only User is decoded.
    position = 0
    for _ in range(4):
        if position + 4 > len(data):
            raise ValueError("truncated section header")
        length = struct.unpack_from("<I", data, position)[0]
        position += 4 + length
        if position > len(data):
            raise ValueError("truncated section")
    if position != len(data):
        raise ValueError("unexpected envelope sections")
    return HXS(data[4:4 + size]).user()


def _unsafe(path):
    path = Path(path)
    if ".." in path.parts:
        return True
    path = Path(os.path.abspath(path))
    for part in (path, *path.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def find(path_or_dir=None):
    if path_or_dir is not None:
        path = Path(path_or_dir)
        if _unsafe(path):
            return None
        if path.is_file():
            return path if _SLOT.fullmatch(path.name) else None
        folders = [path, path / "save"]
    else:
        folders = [root / "save" for root in game_dirs("Dead Cells")]
        folders.extend(steam_userdata(APPID, "remote"))
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, path in enumerate(folder.iterdir()):
            if count >= 4096:
                raise ValueError("directory entry bound")
            if _SLOT.fullmatch(path.name) and not _unsafe(path) and path.is_file():
                candidates.append(path)
    return newest(candidates)


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("dead_cells: save not found")
        user = _decode(bounded_read_bytes(path, max_bytes=MAX_COMPRESSED + 59))
        stats = user["userStats"]
        progress = {key: stats[field] for key, field in _FIELDS.items()}
        if any(type(value) is not int or not 0 <= value <= 2**31 - 1 for value in progress.values()):
            raise ValueError("invalid counters")
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        names = labels()["labels"]
        facts = [{"id": key, "icon": key, "label": names[key][code], "value": str(value)}
                 for key, value in progress.items()]
        out = _empty("")
        out.update(progress=progress, facts=facts, proven=list(_FIELDS),
                   unproven=["boss_cells", "runs_completed", "biomes", "place"],
                   fact_sources={key: key for key in _FIELDS},
                   field_sources={key: "User.userStats." + field for key, field in _FIELDS.items()})
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, struct.error, zlib.error):
        return _empty("dead_cells: unreadable save")
