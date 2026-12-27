"""Read the open data of Ghost of Tsushima DIRECTOR'S CUT (Sucker Punch, PC).

    from sucker_punch import Game, Story, World, texts
    game = Game("…/Ghost of Tsushima DIRECTOR'S CUT")
    english = texts(game.read("lang_english_text.xpps"))
    story = Story(game.read("game.sprig.xpps"))
    world = World(game.read("tsu.xpps"))

For maintainers only: the plugin never opens a game's archives. An archive (DSAR 3.1) is a file cut into blocks packed
with LZ4; inside it lies a PSARC 1.4, a list of files found by the MD5 of their names. A package (.xpps) is one block
of memory: structures that point at each other by their place in it. Every name in it is written as a number, see
`name_hash`; the story file carries the names themselves too.
"""
from __future__ import annotations

import bisect
import hashlib
import math
import re
import struct
import sys
import zlib
from collections import namedtuple
from pathlib import Path

_MASK = (1 << 64) - 1


def name_hash(text, seed=0):
    """The number the game keeps instead of a name; capitals do not count. A longer name goes on from the number of its start."""
    for byte in text.lower().encode("utf-8"):
        seed = (seed * 101 + byte) & _MASK
    return seed


# ---------------------------------------------------------------- archives

def _lz4(data, size):
    try:
        import lz4.block
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin/py_modules"))
        from ddsaves._lz4 import unpack
        return unpack(data, size)
    return lz4.block.decompress(data, uncompressed_size=size)


class _Blocks:
    """The unpacked bytes of a DSAR file, read by place."""

    def __init__(self, path):
        self._file = open(path, "rb")
        try:
            head = self._file.read(32)
            if head[:8] != b"DSAR\x03\x00\x01\x00":
                raise ValueError(f"{path}: not a DSAR 3.1 archive")
            count = struct.unpack_from("<I", head, 8)[0]
            self._rows = list(struct.iter_unpack("<QQIIB7x", self._file.read(32 * count)))
            self._starts = [row[0] for row in self._rows]
            self._kept = {}
        except BaseException:
            self.close()
            raise

    def close(self):
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _block(self, index):
        if index not in self._kept:
            _, at, size, packed, method = self._rows[index]
            if method == 254:                                               # nothing but zeros up to the next file
                data = bytes(size)
            else:
                self._file.seek(at)
                data = self._file.read(packed)
                if method == 3:
                    data = _lz4(data, size)
                elif method:
                    raise ValueError(f"packing method {method}")
            if len(data) != size:
                raise ValueError("a block of another size")
            if len(self._kept) > 64:
                self._kept.clear()
            self._kept[index] = data
        return self._kept[index]

    def read(self, at, size):
        out = bytearray()
        index = bisect.bisect_right(self._starts, at) - 1
        while size > len(out) and index < len(self._rows):
            place = at + len(out) - self._starts[index]
            out += self._block(index)[place:place + size - len(out)]
            index += 1
        if len(out) != size:
            raise ValueError("the archive ends too early")
        return bytes(out)


class Archive:
    """The files of one .psarc: `names`, `find(pattern)` -> [name], `read(name)` -> bytes."""

    def __init__(self, path):
        self._blocks = _Blocks(path)
        try:
            head = struct.unpack(">4sHH4sIIIII", self._blocks.read(0, 32))
            if head[0] != b"PSAR":
                raise ValueError(f"{path}: no PSARC inside")
            table, size, count, self._size = head[4], head[5], head[6], head[7]
            raw = self._blocks.read(32, table - 32)
            width = 2 if self._size <= 1 << 16 else 3 if self._size <= 1 << 24 else 4
            self._rows, places = [], {}
            for index in range(count):
                row = raw[index * size:(index + 1) * size]
                places[row[:16]] = index
                self._rows.append((int.from_bytes(row[16:20], "big"), int.from_bytes(row[20:25], "big"),
                                   int.from_bytes(row[25:30], "big")))
            packed = raw[count * size:]
            self._packed = [int.from_bytes(packed[at:at + width], "big") for at in range(0, len(packed) - width + 1, width)]
            self._places = {}
            for name in re.split("[\n\0]", self._file(0).decode("utf-8")) if count else ():
                index = places.get(hashlib.md5(name.encode("utf-8")).digest())
                if name and index is not None:
                    self._places[name.lstrip("/")] = index
            self.names = list(self._places)
        except BaseException:
            self.close()
            raise

    def close(self):
        self._blocks.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def __contains__(self, name):
        return name in self._places

    def find(self, pattern):
        return [name for name in self.names if re.search(pattern, name)]

    def _file(self, index):
        block, size, at = self._rows[index]
        out = bytearray()
        while len(out) < size:
            want = min(self._size, size - len(out))
            taken = self._packed[block] or want                             # 0 stands for a whole block
            data = self._blocks.read(at, taken)
            out += data if taken == want else zlib.decompress(data)
            at += taken
            block += 1
        return bytes(out)

    def read(self, name):
        return self._file(self._places[name])


