"""The files of Cyberpunk 2077, for games/cyberpunk2077/tables.py. Nothing here is encrypted and nothing is written.

    game = Game("<library>/steamapps/common/Cyberpunk 2077")
    game.object("base/journal/cooked_journal.journal")    # an Object: the serialized objects of one file
    game.name(9860)                                       # {"en": "Nocturne Op55N1", "ru": ...}
    game.word("Gameplay-LifePaths-Nomad")                 # the same by the name of the text

    base = Settings("<game>/r6/cache/tweakdb_ep1.bin")    # the records of the game's settings
    base.records("gamedataDistrict_Record"), base.field(record, "localizedName", "String")

An archive keeps the hash of a file's path and not the path, so a file can only be asked for by its full name. The files
inside are packed with Oodle: `pip install pyooz` before use. The SHA-256 of every file that was read goes into `_source`.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct
import zlib

LANGUAGES = {"en": ("en", "en-us"), "ru": ("ru", "ru-ru"), "uk": ("ua", "ua-ua"), "de": ("de", "de-de"),
             "es": ("es-es", "es-es"), "pt-br": ("pt", "pt-br"), "zh-cn": ("zh-cn", "zh-cn")}
NUMBERS = {"Uint64": "<Q", "Int64": "<q", "Uint32": "<I", "Int32": "<i", "Uint16": "<H", "Int16": "<h", "Uint8": "<B",
           "Int8": "<b", "Float": "<f", "Double": "<d", "TweakDBID": "<Q", "CRUID": "<Q"}


def fnv(data: bytes) -> int:
    value = 0xCBF29CE484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return value


def path_hash(name: str) -> int:
    return fnv(name.lower().replace("/", "\\").encode())


class Archive:
    """RDAR: a list of files, each of them one or several segments."""

    def __init__(self, path):
        self.stream = open(path, "rb")
        try:
            magic, _version, at, size = struct.unpack("<4sIQI", self.stream.read(20))
            if magic != b"RDAR":
                raise ValueError("not an archive of the game")
            self.stream.seek(at)
            index = self.stream.read(size)
            files, segments = struct.unpack_from("<II", index, 16)
            rows = struct.iter_unpack("<QqIIIII20x", index[28:28 + 56 * files])
            self.files = {row[0]: row[3:5] for row in rows}
            self.segments = list(struct.iter_unpack("<QII", index[28 + 56 * files:28 + 56 * files + 16 * segments]))
        except BaseException:
            self.close()
            raise

    def close(self):
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def __contains__(self, name) -> bool:
        return path_hash(name) in self.files

    def read(self, name) -> bytes:
        """The first segment holds the objects; the others are pictures and sounds."""
        at, packed, size = self.segments[self.files[path_hash(name)][0]]
        self.stream.seek(at)
        data = self.stream.read(packed)
        if data[:4] != b"KARK":
            return data
        import ooz
        return ooz.decompress(data[8:], size)


class Object:
    """CR2W: the objects of one file. A handle to another object of the file reads as Ref(its number)."""

    def __init__(self, data: bytes):
        if data[:4] != b"CR2W":
            raise ValueError("not an object file of the game")
        self.data = data
        tables = [struct.unpack_from("<III", data, 40 + 12 * number) for number in range(5)]
        start, size, _ = tables[0]
        strings = data[start:start + size]

        def listed(table):
            at, count, _ = tables[table]
            offsets = (struct.unpack_from("<I", data, at + 8 * number)[0] for number in range(count))
            return [strings[offset:strings.index(b"\0", offset)].decode() for offset in offsets]

        self.names, self.imports = listed(1), listed(2)
        at, count, _ = tables[4]
        rows = [struct.unpack_from("<HHIII", data, at + 24 * number) for number in range(count)]
        self.kinds = [self.names[row[0]] for row in rows]
        self.places = [row[4] for row in rows]
        self.known = {}

    def __getitem__(self, number) -> dict:
        number = number.number if isinstance(number, Ref) else number
        if number not in self.known:
            self.known[number] = self.fields(self.places[number])[0]
        return self.known[number]

    def of(self, kind: str):
        return [number for number, name in enumerate(self.kinds) if name == kind]

    def fields(self, at: int):
        found, at = {}, at + 1
        while True:
            name = struct.unpack_from("<H", self.data, at)[0]
            if not name:
                return found, at + 2
            kind, size = struct.unpack_from("<HI", self.data, at + 2)
            found[self.names[name]] = self.value(self.names[kind], at + 8, at + 4 + size)[0]
            at += 4 + size

    def value(self, kind: str, at: int, end=None):
        data = self.data
        if kind in NUMBERS:
            return struct.unpack_from(NUMBERS[kind], data, at)[0], at + struct.calcsize(NUMBERS[kind])
        if kind == "Bool":
            return bool(data[at]), at + 1
        if kind in ("String", "NodeRef"):
            return self.string(at)
        if kind == "LocalizationString":
            return self.string(at + 8)
        if kind.startswith(("handle:", "whandle:")):
            number = struct.unpack_from("<i", data, at)[0]
            return Ref(number - 1) if number else None, at + 4
        if kind.startswith(("raRef:", "rRef:")):
            number = struct.unpack_from("<H", data, at)[0]
            return self.imports[number - 1] if number else None, at + 2
        if kind.startswith(("array:", "[")):
            inside, found = kind[6:] if kind[0] == "a" else kind[kind.index("]") + 1:], []
            count = struct.unpack_from("<I", data, at)[0]
            at += 4
            for _ in range(count):
                item, at = self.value(inside, at)
                found.append(item)
            return found, at
        if kind == "CName" or end is not None and end - at == 2:       # a name, or one of the values of an enum
            return self.names[struct.unpack_from("<H", data, at)[0]], at + 2
        if data[at] == 0:
            return self.fields(at)
        return data[at:end], end                                       # a kind nobody here asks for

    def string(self, at: int):
        size, at, negative = packed_size(self.data, at)
        if negative:
            return self.data[at:at + size].decode("utf-8", "replace"), at + size
        return self.data[at:at + 2 * size].decode("utf-16-le", "replace"), at + 2 * size


class Ref:
    def __init__(self, number: int):
        self.number = number


def packed_size(data: bytes, at: int):
    """A length in 6 + 7 + 7... bits; the top bit says that the text is UTF-8."""
    first, shift = data[at], 6
    size, more, at = first & 0x3F, first & 0x40, at + 1
    while more:
        size, more, shift, at = size | (data[at] & 0x7F) << shift, data[at] & 0x80, shift + 7, at + 1
    return size, at, bool(first & 0x80)


class Settings:
    """TweakDB. A field is found by the CRC-32 and the length of its full name, so the name of a record is enough."""

    def __init__(self, path):
        self.data = data = Path(path).read_bytes()
        self.sha256 = hashlib.sha256(data).hexdigest()
        values, records = struct.unpack_from("<II", data, 16)
        self.kinds = {}
        for number in range(struct.unpack_from("<I", data, values)[0]):
            kind, _values, _keys, at = struct.unpack_from("<QIII", data, values + 4 + 20 * number)
            self.kinds[kind] = at
        count = struct.unpack_from("<I", data, records)[0]
        self.rows = dict(struct.iter_unpack("<QI", data[records + 4:records + 4 + 12 * count]))
        self.known = {}

    @staticmethod
    def key(name: str, of: int = 0) -> int:
        """The key of a record, or of a field when `of` is the key of its record."""
        return zlib.crc32(name.encode(), of & 0xFFFFFFFF) | (len(name) + (of >> 32) << 32)

    def like(self, record: str):
        """The keys of all records of the same kind as this one."""
        kind = self.rows[self.key(record)]
        return [key for key, other in self.rows.items() if other == kind]

    def field(self, record: int, name: str, kind: str):
        return self.of_kind(kind).get(self.key("." + name, record))

    def of_kind(self, kind: str) -> dict:
        if kind not in self.known:
            data, at, values = self.data, self.kinds[fnv(kind.encode())], []
            count, at = struct.unpack_from("<I", data, at)[0], at + 4
            for _ in range(count):
                if kind == "TweakDBID":
                    value, at = struct.unpack_from("<Q", data, at)[0], at + 8
                else:
                    size, at, narrow = packed_size(data, at)
                    size, coding = (size, "utf-8") if narrow else (2 * size, "utf-16-le")
                    value, at = data[at:at + size].decode(coding, "replace"), at + size
                values.append(value)
            count, at = struct.unpack_from("<I", data, at)[0], at + 4
            self.known[kind] = {key: values[number] for key, number
                                in struct.iter_unpack("<Qi", data[at:at + 12 * count])}
        return self.known[kind]


class Game:
    """The base game and, when it is installed, the expansion Phantom Liberty."""
    PARTS = {"base": ("content", "basegame_4_gamedata.archive"), "ep1": ("ep1", "ep1_2_gamedata.archive")}

    def __init__(self, folder):
        self.folder, self.files, self.objects = Path(folder), {}, {}
        self.archives = []
        try:
            for place, name in self.PARTS.values():
                self.archives.append(Archive(self.folder / "archive/pc" / place / name))
            self.texts, self.keys = {language: {} for language in LANGUAGES}, {}
            for language, (short, code) in LANGUAGES.items():
                for part, (place, _) in self.PARTS.items():
                    with Archive(self.folder / "archive/pc" / place / f"lang_{short}_text.archive") as archive:
                        texts = Object(self.unpacked(archive, f"{part}/localization/{code}/onscreens/onscreens.json"))
                    for row in texts[texts.of("localizationPersistenceOnScreenEntries")[0]]["entries"]:
                        number = row.get("primaryKey", 0)
                        self.texts[language][number] = row.get("femaleVariant", "")
                        self.keys.setdefault(row.get("secondaryKey") or None, number)
        except BaseException:
            self.close()
            raise

    def close(self):
        for archive in self.archives:
            archive.close()
        self.archives.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def unpacked(self, archive, name: str) -> bytes:
        data = archive.read(name)
        self.files[name] = hashlib.sha256(data).hexdigest()
        return data

    def object(self, name: str):
        """None when the game names a file that it does not ship."""
        key = name.replace("\\", "/").lower()
        if key not in self.objects:
            archive = next((archive for archive in self.archives if key in archive), None)
            self.objects[key] = Object(self.unpacked(archive, key)) if archive else None
        return self.objects[key]

    def name(self, text) -> dict:
        """The text behind `LocKey#9860` or 9860 in every language the game has it in; "!OBSOLETE" is no text."""
        if isinstance(text, str):
            if not text.startswith("LocKey#") or not text[7:].isdigit():
                return {}
            text = int(text[7:])
        said = {language: " ".join(known.get(text, "").split()) for language, known in self.texts.items()}
        return {} if said["en"].startswith("!") else {language: line for language, line in said.items() if line}

    def word(self, key: str) -> dict:
        return self.name(self.keys[key])
