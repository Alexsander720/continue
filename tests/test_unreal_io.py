"""tools/unreal_io.py on small files written here: a container, a pak, a file of texts, a table with its structure, an enumeration."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Bytes, Files, Package, Pak, texts  # noqa: E402


def text(value):
    raw = value.encode("ascii") + b"\0" if value.isascii() else (value + "\0").encode("utf-16-le")
    return struct.pack("<i", len(raw) if value.isascii() else -len(raw) // 2) + raw if value else bytes(4)


def words(names):
    if not names:
        return bytes(4)
    raw = [(name.encode(), 0) if name.isascii() else (name.encode("utf-16-le"), 0x8000) for name in names]
    sizes = b"".join((len(part) >> bool(wide) | wide).to_bytes(2, "big") for part, wide in raw)
    return struct.pack("<IIQ", len(names), 0, 0xC1640000) + bytes(8 * len(names)) + sizes + b"".join(part for part, _ in raw)


def fields(*given, zero=()):
    """The list of fields before the values of a structure: which are written and which of them are zero."""
    last = len(given) + len(zero) - 1
    assert sorted([*given, *zero]) == list(range(last + 1))
    head = struct.pack("<H", (last + 1) << 9 | 256 | (128 if zero else 0))
    return head + (sum(1 << number for number in zero).to_bytes(1, "little") if zero else b"")


class Names:
    """The names of a package: a name is written as its number in the list."""

    def __init__(self):
        self.list = []

    def __call__(self, name, number=0):
        if name not in self.list:
            self.list.append(name)
        return struct.pack("<II", self.list.index(name), number)


def package(names, objects, imports=(), sources=(), *, older=False):
    """objects: {name: bytes}. Since Unreal 5.3 the body of an object begins with four zero bytes."""
    keys = {name: names(name) for name in objects}
    listing, rows, body, place = words(names.list), b"", b"", 700 if older else 0
    for name, data in objects.items():
        rows += struct.pack("<QQ", place, len(data)) + keys[name] + bytes(48)
        body, place = body + data, place + len(data)
    at = 8 + 16 + (20 if older else 28) + len(listing)
    exports = at + 8 * len(imports)
    end = exports + len(rows)
    head = struct.pack("<5i", 0, at, exports, end, 0) + (b"" if older else struct.pack("<2i", 0, end))
    tail = b"" if older else words(sources)
    return (struct.pack("<II", 0, end + len(tail)) + bytes(12) + struct.pack("<I", 700) + head + listing + struct.pack(f"<{len(imports)}Q", *imports)
            + rows + tail + body)


def container(folder, files, *, encrypted=False):
    """files: {path: bytes}; every second one is packed. The folders are written one inside another."""
    block, places, blocks, body, at = 64, b"", b"", b"", 0
    for number, data in enumerate(files.values()):
        places += at.to_bytes(5, "big") + len(data).to_bytes(5, "big")
        for start in range(0, len(data), block):
            part = data[start:start + block]
            packed = zlib.compress(part) if number % 2 else part
            blocks += len(body).to_bytes(5, "little") + len(packed).to_bytes(3, "little") + len(part).to_bytes(3, "little") + bytes([number % 2])
            body, at = body + packed, at + block
    count = len(places) // 10
    none = 0xFFFFFFFF
    said, folders, rows = [], [[none] * 4], []
    for place, path in enumerate(files):
        here = 0
        *way, name = path.split("/")
        for part in way:
            child = folders[here][1]
            while child != none and said[folders[child][0]] != part:
                child = folders[child][2]
            if child == none:
                said.append(part)
                folders.append([len(said) - 1, none, folders[here][1], none])
                child = folders[here][1] = len(folders) - 1
            here = child
        said.append(name)
        rows.append((len(said) - 1, folders[here][3], place))
        folders[here][3] = len(rows) - 1
    listing = (text("../../../") + struct.pack("<i", len(folders)) + b"".join(struct.pack("<4I", *row) for row in folders)
               + struct.pack("<i", len(rows)) + b"".join(struct.pack("<3I", *row) for row in rows)
               + struct.pack("<i", len(said)) + b"".join(map(text, said)))
    head = b"-==--==--==--==-" + struct.pack("<B3x9I", 3, 144, count, len(blocks) // 12, 12, 1, 32, block, len(listing), 1) + bytes(24)
    head += struct.pack("<B3xIQI", 8 | 1 | 2 * encrypted, 0, 0, 0)
    table = head.ljust(144, b"\0") + bytes(12 * count) + places + blocks + b"Zlib".ljust(32, b"\0") + listing
    (folder / "game.ucas").write_bytes(body)
    (folder / "game.utoc").write_bytes(table)
    return folder / "game.utoc"


def pak(path, files):
    """files: {(folder, name): (bytes, whether to pack them)}"""
    body, rows, listing = b"", b"", struct.pack("<i", len(files))
    for (folder, name), (data, pack) in files.items():
        raw = zlib.compress(data) if pack else data
        listing += text(folder) + struct.pack("<i", 1) + text(name) + struct.pack("<i", len(rows))
        bits = 1 << 31 | 1 << 30 | (1 << 29 | 1 << 23 | 1 << 6 | 63 if pack else 0)
        rows += struct.pack("<I", bits) + (struct.pack("<I", 65536) if pack else b"") + struct.pack("<II", len(body), len(data))
        rows += struct.pack("<I", len(raw)) if pack else b""
        body += bytes(53 + (20 if pack else 0)) + raw
    where = len(body)
    index = text("../../../") + bytes(12) + struct.pack("<ii", 0, 1) + struct.pack("<qq", where, len(listing)) + bytes(20)
    index += struct.pack("<i", len(rows)) + rows
    tail = bytes(17) + struct.pack("<IIqq", 0x5A6F12E1, 11, where + len(listing), len(index)) + bytes(20) + b"Zlib".ljust(160, b"\0")
    path.write_bytes(body + listing + index + tail)
    return path


def old_pak(path, files, version=3, *, locked=False):
    """The one list of Unreal Engine 4 before 4.25. files: {name: (bytes, whether to pack them)}, 64 bytes in a block."""
    body, rows = b"", struct.pack("<i", len(files))
    for name, (data, pack) in files.items():
        parts = [zlib.compress(data[k:k + 64]) for k in range(0, len(data), 64)] if pack else [data]
        at, head = len(body), 53 + (4 + 16 * len(parts) if pack else 0)
        body += bytes(head)
        blocks = b""
        for part in parts:
            start = len(body) - (at if version >= 5 else 0)               # counted from the file since version 5
            blocks += struct.pack("<qq", start, start + len(part))
            body += part
        rows += text(name) + struct.pack("<qqqi", at, sum(map(len, parts)), len(data), int(pack)) + bytes(20)
        rows += struct.pack("<i", len(parts)) + blocks if pack else b""
        rows += struct.pack("<BI", locked, 64 if pack else 0)
    index = text("../../../Atlas/") + rows
    path.write_bytes(body + index + b"\0" + struct.pack("<IIqq", 0x5A6F12E1, version, len(body), len(index)) + bytes(20))
    return path


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class Containers(Folder):
    FILES = {"Sand/Content/A/One.uasset": b"as it is" * 30, "Sand/Content/A/Two.uasset": b"packed " * 40, "Sand/Content/Three.uasset": b"short"}

    def test_every_file(self):
        files = Files(container(self.folder, self.FILES))
        self.assertEqual({name: files.read(name) for name in files.names}, self.FILES)
        self.assertEqual(files.game, "Sand")
        with self.assertRaises(KeyError):
            files.package("/Game/A/Four")

    def test_what_is_refused(self):
        with self.assertRaisesRegex(ValueError, "encrypted"):
            Files(container(self.folder, self.FILES, encrypted=True))
        (self.folder / "game.utoc").write_bytes(bytes(200))
        with self.assertRaisesRegex(ValueError, "not a container"):
            Files(self.folder / "game.utoc")

    def test_a_pak(self):
        files = {("Sand/Content/", "a.txt"): (b"plain text", False), ("/", "b.txt"): (b"packed text " * 50, True)}
        found = Pak(pak(self.folder / "game.pak", files))
        self.addCleanup(found._file.close)
        self.assertEqual({name: found.read(name) for name in found.names}, {"Sand/Content/a.txt": b"plain text", "b.txt": b"packed text " * 50})

    def test_an_encrypted_pak(self):
        path = pak(self.folder / "game.pak", {("/", "a.txt"): (b"x", False)})
        raw = bytearray(path.read_bytes())
        raw[raw.rfind(struct.pack("<I", 0x5A6F12E1)) - 1] = 1
        path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "encrypted"):
            Pak(path)


    def test_an_old_pak(self):
        files = {"Content/a.txt": (b"plain text", False), "Content/b.txt": (b"packed text " * 50, True)}
        for version in (3, 4, 5, 7):
            with self.subTest(version=version):
                found = Pak(old_pak(self.folder / f"{version}.pak", files, version))
                self.addCleanup(found._file.close)
                self.assertEqual({name: found.read(name) for name in found.names}, {"Atlas/" + name: data for name, (data, _) in files.items()})

    def test_what_an_old_pak_may_not_be(self):
        found = Pak(old_pak(self.folder / "locked.pak", {"a.txt": (b"x", False)}, locked=True))
        self.addCleanup(found._file.close)
        with self.assertRaisesRegex(ValueError, "encrypted"):
            found.read("Atlas/a.txt")
        for version in (2, 8, 9):
            with self.assertRaisesRegex(ValueError, f"version {version}"):
                Pak(old_pak(self.folder / f"{version}.pak", {}, version))


class Texts(unittest.TestCase):
    def file(self, version):
        """Version 1 has no hashes beside the names and no count of uses beside the words."""
        extra = bytes(4) if version >= 2 else b""
        rows = extra + struct.pack("<i", 1) + extra + text("ST_Places") + struct.pack("<i", 2)
        rows += extra + text("CAMP") + bytes(4) + struct.pack("<i", 1) + extra + text("SEA") + bytes(4) + struct.pack("<i", 0)
        head = bytes.fromhex("0E147475674A03FC4A15909DC3377F1B") + bytes([version])
        listing = struct.pack("<i", 2) + text("Море") + extra + text("Camp") + extra
        return head + struct.pack("<q", len(head) + 8 + len(rows)) + rows + listing

    def test_versions(self):
        for version in (1, 2, 3):
            with self.subTest(version=version):
                self.assertEqual(texts(self.file(version)), {"ST_Places": {"CAMP": "Camp", "SEA": "Море"}})
        for raw in (self.file(3)[:-3], self.file(4), bytes(40)):
            with self.assertRaises(ValueError):
                texts(raw)

    def test_the_form_before_the_versions(self):
        """Every text beside its key."""
        raw = struct.pack("<i", 2) + text("") + struct.pack("<i", 1) + text("Level_Prison") + bytes(4) + text("Тюрьма")
        raw += text("Menus") + struct.pack("<i", 1) + text("Play") + bytes(4) + text("Play")
        self.assertEqual(texts(raw), {"": {"Level_Prison": "Тюрьма"}, "Menus": {"Play": "Play"}})
        for broken in (raw + b"\0", raw[:-2]):
            with self.assertRaises(ValueError):
                texts(broken)


class World:
    """The other files of the game: a table asks them for the fields of its rows."""
    engine = {7: "DataTable"}

    def __init__(self, **shapes):
        self._shapes = shapes

    def fields(self, name):
        return self._shapes[name]


class Tables(unittest.TestCase):
    SHAPE = [("Name", "Text"), ("Level", "Int"), ("Open", "Bool"), ("Kind", ("Enum", "/Game/E_Kind")),
             ("Points", ("Array", ("Struct", "Point"))), ("Kinds", ("Set", ("Enum", "/Game/E_Kind"))), ("Weight", "Double")]

    def table(self, tail=b""):
        name = Names()
        camp = fields(0, 1, 3, 4, 5, 6, zero=(2,)) + struct.pack("<Ib", 0, 11) + name("/Game/Texts/ST_Places") + text("CAMP")
        camp += struct.pack("<iB", 12, 2)
        camp += struct.pack("<i", 2) + b"".join(fields(0) + name("Rest", number) for number in (0, 3))
        camp += struct.pack("<ii", 0, 1) + name("E_Kind::NewEnumerator2") + struct.pack("<d", 1.5)
        sea = fields(0, 2, zero=(1, 3, 4, 5, 6)) + struct.pack("<Ib", 0, -1) + struct.pack("<i", 1) + text("Море") + b"\1"
        rows = struct.pack("<i", 2) + name("Camp") + camp + name("Sea") + sea
        body = bytes(4) + fields(0) + struct.pack("<ii", -1, 0) + rows + tail
        return Package(package(name, {"DT_Places": body}, imports=[2 << 62], sources=["/Game/S_Place"]), "Sand/Content/DT_Places.uasset",
                       World(**{"/Game/S_Place": self.SHAPE, "Point": [("Name", "Name")]}))

    def test_the_rows(self):
        self.assertEqual(self.table().table(), {
            "Camp": {"Name": {"table": "ST_Places", "key": "CAMP"}, "Level": 12, "Open": False, "Kind": 2,
                     "Points": [{"Name": "Rest"}, {"Name": "Rest_2"}], "Kinds": ["E_Kind::NewEnumerator2"], "Weight": 1.5},
            "Sea": {"Name": {"source": "Море"}, "Level": 0, "Open": True, "Kind": 0, "Points": [], "Kinds": [], "Weight": 0}})

    def test_a_package_before_5_3(self):
        """It does not name the packages it needs, so the fields of a row have to be given."""
        name = Names()
        body = fields(0) + struct.pack("<iii", -1, 0, 1) + name("CAMP") + fields(0, 1) + text("Camp") + text("Лагерь")
        found = Package(package(name, {"Words": body}, imports=[2 << 62], older=True), "Sand/Content/Words.uasset", World())
        self.assertEqual(found.table([("English", "Str"), ("Russian", "Str")]), {"CAMP": {"English": "Camp", "Russian": "Лагерь"}})
        with self.assertRaisesRegex(ValueError, "does not name"):
            found.table()

    def test_nothing_is_left_out_in_silence(self):
        with self.assertRaisesRegex(ValueError, "7 bytes are left"):
            self.table(bytes(7)).table()

    def test_a_structure_of_the_editor(self):
        name, suffix = Names(), "_4_0123456789ABCDEF0123456789ABCDEF"

        def field(kind, title, more=b""):
            return name(kind + "Property") + name(title) + bytes(4) + struct.pack("<i", 1) + bytes(23) + more

        rows = [field("Int", "Level" + suffix), field("Struct", "Point" + suffix, struct.pack("<i", -1)),
                field("Array", "Names" + suffix, field("Name", "Names")), field("Byte", "Kind" + suffix, struct.pack("<i", -2)),
                field("Byte", "Plain" + suffix, bytes(4)), field("Bool", "Open" + suffix, bytes(6)),
                field("Map", "Doors" + suffix, field("Name", "Key") + field("Int", "Value"))]
        body = bytes(4) + struct.pack("<H", 1 | 1 << 9 | 256) + bytes(16 + 12) + struct.pack("<i", len(rows)) + b"".join(rows)
        found = Package(package(name, {"S_Place": body}, imports=[2 << 62, 2 << 62 | 1 << 32], sources=["/Game/S_Point", "/Game/E_Kind"]),
                        "Sand/Content/S_Place.uasset", World())
        self.assertEqual(found.structure(), [("Level", "Int"), ("Point", ("Struct", "/Game/S_Point")), ("Names", ("Array", "Name")),
                                             ("Kind", ("Enum", "/Game/E_Kind")), ("Plain", "Byte"), ("Open", "Bool"), ("Doors", ("Map", "Name", "Int"))])

    def test_an_enumeration(self):
        name = Names()
        shown = b"".join(name(f"NewEnumerator{n}") + struct.pack("<Ibi", 0, -1, 1) + text(word) for n, word in ((0, "Started"), (4, "Failed")))
        values = b"".join(name(f"E_Kind::{key}") + struct.pack("<q", n) for n, key in enumerate(("NewEnumerator4", "NewEnumerator0", "E_MAX")))
        body = bytes(4) + fields(0) + struct.pack("<ii", 0, 2) + shown + struct.pack("<ii", 0, 3) + values
        self.assertEqual(Package(package(name, {"E_Kind": body}), "Sand/Content/E_Kind.uasset").enumeration(),
                         {0: ("E_Kind::NewEnumerator4", "Failed"), 1: ("E_Kind::NewEnumerator0", "Started")})

    def test_the_list_of_fields(self):
        """Two parts: skip 1, two fields the second of which is zero; skip 3, one field."""
        raw = struct.pack("<HH", 1 | 2 << 9 | 128, 3 | 1 << 9 | 256) + b"\2" + b"rest"
        file = Bytes(raw)
        self.assertEqual((Package.header(file), file.raw(4)), ({1: True, 2: False, 6: True}, b"rest"))

    def test_a_package_of_the_editor(self):
        with self.assertRaisesRegex(ValueError, "versions"):
            Package(struct.pack("<II", 1, 80) + bytes(100))


if __name__ == "__main__":
    unittest.main()


def test_constructor_failures_close_stream_and_context_owns_success(tmp_path, monkeypatch):
    import io
    import pytest
    import unreal_io as mod
    raw = pak(tmp_path / "valid.pak", {}).read_bytes()
    # Both early validation and late/truncated metadata failures.
    for bad in (b"invalid", raw[:8]):
        stream = io.BytesIO(bad)
        monkeypatch.setattr(mod, 'open', lambda *a, **kw: stream, raising=False)
        try:
            with pytest.raises((ValueError, IndexError, struct.error)):
                mod.Pak("fixture")
            assert stream.closed
        finally:
            stream.close()
    class FailingRead(io.BytesIO):
        calls = 0
        def read(self, *args):
            self.calls += 1
            if self.calls == 2:
                raise OSError('fixture read failed')
            return super().read(*args)
    stream = FailingRead(raw)
    monkeypatch.setattr(mod, 'open', lambda *a, **kw: stream, raising=False)
    with pytest.raises(OSError, match='fixture read failed'):
        mod.Pak("fixture")
    assert stream.closed
    stream = io.BytesIO(raw)
    monkeypatch.setattr(mod, 'open', lambda *a, **kw: stream, raising=False)
    with pytest.raises(RuntimeError):
        with mod.Pak("fixture") as found:
            assert not found._file.closed
            raise RuntimeError('caller failed')
    assert stream.closed
    found.close()  # Idempotent release.


def test_hogwarts_generator_closes_database_on_all_paths(tmp_path, monkeypatch):
    import hogwarts_tables as mod
    import pytest
    from unittest.mock import Mock
    from contextlib import nullcontext
    for failure in ('deserialize', 'build', None):
        db = Mock()
        if failure == 'deserialize':
            db.deserialize.side_effect = ValueError('fixture')
        monkeypatch.setattr(mod.sqlite3, 'connect', Mock(return_value=db))
        pak = Mock(read=Mock(return_value=b''))
        pak.__enter__ = Mock(return_value=pak)
        pak.__exit__ = Mock(side_effect=lambda *a: (pak.close(), False)[1])
        monkeypatch.setattr(mod, 'Pak', Mock(return_value=pak))
        monkeypatch.setattr(mod, 'dictionary', lambda data: {})
        def build(*args):
            if failure == 'build':
                raise ValueError('fixture')
            return {'missions': {}, 'objectives': [], 'places': {}}
        monkeypatch.setattr(mod, 'build', build)
        monkeypatch.setattr(sys, 'argv', ['hogwarts_tables.py', str(tmp_path), '--output', str(tmp_path / 'table.json')])
        with pytest.raises(ValueError) if failure else nullcontext():
            mod.main()
        db.close.assert_called_once()
        pak.close.assert_called_once()
