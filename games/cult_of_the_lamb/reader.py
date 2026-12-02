"""Cult of the Lamb (1313140): bounded, read-only metadata reader.

Format and field evidence: games/cult_of_the_lamb/proof.md. Only metadata is
needed at runtime; world decoding exists for independent local proof checks.
No personal strings, constant difficulty, dungeon flags or guessed totals escape.
"""
from __future__ import annotations

from collections import namedtuple
import json
import math
import os
from pathlib import Path
import re
import struct

from ddsaves._common import (
    _linked_path, empty, finish, lang, newest, proton_user, read_bytes, table,
)

APPID = 1313140
SUB = Path("AppData/LocalLow/Massive Monster/Cult Of The Lamb/saves")
MAX_BYTES = 64 * 1024 * 1024
MAX_METADATA_BYTES = 64 * 1024
MAX_ITEMS = 1_000_000
MAX_DEPTH = 64
_META = re.compile(r"meta_([0-9]{1,3})\.(mp|json)\Z")
_Ext = namedtuple("_Ext", "code data")
_FIELDS = {"day": (4, "Day"), "followers": (1, "FollowerCount"), "play_seconds": (6, "PlayTime")}
_HIDDEN = ["difficulty", "dungeon_completion", "game_beaten", "structure_count", "death_count",
           "winter_count", "percentage_completed", "dlc_percentage_completed", "coins", "devotion"]


def _mul(a, b):
    out = 0
    while b:
        if b & 1:
            out ^= a
        a = ((a << 1) ^ (0x11b if a & 128 else 0)) & 255
        b >>= 1
    return out


def _aes_tables():
    sbox = []
    for x in range(256):
        inv = 0 if x == 0 else 1
        if x:
            for _ in range(254):
                inv = _mul(inv, x)
        y = inv
        for shift in (1, 2, 3, 4):
            y ^= ((inv << shift) | (inv >> (8 - shift))) & 255
        sbox.append(y ^ 0x63)
    inverse = [0] * 256
    for x, y in enumerate(sbox):
        inverse[y] = x
    return tuple(sbox), tuple(inverse), tuple(tuple(_mul(x, n) for x in range(256)) for n in (9, 11, 13, 14))


_SBOX, _INV, (_M9, _M11, _M13, _M14) = _aes_tables()