class Game:
    """The packages of an installed game: a package lies in the archive of its first letter."""

    def __init__(self, folder):
        self.folder = Path(folder) / "cache_pc/psarc"
        self._open = {}

    def close(self):
        for archive in self._open.values():
            archive.close()
        self._open.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def read(self, name):
        letter = name[0]
        if letter not in self._open:
            self._open[letter] = Archive(self.folder / f"gapack_misc_{letter}.psarc")
        return Package(self._open[letter].read(name))


# ---------------------------------------------------------------- packages

class Package:
    """The memory block of a .xpps file; every place is counted from its start."""

    def __init__(self, data):
        if data[:4] != b"KCAP":
            raise ValueError("not a package")
        start, self.size = struct.unpack_from("<II", data, 0x28)
        self.raw = bytes(data)
        self.data = self.raw[start:start + self.size]

    def sha256(self):
        return hashlib.sha256(self.raw).hexdigest()

    def u64(self, at):
        return struct.unpack_from("<Q", self.data, at)[0]

    def u32(self, at):
        return struct.unpack_from("<I", self.data, at)[0]

    def u16s(self, at, count):
        return struct.unpack_from(f"<{count}H", self.data, at)

    def floats(self, at, count):
        return struct.unpack_from(f"<{count}f", self.data, at)

    def points(self, value):
        """Whether a number can be the place of a structure."""
        return 0x10 <= value < self.size - 8 and value % 4 == 0

    def text(self, at):
        return self.data[at:self.data.index(b"\0", at)].decode("utf-8")

    def holders(self, value):
        """Every place where the number stands."""
        return [hit.start() for hit in re.finditer(re.escape(struct.pack("<Q", value)), self.data)
                if hit.start() % 4 == 0]


def texts(package):
    """{key: text} of a language file. The list is the one that lies right behind its own header."""
    data = package.data
    for at in range(0, package.size - 0x18, 8):
        first, count, after = struct.unpack_from("<QQQ", data, at)
        if first == at + 0x48 and count > 1 and after == first + 16 * count and after <= package.size:
            pairs = struct.iter_unpack("<QQ", data[first:after])
            return {key: package.text(place) for key, place in pairs}
    raise ValueError("no list of texts")


def plain(text):
    """A text without the signs for buttons and highlighted words, in one line."""
    return " ".join(re.sub("[\ue000-\uf8ff]", "", text).replace("\u200b", "").split())


# ---------------------------------------------------------------- the story

Step = namedtuple("Step", "index path mission parts")
Mission = namedtuple("Mission", "index path kind act title about steps")


