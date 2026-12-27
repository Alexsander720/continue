"""Read the open data of an Unreal Engine game: containers, tables, enumerations and texts.

    from unreal_io import Files, Pak, texts
    files = Files("…/Expedition 33/Sandfall/Content/Paks/pakchunk0-Windows.utoc")
    rows = files.table("Sandfall/Content/Gameplay/LevelData/DT_LevelData.uasset")
    english = texts(Pak("…/pakchunk0-Windows.pak").read("Sandfall/Content/Localization/Game/en/Game.locres"))

For maintainers only: the plugin never opens a game's archives. An encrypted container is refused, there is no place
for a key. A structure made in the editor carries the list of its own fields, so a table is read by the game's own
description of its rows; the few structures of the engine itself that tables use are listed in `ENGINE`.
Anything unknown stops the reading instead of giving an approximate answer.
"""
from __future__ import annotations

import re
import struct
import zlib
from pathlib import Path


class Bytes:
    """Bytes read from the start to the end."""

    def __init__(self, data, at=0):
        self.data, self.at = data, at

    def raw(self, size):
        part = self.data[self.at:self.at + size]
        if size < 0 or len(part) != size:
            raise ValueError(f"the data ends at {self.at}")
        self.at += size
        return part

    def take(self, form):
        values = struct.unpack("<" + form, self.raw(struct.calcsize("<" + form)))
        return values[0] if len(values) == 1 else values

    def text(self):
        size = self.take("i")
        if abs(size) > 1 << 20:
            raise ValueError(f"a text of {size} letters at {self.at}")
        if size < 0:
            return self.raw(-2 * size).decode("utf-16-le")[:-1]
        return self.raw(size).decode("utf-8")[:-1] if size else ""


def _unpack(method, data, size):
    if method in ("", "none"):
        return data[:size]
    if method == "zlib":
        return zlib.decompress(data)
    if method == "oodle":
        import ooz
        return ooz.decompress(data, size)
    raise ValueError(f"packed with {method}")


# ---------------------------------------------------------------- containers

