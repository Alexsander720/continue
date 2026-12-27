"""Read the open data of a game made with the Alchemy engine (Crash Bandicoot N. Sane Trilogy).

    from alchemy import Archive, Objects
    pack = Archive("…/archives/chunkInfos.pak")
    level = Objects(pack.read(pack.find(r"l302_underpressure_zoneinfo\\.igz")[0]))

For maintainers only: the plugin never opens a game's archives. An archive (IGA, version 11) is a list of files cut
into blocks of 32 KB, each packed with LZMA, deflate or left as it is. An object file (IGZ, version 10) is a table of
words, types and links followed by the objects themselves; a language file (.lng) is an object file too.
"""
from __future__ import annotations

import bisect
import hashlib
import lzma
import re
import struct
import zlib

BLOCK = 0x8000
_ARCHIVE, _OBJECTS = 0x1A414749, 0x49475A01
_NOWHERE = 0xFFFFFFFF


class Archive:
    """The files of one .pak: `names`, `find(pattern)` -> [name], `read(name)` -> bytes."""

    def __init__(self, path):
        self.path = path
        self._file = open(path, "rb")
        try:
            head = struct.unpack("<10I", self._file.read(40))
            names_at, names_size, _ = struct.unpack("<QII", self._file.read(16))
            if head[0] != _ARCHIVE or head[1] != 11:
                raise ValueError(f"{path}: not an archive of version 11")
            count, self._sector, large, medium, small = head[3], head[4], head[7], head[8], head[9]
            self._file.seek(56 + 4 * count)                                     # the hashes of the names are not needed
            rows = [struct.unpack("<IIII", self._file.read(16)) for _ in range(count)]
            self._large = struct.unpack(f"<{large}I", self._file.read(4 * large))
            self._medium = struct.unpack(f"<{medium}H", self._file.read(2 * medium))
            self._small = self._file.read(small)
            self._file.seek(names_at)
            raw = self._file.read(names_size)
            self._rows = {}
            for start, row in zip(struct.unpack_from(f"<{count}I", raw, 0), rows):
                full = raw.index(b"\0", start) + 1                              # the builder's own path comes first
                self._rows[raw[full:raw.index(b"\0", full)].decode("utf-8")] = row
            self.names = list(self._rows)
        except BaseException:
            self.close()
            raise

    def close(self):
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def __contains__(self, name):
        return name in self._rows

    def find(self, pattern):
        return [name for name in self.names if re.search(pattern, name, re.I)]

    def sha256(self):
        self._file.seek(0)
        return hashlib.file_digest(self._file, "sha256").hexdigest()

    def _block(self, size, index):
        """Where block `index` starts, in sectors, and whether it is packed. Big files have wider numbers."""
        if size <= 0x7F * self._sector:
            word, bits = self._small[index], 7
        elif size <= 0x7FFF * self._sector:
            word, bits = self._medium[index], 15
        else:
            word, bits = self._large[index], 31
        return word & ((1 << bits) - 1), word >> bits

    def read(self, name):
        offset, _, size, blocks = self._rows[name]
        if blocks == _NOWHERE:
            self._file.seek(offset)
            return self._file.read(size)
        kind, first = blocks >> 28, blocks & 0xFFFFFFF
        out = bytearray()
        for index in range((size + BLOCK - 1) // BLOCK):
            sector, packed = self._block(size, first + index)
            self._file.seek(offset + sector * self._sector)
            left = min(BLOCK, size - len(out))
            if not packed:
                out += self._file.read(left)
                continue
            length = struct.unpack("<H", self._file.read(2))[0]
            if kind == 1:
                out += zlib.decompress(self._file.read(length), -15)
            elif kind == 2:
                flags, dictionary = struct.unpack("<BI", self._file.read(5))
                options = {"id": lzma.FILTER_LZMA1, "dict_size": max(dictionary, 4096),
                           "lc": flags % 9, "lp": flags // 9 % 5, "pb": flags // 45}
                out += lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[options]).decompress(self._file.read(length), left)
            else:
                raise ValueError(f"{name}: unknown packing {kind}")
        return bytes(out)


class Objects:
    """One object file.

    `kind` {offset: type}, `named` {name: offset}, `size(offset)`; `word`, `link`, `other` read a field:
    a text, the offset of another object, or the (name, file) of an object outside.
    """

    def __init__(self, data):
        self.data = data
        magic, version, _, _, tables = struct.unpack_from("<5I", data, 0)
        if magic != _OBJECTS or version != 10:
            raise ValueError("not an object file of version 10")
        self._parts, at = [], 0x14
        while (part := struct.unpack_from("<4I", data, at))[1]:
            self._parts.append(part[1:3])
            at += 16
        self._tables, at = {}, self._parts[0][0]
        for _ in range(tables):
            count, size, start = struct.unpack_from("<III", data, at + 4)
            self._tables[data[at:at + 4]] = (count, data[at + start:at + size])
            at += size
        self.words = self._words(b"TSTR")
        types = self._words(b"TMET")
        self.kind = {offset: types[self.number(offset)] for offset in self._places(b"RVTB")}
        self._order = sorted(self.kind)
        self._texts, self._links = set(self._places(b"RSTT")), set(self._places(b"ROFS"))
        self._handles, self._outside = set(self._places(b"RHND")), set(self._places(b"RNEX"))
        count, raw = self._tables.get(b"EXNM", (0, b""))
        pairs = [struct.unpack_from("<II", raw, 8 * i) for i in range(count)]
        self._other = {flag: [(self.words[a], self.words[b & 0x7FFFFFFF]) for a, b in pairs if b >> 31 == flag]
                       for flag in (0, 1)}
        self.named = {}
        if b"ONAM" in self._tables:
            names = struct.unpack_from("<I", self._tables[b"ONAM"][1])[0]
            rows, objects = self.number(names + 32), self.number(32)
            for i in range(min(self.number(names + 16), self.number(16))):
                self.named[self.words[self.number(rows + 16 * i)]] = self.number(objects + 8 * i)

    def _words(self, table):
        count, raw = self._tables.get(table, (0, b""))
        out, at = [], 0
        for _ in range(count):
            end = raw.index(b"\0", at)
            out.append(raw[at:end].decode("utf-8", "replace"))
            at = end + 1 + (end + 1 & 1)
        return out

    def _places(self, table):
        """Offsets are stored as differences, three bits at a time, the fourth bit says "more follows"."""
        count, raw = self._tables.get(table, (0, b""))
        out, at, place = [], 0, 0
        for _ in range(count):
            value = shift = 0
            while True:
                bits = raw[at >> 1] >> 4 * (at & 1) & 15
                at += 1
                value |= (bits & 7) << shift
                shift += 3
                if not bits & 8:
                    break
            place += value * 4
            out.append(place)
        return out

    def _file(self, offset):
        return self._parts[(offset >> 27) + 1][0] + (offset & 0x7FFFFFF)

    def number(self, offset):
        return struct.unpack_from("<I", self.data, self._file(offset))[0]

    def real(self, offset):
        return struct.unpack_from("<f", self.data, self._file(offset))[0]

    def size(self, offset):
        after = bisect.bisect_right(self._order, offset)
        return (self._order[after] if after < len(self._order) else self._parts[1][1]) - offset

    def word(self, offset):
        return self.words[self.number(offset)] if offset in self._texts else None

    def link(self, offset):
        return self.number(offset) if offset in self._links else None

    def other(self, offset):
        value = self.number(offset)
        if offset in self._handles and value >> 31:
            return self._other[1][value & 0x3FFFFFFF]
        return self._other[0][value & 0x3FFFFFFF] if offset in self._outside else None

    def others(self, offset):
        """Every object outside that an object names in its own fields."""
        return [found for at in range(offset, offset + self.size(offset), 4) if (found := self.other(at))]

    def of(self, kind):
        return [offset for offset in self._order if self.kind[offset] == kind]

    def texts(self):
        """A language file: [(object, field, text)]."""
        out = []
        for offset in self.of("igLocalizedStringData"):
            owner, field = self.other(offset + 24), self.other(offset + 32)
            out.append((owner and owner[0], field and field[0], self.word(offset + 16)))
        return out