class Story:
    """game.sprig.xpps: the tree of steps whose states a save keeps, with titles, objectives and conditions.

    `steps` and `missions` are lists; a path is a tuple of names, the outer group first.
    """

    _STEPS, _MISSIONS, _OBJECTIVES, _NAMES = 0x78, 0x88, 0x98, 0xD0
    _NONE = 0xFFFF

    def __init__(self, package):
        self.package = p = package
        root = p.u64(0x30)
        self.names = {}
        for at, _ in self._table(root + self._NAMES, 16):
            self.names[p.u64(at)] = p.text(p.u64(at + 8))
        self.missions, paths = [], []
        for at, index in self._table(root + self._MISSIONS, 8):
            at = p.u64(at)
            plain_group, own, parent, _ = p.u16s(at + 8, 4)
            assert own == index
            paths.append((self.names.get(p.u64(at)), parent))
            steps = p.u16s(at + 0x30, 3)
            more = (None, None, None, None)
            if not plain_group:
                more = (p.u32(at + 0x40), p.u32(at + 0x44), p.u64(at + 0x48), p.u64(at + 0x58))
            self.missions.append(Mission(index, self._path(paths, index), *more, range(steps[1], steps[2] + 1)))
        self.steps = []
        for at, index in self._table(root + self._STEPS, 8):
            at = p.u64(at)
            own, mission = p.u16s(at + 8, 2)
            assert own == index
            parts, count = p.u64(at + 0x38), p.u64(at + 0x40)
            path = self.missions[mission].path if mission != self._NONE else ()
            self.steps.append(Step(index, path + (self.names.get(p.u64(at)),), mission,
                                   [p.u64(parts + 8 * k) for k in range(count)]))
        self.by_path = {step.path: step for step in self.steps}
        self._objectives = {}
        for at, _ in self._table(root + self._OBJECTIVES, 0x18):
            first, last = p.u16s(at, 2)
            if first == last:
                place, count = p.u64(at + 8), p.u64(at + 16)
                self._objectives[first] = [p.u64(place + 0x28 * k) for k in range(count)]

    def _table(self, header, size):
        """(place, number) of every row of a table described by its place and length."""
        first, count = self.package.u64(header), self.package.u64(header + 8)
        return [(first + size * index, index) for index in range(count)]

    @staticmethod
    def _path(paths, index):
        out = []
        while index != Story._NONE:
            name, index = paths[index]
            out.append(name)
        return tuple(reversed(out))

    def objective(self, index):
        """The text keys shown while the step is running."""
        return self._objectives.get(index, [])

    def condition(self, step):
        """[(how many are needed, tree)] that finish a step; a tree is ("any"|"all", [tree…]), ("step", path, state)
        or (sign, number of a variable, value)."""
        p, out = self.package, []
        for at in step.parts:
            if p.u32(at) == 10 and p.points(p.u64(at + 16)):
                out.append((p.floats(at + 8, 1)[0], self._tree(p.u64(at + 16), 0)))
        return out

    def _tree(self, base, index):
        p = self.package
        sign, first, second = struct.unpack_from("<QQQ", p.data, base + 0x18 * index)
        if sign in (0, 1) and not second and first >> 32 == 0 and first & 0xFFFF <= first >> 16:
            return "any" if sign else "all", [self._tree(base, k) for k in range(first & 0xFFFF, first >> 16)]
        if sign & 0xFFFFFFFF == 0x4000E:
            path = tuple(self.names.get(p.u64(first + 8 + 8 * k)) for k in range(p.u64(first)))
            return "step", path, second
        return {2: "==", 3: ">="}.get(sign, sign), first, second

    def adding(self):
        """{number of a variable: [step that adds to it]}"""
        p, out = self.package, {}
        for step in self.steps:
            for at in step.parts:
                if p.u32(at) == 9 and p.u32(at + 4) == 1:
                    out.setdefault(p.u64(at + 8), []).append(step)
        return out


# ---------------------------------------------------------------- the world

Placed = namedtuple("Placed", "index parts scale turn at volume")
Outline = namedtuple("Outline", "rings low high")