class Files:
    """A pair .utoc/.ucas: the packages of the game by their path."""

    def __init__(self, table):
        table = Path(table)
        self._body = table.with_suffix(".ucas")
        head = Bytes(table.read_bytes())
        if head.raw(16) != b"-==--==--==--==-":
            raise ValueError(f"{table.name}: not a container")
        version = head.take("B3x")
        size, count, blocks, block_row, methods, name_size, self._block, folders, _parts = head.take("9I")
        head.raw(24)
        flags, seeds, _part, plain = head.take("B3xIQI")
        if flags & 2:
            raise ValueError(f"{table.name}: encrypted")
        head.at = size
        self.chunks = [head.raw(12) for _ in range(count)]
        places = [head.raw(10) for _ in range(count)]
        self._places = [(int.from_bytes(row[:5], "big"), int.from_bytes(row[5:], "big")) for row in places]
        head.raw(4 * ((seeds if version >= 4 else 0) + (plain if version >= 5 else 0)))
        self._blocks = []
        for _ in range(blocks):
            row = head.raw(block_row)
            self._blocks.append((int.from_bytes(row[:5], "little"), int.from_bytes(row[5:8], "little"),
                                 int.from_bytes(row[8:11], "little"), row[11]))
        self._methods = ["none"] + [head.raw(name_size).split(b"\0")[0].decode().lower() for _ in range(methods)]
        if flags & 4:
            head.raw(2 * head.take("i") + 20 * blocks)
        self.names = self._folders(Bytes(head.raw(folders))) if flags & 8 and folders else {}
        self._lower = {name.lower(): name for name in self.names}
        self._fields, self._engine = {}, None

    @staticmethod
    def _folders(data):
        mount = data.text().replace("../../../", "")
        folders = [data.take("4I") for _ in range(data.take("i"))]
        files = [data.take("3I") for _ in range(data.take("i"))]
        words = [data.text() for _ in range(data.take("i"))]
        none, out, waiting = 0xFFFFFFFF, {}, [(0, mount)] if folders else []
        while waiting:
            index, path = waiting.pop()
            name, child, _next, file = folders[index]
            path += words[name] + "/" if name != none else ""
            while file != none:
                name, file, place = files[file]
                out[path + words[name]] = place
            while child != none:
                waiting.append((child, path))
                child = folders[child][2]
        return out

    def chunk(self, index):
        place, size = self._places[index]
        first, out = place // self._block, bytearray()
        with open(self._body, "rb") as body:
            for at, packed, full, method in self._blocks[first:(place + size - 1) // self._block + 1]:
                body.seek(at)
                out += _unpack(self._methods[method], body.read(packed), full)
        return bytes(out[place - first * self._block:][:size])

    def read(self, name):
        return self.chunk(self.names[name])

    def package(self, name):
        """A package by its path in the container or as the game names it: /Game/Folder/Name."""
        path = name
        if name not in self.names:
            found = re.sub(r"^/Game/", self.game + "/Content/", name.split(".")[0]) + ".uasset"
            path = self._lower.get(found.lower())
            if not path:
                raise KeyError(name)
        return Package(self.read(path), path, self)

    @property
    def game(self):
        return next(name for name in self.names if "/Content/" in name).split("/Content/")[0].rsplit("/", 1)[-1]

    @property
    def engine(self):
        """{number: name} of the objects of the engine itself, from global.utoc beside the container."""
        if self._engine is None:
            whole = Files(self._body.with_name("global.utoc"))
            file = Bytes(whole.chunk(next(k for k, chunk in enumerate(whole.chunks) if chunk[11] == 5)))
            names, self._engine = Package.words(file), {}
            for _ in range(file.take("i")):
                name, _number, place, _outer, _default = file.take("IIQQQ")
                self._engine[place & (1 << 62) - 1] = names[name & 0x3FFFFFFF]
        return self._engine

    def fields(self, name):
        """The fields of a structure made in the editor, in the order they are written."""
        if name not in self._fields:
            self._fields[name] = self.package(name).structure()
        return self._fields[name]

    def table(self, name, row=None):
        """{name of the row: its values}. `row` lists the fields when the structure belongs to the program of the game."""
        return self.package(name).table(row)


class Pak:
    """A .pak whose list and files are not encrypted."""

    def __init__(self, path):
        self._file = open(path, "rb")
        try:
            size = self._file.seek(0, 2)
            self._file.seek(max(0, size - 0x200))
            tail = self._file.read()
            at = tail.rfind(struct.pack("<I", 0x5A6F12E1))
            if at < 1:
                raise ValueError(f"{path}: not a pak")
            if tail[at - 1]:
                raise ValueError(f"{path}: encrypted")
            _magic, version, place, length = struct.unpack_from("<IIqq", tail, at)
            self._old = version if version < 10 else 0
            if self._old:
                return self._old_list(path, place, length)
            names = tail[at + 44:]
            self._methods = ["none"] + [names[k:k + 32].split(b"\0")[0].decode().lower() for k in range(0, 160, 32)]
            self._file.seek(place)
            index = Bytes(self._file.read(length))
            mount = index.text().replace("../../../", "")
            index.raw(12)
            if index.take("i"):
                index.raw(36)
            if not index.take("i"):
                raise ValueError(f"{path}: no list of files")
            where, long = index.take("qq")
            index.raw(20)
            self._rows = index.raw(index.take("i"))
            self._file.seek(where)
            listing, self.names = Bytes(self._file.read(long)), {}
            for _ in range(listing.take("i")):
                folder = listing.text()
                for _ in range(listing.take("i")):
                    name = listing.text()
                    self.names[(mount + folder + name).replace("//", "/").lstrip("/")] = listing.take("i")
        except BaseException:
            self.close()
            raise

    def close(self):
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _old_list(self, path, place, length):
        """Unreal Engine 4 up to 4.24: one list with a full row for every file."""
        if not 3 <= self._old <= 7:
            raise ValueError(f"{path}: version {self._old}")
        self._file.seek(place)
        index = Bytes(self._file.read(length))
        mount, self.names = index.text().replace("../../../", ""), {}
        for _ in range(index.take("i")):
            name = (mount + index.text()).lstrip("/")
            at, packed, full, method = index.take("qqqi")
            index.raw(20)
            blocks = [index.take("qq") for _ in range(index.take("i"))] if method else []
            locked, block = index.take("BI")
            if self._old >= 5:
                blocks = [(at + start, at + end) for start, end in blocks]
            self.names[name] = (at, packed, full, method, blocks, locked, block)

    def _old_read(self, name):
        at, packed, full, method, blocks, locked, block = self.names[name]
        if locked or method not in (0, 1):
            raise ValueError(f"{name}: encrypted or packed in an unknown way")
        out = bytearray()
        for start, end in blocks or [(at + 53, at + 53 + packed)]:       # 53 bytes repeat the row
            self._file.seek(start)
            out += _unpack("zlib" if method else "none", self._file.read(end - start), min(block or full, full - len(out)))
        return bytes(out)

    def read(self, name):
        if self._old:
            return self._old_read(name)
        row = Bytes(self._rows, self.names[name])
        bits = row.take("I")
        block = row.take("I") if bits & 63 == 63 else (bits & 63) << 11
        if bits & 1 << 22:
            raise ValueError(f"{name}: encrypted")
        place, full = row.take("I" if bits & 1 << 31 else "Q"), row.take("I" if bits & 1 << 30 else "Q")
        method, blocks = self._methods[bits >> 23 & 63], bits >> 6 & 0xFFFF
        packed = full if method == "none" else row.take("I" if bits & 1 << 29 else "Q")
        at = place + 53 + (4 + 16 * blocks if method != "none" else 0)
        sizes = [packed] if blocks <= 1 else [row.take("I") for _ in range(blocks)]
        out = bytearray()
        self._file.seek(at)
        for size in sizes:
            out += _unpack(method, self._file.read(size), min(block or full, full - len(out)))
        return bytes(out)


def _old_texts(file):
    """The form before Unreal Engine 4.20: every text stands beside its key."""
    out = {}
    for _ in range(file.take("i")):
        table = out.setdefault(file.text(), {})
        for _ in range(file.take("i")):
            key = file.text()
            file.raw(4)
            table[key] = file.text()
    if file.at != len(file.data):
        raise ValueError("not a table of texts")
    return out


def texts(data):
    """A .locres file: {name of the table: {key: text}}."""
    file = Bytes(data)
    if data[:16] != bytes.fromhex("0E147475674A03FC4A15909DC3377F1B"):
        return _old_texts(file)
    file.raw(16)
    version = file.take("B")
    if not 1 <= version <= 3:
        raise ValueError(f"texts of version {version}")
    listing = Bytes(data, file.take("q"))
    words = []
    for _ in range(listing.take("i")):
        words.append(listing.text())
        if version >= 2:
            listing.raw(4)
    skip = 4 if version >= 2 else 0
    file.raw(skip)
    out = {}
    for _ in range(file.take("i")):
        file.raw(skip)
        table = out.setdefault(file.text(), {})
        for _ in range(file.take("i")):
            file.raw(skip)
            key = file.text()
            file.raw(4)
            table[key] = words[file.take("i")]
    return out


# ---------------------------------------------------------------- packages

# Structures of the engine itself: either their fields, or the plain numbers they are written as.
ENGINE = {
    "QuestObjectiveIdentifier": [("Quest", "Name"), ("Objective", "Name")],
    "DataTableRowHandle": [("DataTable", "Object"), ("RowName", "Name")],
    "GameplayTag": [("TagName", "Name")],
    "GameplayTagContainer": [("GameplayTags", ("Array", ("Struct", "GameplayTag"))),
                             ("ParentTags", ("Array", ("Struct", "GameplayTag")))],
}
PLAIN = {"Vector": "3d", "Vector2D": "2d", "Rotator": "3d", "LinearColor": "4f", "Color": "4B", "Guid": "4I",
         "IntPoint": "2i", "IntVector": "3i", "Quat": "4d", "DateTime": "q", "Timespan": "q"}
HASHES = 0xC1640000                                         # stands before the numbers of the names in every list of names
NUMBERS = {"Int": "i", "UInt32": "I", "Int64": "q", "UInt64": "Q", "Int16": "h", "UInt16": "H", "Int8": "b",
           "Float": "f", "Double": "d"}


class Text(dict):
    """A text of the game: `table` and `key` in its files of texts, or `source`, the text written in place."""


class Package:
    def __init__(self, data, path="", files=None):
        self.data, self.path, self.files = data, path, files
        head = Bytes(data)
        versioned, self.start = head.take("2I")
        if versioned:
            raise ValueError(f"{path}: written with versions")
        head.raw(12)
        cooked = head.take("I")
        older = struct.unpack_from("<Q", data, 52)[0] == HASHES         # before Unreal 5.3: no list of the packages it needs
        _hashes, imports, exports, bundles, _graph, *rest = head.take("5i" if older else "7i")
        self._older = older
        self.names = self.words(head)
        self._imports = struct.unpack_from(f"<{(exports - imports) // 8}Q", data, imports)
        self._sources = self.words(Bytes(data, rest[1])) if rest else None
        self.exports = []
        for at in range(exports, bundles, 72):
            place, size, name, number = struct.unpack_from("<QQII", data, at)
            place += self.start - (cooked if older else 0)              # it used to be the place in the file before packing
            self.exports.append((self._named(name, number), place, size))

    @staticmethod
    def words(file):
        count = file.take("I")
        if not count:
            return []
        file.raw(12 + 8 * count)
        sizes = [int.from_bytes(file.raw(2), "big") for _ in range(count)]
        out = []
        for size in sizes:
            if size & 0x8000:
                out.append(file.raw(2 * (size & 0x7FFF)).decode("utf-16-le"))
            else:
                out.append(file.raw(size).decode("latin-1"))
        return out

    def _named(self, index, number):
        if index >= len(self.names) or number > 1 << 20:
            raise ValueError(f"{self.path}: no name {index}")
        return self.names[index] + (f"_{number - 1}" if number else "")

    def name(self, file):
        return self._named(*file.take("II"))

    def target(self, index):
        """What a reference points at: the path of a package, the name of an engine object, or of an object of this package."""
        if index == 0:
            return None
        if index > 0:
            return self.exports[index - 1][0]
        value = self._imports[-index - 1]
        if value >> 62 == 2:
            if self._sources is None:
                raise ValueError(f"{self.path}: this version does not name the packages it needs")
            return self._sources[value >> 32 & 0x3FFFFFFF]
        return None if value >> 62 == 3 else self.files.engine[value & (1 << 62) - 1]

    def body(self, name=None):
        """The bytes of one object of the package; without a name, of the object the file is named after."""
        name = name or Path(self.path).stem
        for found, place, size in self.exports:
            if found.lower() == name.lower():
                return Bytes(self.data[:place + size], place)
        raise KeyError(name)

    def _object(self):
        """The fields of the object the file is named after; from Unreal 5.3 on four zero bytes stand before them."""
        file = self.body()
        if not self._older and file.data[file.at:file.at + 4] == bytes(4):
            file.raw(4)
        return file

    # ------------------------------------------------ structures

    def structure(self):
        """[(name, kind)] of a structure made in the editor. The suffix the editor adds to a name is cut off."""
        file = self._object()
        if [number for number, given in self.header(file).items() if given] != [1]:
            raise ValueError(f"{self.path}: not a structure made in the editor")
        file.raw(16)
        if file.take("3i") != (0, 0, 0):
            raise ValueError(f"{self.path}: a structure made after another one")
        return [self._property(file) for _ in range(file.take("i"))]

    def _property(self, file):
        kind, name = self.name(file).removesuffix("Property"), self.name(file)
        file.raw(4)
        if file.take("i") != 1:
            raise ValueError(f"{name}: a fixed array")
        file.raw(4 + 8 + 2 + 8 + 1)
        name = re.sub(r"_\d+_[0-9A-F]{32}$", "", name)
        if kind == "Struct":
            kind = ("Struct", self.target(file.take("i")))
        elif kind in ("Array", "Set"):
            kind = (kind, self._property(file)[1])
        elif kind == "Map":
            kind = ("Map", self._property(file)[1], self._property(file)[1])
        elif kind == "Byte":
            source = self.target(file.take("i"))
            kind = ("Enum", source) if source else "Byte"
        elif kind == "Enum":
            source = self.target(file.take("i"))
            self._property(file)
            kind = ("Enum", source)
        elif kind == "Bool":
            file.raw(6)
        elif kind in ("Object", "SoftObject", "Interface", "WeakObject"):
            file.raw(4)
        elif kind in ("Class", "SoftClass"):
            file.raw(8)
        elif kind not in NUMBERS and kind not in ("Name", "Str", "Text"):
            raise ValueError(f"{name}: a field of the kind {kind}")
        return name, kind

    # ------------------------------------------------ values

    @staticmethod
    def header(file):
        """Which fields follow: {number: whether it has a value of its own}."""
        parts, zeros, last = [], 0, False
        while not last:
            bits = file.take("H")
            skip, count, masked, last = bits & 127, bits >> 9, bool(bits & 128), bool(bits & 256)
            parts.append((skip, count, masked))
            zeros += count if masked else 0
        width = 0 if not zeros else 1 if zeros <= 8 else 2 if zeros <= 16 else (zeros + 31) // 32 * 4
        mask = int.from_bytes(file.raw(width), "little")
        number, out = 0, {}
        for skip, count, masked in parts:
            number += skip
            for _ in range(count):
                out[number] = not (masked and mask & 1)
                mask >>= masked
                number += 1
        return out

    def _struct(self, file, source):
        if not isinstance(source, list) and source in PLAIN:
            return file.take(PLAIN[source])
        fields = source if isinstance(source, list) else ENGINE.get(source) or self.files.fields(source)
        out = {}
        for number, given in self.header(file).items():
            if number >= len(fields):
                raise ValueError(f"{source}: a field {number} of {len(fields)}")
            name, kind = fields[number]
            out[name] = self._value(file, kind) if given else self._empty(kind)
        return out

    @staticmethod
    def _empty(kind):
        group = kind if isinstance(kind, str) else kind[0]
        return {"Array": [], "Set": [], "Map": [], "Struct": {}, "Bool": False, "Str": "", "Name": "None",
                "Enum": 0, "Byte": 0, **dict.fromkeys(NUMBERS, 0)}.get(group)

    def _value(self, file, kind):
        group = kind if isinstance(kind, str) else kind[0]
        if group in NUMBERS:
            return file.take(NUMBERS[group])
        if group in ("Enum", "Byte", "Bool"):
            return bool(file.take("B")) if group == "Bool" else file.take("B")
        if group == "Name":
            return self.name(file)
        if group == "Str":
            return file.text()
        if group == "Text":
            return self._text(file)
        if group in ("Object", "Class", "Interface", "WeakObject"):
            return self.target(file.take("i"))
        if group in ("SoftObject", "SoftClass"):
            package, name = self.name(file), self.name(file)
            file.text()
            return package if package != "None" else None
        if group == "Struct":
            return self._struct(file, kind[1])
        if group == "Array":
            return [self._item(file, kind[1]) for _ in range(self._count(file))]
        if group in ("Set", "Map"):
            if file.take("i"):
                raise ValueError("a list with removed items")
            if group == "Set":
                return [self._item(file, kind[1]) for _ in range(self._count(file))]
            return [(self._item(file, kind[1]), self._item(file, kind[2])) for _ in range(self._count(file))]
        raise ValueError(f"a value of the kind {kind}")

    def _item(self, file, kind):
        """A value inside a list: there an enumeration is written by name."""
        return self.name(file) if kind[0] == "Enum" else self._value(file, kind)

    @staticmethod
    def _count(file):
        count = file.take("i")
        if not 0 <= count < 100_000:
            raise ValueError(f"a list of {count}")
        return count

    def _text(self, file):
        _flags, history = file.take("Ib")
        if history == 11:
            table = self.name(file)
            return Text(table=table.split(".")[-1].split("/")[-1], key=file.text())
        if history == 0:
            return Text(table=file.text(), key=file.text(), source=file.text())
        if history == -1:
            return Text(source=file.text()) if file.take("i") else Text()
        raise ValueError(f"a text of the kind {history}")

    # ------------------------------------------------ tables and enumerations

    def table(self, row=None):
        """{name of the row: its values} of a DataTable. `row`: see Files.table()."""
        file = self._object()
        shape = None
        for number, given in self.header(file).items():
            value = file.take("i") if number == 0 and given else None
            if number:
                raise ValueError(f"{self.path}: a table with a field {number}")
            shape = row or self.target(value)
        if file.take("i"):
            raise ValueError(f"{self.path}: a table with a guid")
        rows = {}
        for _ in range(self._count(file)):
            name = self.name(file)
            rows[name] = self._struct(file, shape)
        if len(file.data) - file.at not in (0, 4):
            raise ValueError(f"{self.path}: {len(file.data) - file.at} bytes are left")
        return rows

    def enumeration(self):
        """{number: (name in the save, text shown in the editor)} of an enumeration made in the editor."""
        file = self._object()
        shown = {}
        for number, given in self.header(file).items():
            if number:
                raise ValueError(f"{self.path}: an enumeration with a field {number}")
            if given:
                if file.take("i"):
                    raise ValueError("a list with removed items")
                for _ in range(self._count(file)):
                    name = self.name(file)
                    shown[name] = self._text(file)
        if file.take("i"):
            raise ValueError(f"{self.path}: an enumeration with a guid")
        out = {}
        for _ in range(self._count(file)):
            name, value = self.name(file), file.take("q")
            text = shown.get(name.split("::")[-1])
            if text is not None:
                out[value] = (name, text.get("source"))
        return out
