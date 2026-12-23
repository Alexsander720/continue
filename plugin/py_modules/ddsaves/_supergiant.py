"""Saves of Hades and Hades II: the SGB1 header, then the whole state of the game as a Lua table.

    header   "SGB1", checksum, version, time, the region, the counters of the profile menu, equipped things, the room
    state    one LZ4 block; inside it a table in the luabins format (a count of values, then typed values)

Nothing here is encrypted. The size of the file, the size of the unpacked state, the nesting and the number of values
are bounded, and only the asked parts of the table are kept in memory.
"""
from __future__ import annotations

import struct

from ddsaves._engines import SaveFormatError, bounded_read_bytes

MAX_FILE = 32 * 1024 * 1024
MAX_STATE = 64 * 1024 * 1024
MAX_VALUES = 3_000_000
MAX_DEPTH = 64
MAX_KEYS = 512


def unpack_lz4(block: bytes, limit: int = MAX_STATE) -> bytes:
    """One raw LZ4 block, the way the games write it (no frame, no size in front)."""
    out = bytearray()
    at, end = 0, len(block)
    try:
        while at < end:
            token = block[at]
            at += 1
            count = token >> 4
            if count == 15:
                while True:
                    more = block[at]
                    at += 1
                    count += more
                    if more != 255:
                        break
            if at + count > end:
                raise SaveFormatError("LZ4: literals run past the end")
            out += block[at:at + count]
            at += count
            if at == end:   # the last sequence has only literals
                break
            distance = block[at] | block[at + 1] << 8
            at += 2
            count = (token & 15) + 4
            if count == 19:
                while True:
                    more = block[at]
                    at += 1
                    count += more
                    if more != 255:
                        break
            start = len(out) - distance
            if distance == 0 or start < 0:
                raise SaveFormatError("LZ4: a copy from before the start")
            if len(out) + count > limit:
                raise SaveFormatError("LZ4: unpacked size bound")
            if distance >= count:
                out += out[start:start + count]
            else:
                piece = bytes(out[start:])
                out += (piece * (count // distance + 1))[:count]
    except IndexError as error:
        raise SaveFormatError("LZ4: truncated block") from error
    return bytes(out)


class _Lua:
    """A reader of luabins: "-" nil, "0" and "1" booleans, "N" a double, "S" a string, "T" a table."""

    def __init__(self, data: bytes):
        self.data, self.at, self.values = data, 0, 0

    def _take(self, layout: str):
        value = struct.unpack_from(layout, self.data, self.at)[0]
        self.at += struct.calcsize(layout)
        return value

    def value(self, depth: int = 0, wanted=None):
        self.values += 1
        if self.values > MAX_VALUES or depth > MAX_DEPTH:
            raise SaveFormatError("Lua: too many values or too deep")
        kind = self._take("<B")
        if kind == 0x53:
            size = self._take("<I")
            text = self.data[self.at:self.at + size]
            if len(text) != size:
                raise SaveFormatError("Lua: truncated string")
            self.at += size
            return text.decode("utf-8", "replace")
        if kind == 0x4E:
            number = self._take("<d")
            return int(number) if number.is_integer() else number
        if kind == 0x54:
            count = self._take("<I") + self._take("<I")
            table = {}
            for _ in range(count):
                key = self.value(depth + 1)
                item = self.value(depth + 1)
                if wanted is None or key in wanted:
                    table[key] = item
            return table
        if kind in (0x30, 0x31):
            return kind == 0x31
        if kind == 0x2D:
            return None
        raise SaveFormatError("Lua: unknown type of a value")


def read_lua(data: bytes, wanted) -> dict:
    """The one table of the state, with only the `wanted` keys of its first level."""
    lua = _Lua(data)
    try:
        if lua._take("<B") != 1:
            raise SaveFormatError("Lua: one table expected")
        table = lua.value(0, frozenset(wanted))
    except (struct.error, OverflowError, ValueError) as error:
        raise SaveFormatError("Lua: truncated or broken table") from error
    if not isinstance(table, dict) or lua.at != len(data):
        raise SaveFormatError("Lua: one whole table expected")
    return table


def header(raw: bytes, version: int, counters: int) -> dict:
    """The start of the file: {"location", "counters": (...), "equipped": [...], "room", "state": (offset, size)}.

    `counters` is how many whole numbers this version keeps between the region and the two flags of the mode.
    """
    def take(layout):
        nonlocal at
        value = struct.unpack_from(layout, raw, at)
        at += struct.calcsize(layout)
        return value

    def text():
        nonlocal at
        size = take("<I")[0]
        value = raw[at:at + size]
        if size > 256 or len(value) != size:
            raise SaveFormatError("SGB1: string bound")
        at += size
        return value.decode("utf-8")

    at = 20
    try:
        if raw[:4] != b"SGB1" or struct.unpack_from("<I", raw, 8)[0] != version:
            raise SaveFormatError("SGB1: unknown version")
        location = text()
        numbers = take(f"<{counters}I")
        if any(flag not in (0, 1) for flag in take("<BB")):
            raise SaveFormatError("SGB1: flags of the mode")
        count = take("<I")[0]
        if not location or count > MAX_KEYS:
            raise SaveFormatError("SGB1: empty region or too many keys")
        equipped = [text() for _ in range(count)]
        room = text()
        text()   # the room to load next
        size = take("<I")[0]
    except (struct.error, UnicodeError) as error:
        raise SaveFormatError("SGB1: truncated header") from error
    return {"location": location, "counters": numbers, "equipped": equipped, "room": room, "state": (at, size)}


def load(path, version: int, counters: int, wanted) -> dict:
    """The header and the asked parts of the state. When a new version of the game writes the state in another way,
    "state" is empty and the card still has what the header says."""
    raw = bounded_read_bytes(path, max_bytes=MAX_FILE)
    head = header(raw, version, counters)
    at, size = head["state"]
    head["state"] = {}
    if size and at + size == len(raw):
        try:
            head["state"] = read_lua(unpack_lz4(raw[at:]), wanted)
        except SaveFormatError:
            pass
    return head