class World:
    """tsu.xpps: what stands on the map. `kinds` is a list of {number: Placed}, one for every kind of object."""

    _TEXT, _LISTS = 0x30010014, (0x20B10014, 0xB0000014)
    # -1, number, parts, parent, scale, turn (a unit quaternion), place, 1.0, volume
    _PLACED = re.compile(rb"(?s)(?=\xff{4}(....)(.{8}).{8}....(?:.{12})(.{12})\0{4}(.{16})(.{12})\0\0\x80\x3f(.{8}))")

    def __init__(self, package):
        self.package = p = package
        kinds = {}
        for hit in self._PLACED.finditer(p.data):
            at = hit.start() - 8
            if at < 0 or at % 8 or not p.points(p.u64(at)):
                continue
            turn = struct.unpack("<4f", hit[4])
            if abs(sum(value * value for value in turn) - 1) > 0.02:
                continue
            number = struct.unpack("<I", hit[1])[0]
            kinds.setdefault(p.u64(at), {})[number] = Placed(
                number, struct.unpack("<Q", hit[2])[0], struct.unpack("<3f", hit[3]), turn,
                struct.unpack("<3f", hit[5]), struct.unpack("<Q", hit[6])[0])
        self.kinds = sorted(kinds.values(), key=len, reverse=True)
        self._read_parts()

    def _read_parts(self):
        """The table of all parts: (kind of the object, kind of the part, place)."""
        p = self.package
        anchor = name_hash("prefecture")

        def row(at):
            return at >= 0 and at + 0x18 <= p.size and p.u64(at) >= p.size and p.u64(at + 8) and p.points(p.u64(at + 16))

        first = next(at - 8 for at in p.holders(anchor) if row(at - 8))
        while row(first - 0x18):
            first -= 0x18
        rows, at = [], first
        while row(at):
            rows.append((p.u64(at), p.u64(at + 8), p.u64(at + 16)))
            at += 0x18
        self.part_kinds = {place: (owner, kind) for owner, kind, place in rows}
        self._part_places = sorted(self.part_kinds)
        starts = {self._start(item) for kind in self.kinds for item in kind.values()}
        self._starts = sorted(starts - {None})

    def _start(self, item):
        p, place = self.package, item.parts
        if p.points(place) and p.points(p.u64(place + 8)):
            place = p.u64(p.u64(place + 8))
            return place if place in self.part_kinds else None
        return None

    def _value(self, at):
        """("text", key), ("names", [number…]) or ("other", number) of one part."""
        p = self.package
        kind, value = p.u32(at), p.u64((at + 0x34 + 7) & ~7)
        if kind == self._TEXT:
            return "text", value
        if kind in self._LISTS and p.points(value):
            row = struct.unpack_from("<3Q", p.data, value)
            place, count = row[:2] if p.points(row[0]) and row[1] < 16 else row[1:]
            if p.points(place) and count < 16:
                return "names", [p.u64(place + 8 * k) for k in range(count)]
        return "other", kind

    def parts(self, item):
        """The parts of a placed object, in the order of the file."""
        start = self._start(item)
        if start is None:
            return []
        after = bisect.bisect_right(self._starts, start)
        stop = self._starts[after] if after < len(self._starts) else start + 1024
        first = bisect.bisect_left(self._part_places, start)
        last = bisect.bisect_left(self._part_places, stop)
        return [self._value(place) for place in self._part_places[first:last]]

    # -------------------------------------------- volumes

    def _corners(self, at):
        """[(normal, [corner…])] of every flat face of a volume."""
        p = self.package
        corners, edges, planes, faces = p.u16s(at + 0x10, 4)
        corner_at, edge_at, plane_at, face_at = struct.unpack_from("<4Q", p.data, at + 0x18)
        points = [p.floats(corner_at + 12 * k, 3) for k in range(corners)]
        firsts = [p.u16s(face_at + 6 * k, 1)[0] for k in range(faces)] + [edges]
        out = []
        for face in range(faces):
            loop = [p.u16s(edge_at + 4 * k, 1)[0] for k in range(firsts[face], firsts[face + 1])]
            out.append((p.floats(plane_at + 16 * face, 3), [points[k] for k in loop[:-1]]))
        return out

    def outline(self, item):
        """What a placed volume covers, seen from above."""
        p = self.package
        if not p.points(item.volume):
            return None
        if not p.u16s(item.volume + 0x10, 1)[0]:                            # a ball stretched by the scale
            radius = p.floats(item.volume + 12, 1)[0]
            ring = [_moved(item, (radius * math.cos(math.tau * k / 16), radius * math.sin(math.tau * k / 16), 0))
                    for k in range(16)]
            depth = radius * item.scale[2]
            return Outline([[point[:2] for point in ring]], item.at[2] - depth, item.at[2] + depth)
        faces = [(_turned(item.turn, normal), [_moved(item, point) for point in loop])
                 for normal, loop in self._corners(item.volume)]
        return _seen(faces) if faces else None

    def prefectures(self):
        """[(number of the name, Outline)]: the counties the map is divided into; their corners need no moving."""
        p = self.package
        owner = next(kind[0] for kind in self.part_kinds.values() if kind[1] == name_hash("prefecture"))
        out = []
        for number, place in enumerate(self._part_places):
            kind, value = self._value(place)
            if self.part_kinds[place][0] != owner or kind != "names" or not value:
                continue
            for first in reversed(self._part_places[max(0, number - 6):number]):
                # the list of parts of a county stands right in front of its volume
                fronts = [front for holder in p.holders(first) for front in p.holders(holder)]
                volume = next((front + 8 for front in fronts if p.u16s(front + 0x18, 1)[0] >= 6), None)
                if volume:
                    out.append((value[0], _seen(self._corners(volume))))
                    break
        return out


def _turned(turn, point):
    x, y, z, w = turn
    px, py, pz = point
    tx, ty, tz = 2 * (y * pz - z * py), 2 * (z * px - x * pz), 2 * (x * py - y * px)
    return px + w * tx + y * tz - z * ty, py + w * ty + z * tx - x * tz, pz + w * tz + x * ty - y * tx


def _moved(item, point):
    turned = _turned(item.turn, [value * scale for value, scale in zip(point, item.scale)])
    return tuple(value + start for value, start in zip(turned, item.at))


def _seen(faces):
    """The faces that look up, flattened."""
    rings = [[point[:2] for point in loop] for normal, loop in faces if normal[2] > 0.5]
    heights = [point[2] for _, loop in faces for point in loop]
    return Outline(rings, min(heights), max(heights))


def inside(rings, x, y):
    """Whether a point lies in one of the rings."""
    for ring in rings:
        odd = False
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                odd = not odd
        if odd:
            return True
    return False