def aes_cbc_decrypt(key, iv, data):
    """AES-128-CBC, without padding removal. Independently tested with NIST vectors."""
    if len(key) != 16 or len(iv) != 16 or not data or len(data) % 16 or len(data) > MAX_BYTES:
        raise ValueError("invalid AES frame")
    expanded = list(key)
    rcon = 1
    while len(expanded) < 176:
        t = expanded[-4:]
        if len(expanded) % 16 == 0:
            t = [_SBOX[t[1]] ^ rcon, _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
            rcon = _mul(rcon, 2)
        for v in t:
            expanded.append(expanded[-16] ^ v)
    keys = [expanded[i:i + 16] for i in range(0, 176, 16)]
    previous = iv
    out = bytearray()
    for pos in range(0, len(data), 16):
        block = data[pos:pos + 16]
        s = [a ^ b for a, b in zip(block, keys[10])]
        for round_index in range(9, -1, -1):
            s = [_INV[s[(4 * ((c - r) % 4)) + r]] ^ keys[round_index][4 * c + r]
                 for c in range(4) for r in range(4)]
            if round_index:
                for c in range(0, 16, 4):
                    a, b, d, e = s[c:c + 4]
                    s[c:c + 4] = (
                        _M14[a] ^ _M11[b] ^ _M13[d] ^ _M9[e],
                        _M9[a] ^ _M14[b] ^ _M11[d] ^ _M13[e],
                        _M13[a] ^ _M9[b] ^ _M14[d] ^ _M11[e],
                        _M11[a] ^ _M13[b] ^ _M9[d] ^ _M14[e],
                    )
        out.extend(a ^ b for a, b in zip(s, previous))
        previous = block
    return bytes(out)


class _MessagePack:
    """Data-only MessagePack; length, item, depth and complete-consumption bounds."""
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.items = 0

    def take(self, n):
        if n < 0 or n > len(self.data) - self.pos:
            raise ValueError("truncated MessagePack")
        start = self.pos
        self.pos += n
        return self.data[start:self.pos]

    def number(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def read(self, depth=0):
        self.items += 1
        if depth > MAX_DEPTH or self.items > MAX_ITEMS:
            raise ValueError("MessagePack complexity bound")
        tag = self.number(">B")
        if tag <= 0x7f:
            return tag
        if tag >= 0xe0:
            return tag - 256
        if tag == 0xc0:
            return None
        if tag in (0xc2, 0xc3):
            return tag == 0xc3
        nums = {0xca: ">f", 0xcb: ">d", 0xcc: ">B", 0xcd: ">H", 0xce: ">I", 0xcf: ">Q",
                0xd0: ">b", 0xd1: ">h", 0xd2: ">i", 0xd3: ">q"}
        if tag in nums:
            value = self.number(nums[tag])
            return value
        if 0xa0 <= tag <= 0xbf:
            return self.take(tag & 31).decode("utf-8")
        if tag in (0xc4, 0xc5, 0xc6, 0xd9, 0xda, 0xdb):
            formats = {0xc4: ">B", 0xc5: ">H", 0xc6: ">I", 0xd9: ">B", 0xda: ">H", 0xdb: ">I"}
            value = self.take(self.number(formats[tag]))
            return value.decode("utf-8") if tag >= 0xd9 else value
        if tag in (0xc7, 0xc8, 0xc9, 0xd4, 0xd5, 0xd6, 0xd7, 0xd8):
            n = 1 << (tag - 0xd4) if tag >= 0xd4 else self.number({0xc7: ">B", 0xc8: ">H", 0xc9: ">I"}[tag])
            code = self.number(">b")
            return _Ext(code, self.take(n))
        is_map = 0x80 <= tag <= 0x8f or tag in (0xde, 0xdf)
        if 0x90 <= tag <= 0x9f or 0x80 <= tag <= 0x8f:
            count = tag & 15
        elif tag in (0xdc, 0xdd, 0xde, 0xdf):
            count = self.number(">H" if tag in (0xdc, 0xde) else ">I")
        else:
            raise ValueError("unsupported MessagePack tag")
        needed = count * (2 if is_map else 1)
        if needed > MAX_ITEMS - self.items or needed > len(self.data) - self.pos:
            raise ValueError("MessagePack container bound")
        if not is_map:
            return [self.read(depth + 1) for _ in range(count)]
        result = {}
        for _ in range(count):
            key = self.read(depth + 1)
            if type(key) not in (str, int, bytes) or key in result:
                raise ValueError("invalid or duplicate MessagePack key")
            result[key] = self.read(depth + 1)
        return result


def _unpack(data):
    parser = _MessagePack(data)
    value = parser.read()
    if parser.pos != len(data):
        raise ValueError("trailing MessagePack bytes")
    return value


def lz4_block(data, expected):
    """Decode one raw LZ4 block, including overlapping matches, with an exact cap."""
    if type(expected) is not int or not 0 <= expected <= MAX_BYTES:
        raise ValueError("invalid LZ4 output size")
    pos = 0
    out = bytearray()

    def length(value):
        nonlocal pos
        if value == 15:
            while True:
                if pos >= len(data):
                    raise ValueError("truncated LZ4 length")
                n = data[pos]
                pos += 1
                value += n
                if value > expected:
                    raise ValueError("LZ4 expansion bound")
                if n != 255:
                    break
        return value

    while pos < len(data):
        token = data[pos]
        pos += 1
        n = length(token >> 4)
        if n > len(data) - pos or n > expected - len(out):
            raise ValueError("LZ4 literal bound")
        out.extend(data[pos:pos + n])
        pos += n
        if pos == len(data):
            break
        if pos + 2 > len(data):
            raise ValueError("truncated LZ4 offset")
        offset = data[pos] | data[pos + 1] << 8
        pos += 2
        n = length(token & 15) + 4
        if offset == 0 or offset > len(out) or n > expected - len(out):
            raise ValueError("LZ4 match bound")
        # Doubling chunks avoids a Python iteration for every expanded byte.
        while n:
            chunk = out[-offset:][:n]
            out.extend(chunk)
            n -= len(chunk)
    if len(out) != expected:
        raise ValueError("LZ4 size mismatch")
    return bytes(out)


def _json_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out


def _invalid_constant(value):
    raise ValueError("nonfinite JSON number")


def decode_payload(data, *, limit=MAX_BYTES):
    """Unwrap E + key + IV + CBC/PKCS7, then JSON or MessagePack/Lz4BlockArray."""
    if not data or len(data) > limit or limit > MAX_BYTES:
        raise ValueError("payload size bound")
    if data[0] == 69:
        if len(data) < 49 or (len(data) - 33) % 16:
            raise ValueError("truncated encrypted header")
        data = aes_cbc_decrypt(data[1:17], data[17:33], data[33:])
        n = data[-1]
        if not 1 <= n <= 16 or data[-n:] != bytes([n]) * n:
            raise ValueError("invalid PKCS7 padding")
        data = data[:-n]
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if data.lstrip().startswith((b"{", b"[")):
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_json_object, parse_constant=_invalid_constant)
    value = _unpack(data)
    if isinstance(value, list) and value and isinstance(value[0], _Ext) and value[0].code == 98:
        sizes = _MessagePack(value[0].data)
        lengths = [sizes.read() for _ in value[1:]]
        if sizes.pos != len(sizes.data) or any(type(n) is not int or n < 0 for n in lengths) or sum(lengths) > limit:
            raise ValueError("LZ4 block-array size bound")
        if any(not isinstance(block, bytes) for block in value[1:]):
            raise ValueError("invalid LZ4 block")
        clear = b"".join(lz4_block(block, size) for block, size in zip(value[1:], lengths))
        return _unpack(clear)
    return value


def _unsafe_path(path):
    """Reject symlinks and all reparse ancestors, including on Python 3.10/3.11."""
    p = Path(os.path.abspath(path))
    if _linked_path(p):
        return True
    for part in (p, *p.parents):
        try:
            if getattr(part.lstat(), "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _candidate_dirs():
    if os.environ.get("USERPROFILE"):
        yield Path(os.environ["USERPROFILE"]) / SUB
    yield from (user / SUB for user in proton_user(APPID))


def find(path_or_dir=None):
    if path_or_dir is not None:
        p = Path(os.path.abspath(path_or_dir))
        if _unsafe_path(p):
            return None
        if p.is_file():
            if p.name.startswith("slot_"):
                p = p.with_name("meta_" + p.name[5:])
            return p if _META.fullmatch(p.name) else None
        folders = (p, p / "saves")
    else:
        folders = _candidate_dirs()
    candidates = []
    for folder in folders:
        if _unsafe_path(folder) or not folder.is_dir():
            continue
        for count, p in enumerate(folder.iterdir()):
            if count >= 4096:
                raise ValueError("directory entry bound")
            match = _META.fullmatch(p.name)
            if match and not _unsafe_path(p) and p.is_file() and p.stat().st_size <= MAX_METADATA_BYTES:
                candidates.append(p)
            if len(candidates) > 1024:
                raise ValueError("too many metadata files")
    # The game reads .mp first, even when a legacy .json has a newer mtime.
    primary = {(p.parent, p.stem) for p in candidates if p.suffix == ".mp"}
    candidates = [p for p in candidates if p.suffix == ".mp" or (p.parent, p.stem) not in primary]
    # Slots >=10 are also used by SaveAndLoad's base-game backup system.
    active = [p for p in candidates if int(_META.fullmatch(p.name)[1]) < 10]
    return newest(active or (candidates if path_or_dir is not None else []))


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={})
    return out


def read(path_or_dir=None):
    try:
        path = find(path_or_dir)
        if path is None or _unsafe_path(path) or not path.is_file():
            return _empty("cult_of_the_lamb: metadata not found")
        if path.stat().st_size > MAX_METADATA_BYTES:
            return _empty("cult_of_the_lamb: metadata size bound")
        value = decode_payload(read_bytes(path), limit=MAX_METADATA_BYTES)
        if isinstance(value, list) and 7 <= len(value) <= 128:
            progress = {field: value[index] for field, (index, _) in _FIELDS.items()}
        elif isinstance(value, dict):
            progress = {field: value.get(name) for field, (_, name) in _FIELDS.items()}
        else:
            return _empty("cult_of_the_lamb: unexpected metadata schema")
        if any(type(progress[k]) is not int or not 0 <= progress[k] <= 1_000_000 for k in ("day", "followers")):
            return _empty("cult_of_the_lamb: invalid counters")
        seconds = progress["play_seconds"]
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 0 <= seconds <= 1_000_000_000:
            return _empty("cult_of_the_lamb: invalid playtime")
        source = table("cult_of_the_lamb")["labels"]
        language = lang()
        h, rest = divmod(int(seconds), 3600)
        m, s = divmod(rest, 60)
        values = (str(progress["day"]), str(progress["followers"]), f"{h}:{m:02}:{s:02}")
        facts = [{"id": key, "icon": key, "label": source[key][language], "value": val}
                 for key, val in zip(_FIELDS, values)]
        out = _empty("")
        out.update(progress=progress, facts=facts, proven=list(_FIELDS), unproven=list(_HIDDEN),
                   fact_sources={key: key for key in _FIELDS}, play_seconds=seconds,
                   nonmonotonic={"followers": "current living follower population; recruitment, death and departure change it"})
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError, struct.error):
        return _empty("cult_of_the_lamb: unreadable metadata")
