"""tools/alchemy.py on small files written here: an archive with every way of packing, an object file and a language file."""
from pathlib import Path
import lzma
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from alchemy import BLOCK, Archive, Objects  # noqa: E402

SECTOR = 16
DICTIONARY = 1 << 15
FILTER = {"id": lzma.FILTER_LZMA1, "dict_size": DICTIONARY, "lc": 3, "lp": 0, "pb": 2}


def packed(kind, block):
    """One block as the archive keeps it, or None when packing does not make it smaller."""
    if kind == 1:
        deflate = zlib.compressobj(9, zlib.DEFLATED, -15)
        data = deflate.compress(block) + deflate.flush()
        data = struct.pack("<H", len(data)) + data
    else:
        pack = lzma.LZMACompressor(lzma.FORMAT_RAW, filters=[FILTER])
        data = pack.compress(block) + pack.flush()
        data = struct.pack("<HBI", len(data), 3 + 9 * (0 + 5 * 2), DICTIONARY) + data
    return data if len(data) < len(block) else None


def archive(files):
    """files: {name: (kind, bytes)}; 0 lies as it is, 1 is deflate, 2 is LZMA."""
    tables = {7: [], 15: [], 31: []}
    rows, body = [], b""
    start = 0x10000                                                         # far behind every table of these tests
    for kind, data in files.values():
        body += b"\0" * (-len(body) % SECTOR)
        offset, blocks = start + len(body), 0xFFFFFFFF
        if kind:
            bits = 7 if len(data) <= 0x7F * SECTOR else 15 if len(data) <= 0x7FFF * SECTOR else 31
            blocks, own = kind << 28 | len(tables[bits]), b""
            for at in range(0, len(data), BLOCK):
                own += b"\0" * (-len(own) % SECTOR)
                small = packed(kind, data[at:at + BLOCK])
                tables[bits].append(len(own) // SECTOR | (small is not None) << bits)
                own += small or data[at:at + BLOCK]
            body += own
        else:
            body += data
        rows.append(struct.pack("<IIII", offset, 0, len(data), blocks))
    names, offsets = b"", []
    for name in files:
        offsets.append(4 * len(files) + len(names))
        names += b"c:/build/" + name.encode() + b"\0" + name.encode() + b"\0"
    names = struct.pack(f"<{len(files)}I", *offsets) + names
    head = struct.pack("<10IQII", 0x1A414749, 11, 0, len(files), SECTOR, 0, 0, *(len(tables[bits]) for bits in (31, 15, 7)),
                       start + len(body), len(names), 0)
    head += bytes(4 * len(files)) + b"".join(rows) + struct.pack(f"<{len(tables[31])}I", *tables[31])
    head += struct.pack(f"<{len(tables[15])}H", *tables[15]) + bytes(tables[7])
    assert len(head) <= start
    return head.ljust(start, b"\0") + body + names


class ArchiveTests(unittest.TestCase):
    FILES = {
        "crash1/plain.igz": (0, b"as it is"),
        "crash1/deflate.igz": (1, b"Wumpa Fruit " * 100),
        "crash2/lzma.igz": (2, b"Aku Aku " * 200),
        "crash2/two_blocks.igz": (2, b"Boxes " * 8000),
        "crash3/noise.igz": (1, bytes(range(256))),                         # does not get smaller, so the block stays as it is
        "crash3/big.igz": (1, b"The Time Twister " * 40000),
    }

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.pak"
        self.path.write_bytes(archive(self.FILES))
        self.pack = Archive(self.path)
        self.addCleanup(self.pack._file.close)

    def test_every_way_of_packing(self):
        self.assertEqual(self.pack.names, list(self.FILES))
        for name, (_, data) in self.FILES.items():
            with self.subTest(name):
                self.assertEqual(self.pack.read(name), data)

    def test_names(self):
        self.assertEqual(self.pack.find(r"^crash2/.*\.IGZ$"), ["crash2/lzma.igz", "crash2/two_blocks.igz"])
        self.assertIn("crash1/plain.igz", self.pack)
        self.assertNotIn("plain.igz", self.pack)

    def test_checksum_is_that_of_the_whole_file(self):
        import hashlib
        self.pack.read("crash1/plain.igz")
        self.assertEqual(self.pack.sha256(), hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_another_version_is_refused(self):
        other = self.path.with_name("other.pak")
        other.write_bytes(struct.pack("<II", 0x1A414749, 10) + bytes(64))
        with self.assertRaises(ValueError):
            Archive(other)


class Writer:
    """Writes the file that alchemy.Objects reads. Offsets are those of the objects, multiples of four."""

    def __init__(self):
        self.words, self.kinds, self.body = [], [], bytearray()
        self.marks = {tag: [] for tag in (b"RVTB", b"RSTT", b"ROFS", b"RHND", b"RNEX")}
        self.outside = {0: [], 1: []}
        self.names_at = None

    def _number(self, line, among):
        if line not in among:
            among.append(line)
        return among.index(line)

    def add(self, kind, size):
        at = len(self.body)
        self.body += bytes(size)
        self.put(at, self._number(kind, self.kinds))
        self.marks[b"RVTB"].append(at)
        return at

    def put(self, at, value, mark=None):
        struct.pack_into("<f" if isinstance(value, float) else "<I", self.body, at, value)
        if mark:
            self.marks[mark].append(at)

    def text(self, at, line):
        self.put(at, self._number(line, self.words), b"RSTT")

    def link(self, at, target):
        self.put(at, target, b"ROFS")

    def other(self, at, name, file, handle=False):
        number = self._number((name, file), self.outside[handle])
        self.put(at, number | handle << 31, b"RHND" if handle else b"RNEX")

    def bytes(self):
        def words(lines):
            return b"".join(line.encode() + b"\0" * (2 - len(line.encode()) % 2) for line in lines)

        def places(offsets):
            nibbles, before = [], 0
            for offset in sorted(offsets):
                step, before = (offset - before) // 4, offset
                while True:
                    nibbles.append(step & 7 | (8 if step > 7 else 0))
                    step >>= 3
                    if not step:
                        break
            nibbles += [0] * (len(nibbles) % 2)
            return bytes(low | high << 4 for low, high in zip(nibbles[::2], nibbles[1::2]))

        outside = [(name, file, flag) for flag in (0, 1) for name, file in self.outside[flag]]
        pairs = [(self._number(name, self.words), self._number(file, self.words) | flag << 31) for name, file, flag in outside]
        tables = [(b"TSTR", len(self.words), words(self.words)), (b"TMET", len(self.kinds), words(self.kinds)),
                  (b"EXNM", len(pairs), b"".join(struct.pack("<II", *pair) for pair in pairs)),
                  *((tag, len(offsets), places(offsets)) for tag, offsets in self.marks.items())]
        if self.names_at is not None:
            tables.append((b"ONAM", 1, struct.pack("<I", self.names_at)))
        first = b"".join(struct.pack("<4sIII", tag, count, 16 + len(raw), 16) + raw for tag, count, raw in tables)
        head = struct.pack("<5I", 0x49475A01, 10, 0, 0, len(tables))
        start = 0x14 + 3 * 16
        parts = struct.pack("<4I", 0, start, len(first), 0) + struct.pack("<4I", 0, start + len(first), len(self.body), 0) + bytes(16)
        return head + parts + first + bytes(self.body)


class ObjectTests(unittest.TestCase):
    def setUp(self):
        w = Writer()
        listing = w.add("igObjectList", 40)                                 # the list of all named objects comes first
        self.level = w.add("CZoneInfo", 32)
        w.text(self.level + 8, "Toad Village")
        w.put(self.level + 12, 83.5)
        self.portal = w.add("CLevelPortal", 24)
        w.link(self.level + 16, self.portal)
        w.other(self.portal + 8, "CZoneInfo", "L301_ToadVillage_zoneInfo", handle=True)
        w.other(self.portal + 12, "Collectible_Gem_Clear", "common_effects")
        names = w.add("igNameList", 40)
        rows, objects = len(w.body), len(w.body) + 32
        w.body += bytes(48)
        for number, (name, target) in enumerate((("zoneInfo", self.level), ("portal", self.portal))):
            w.text(rows + 16 * number, name)
            w.link(objects + 8 * number, target)
        for at, table in ((listing, objects), (names, rows)):
            w.put(at + 16, 2)
            w.link(at + 32, table)
        w.names_at = names
        self.data = w.bytes()
        self.file = Objects(self.data)

    def test_objects_and_their_names(self):
        self.assertEqual(self.file.named, {"zoneInfo": self.level, "portal": self.portal})
        self.assertEqual(self.file.of("CZoneInfo"), [self.level])
        self.assertEqual(self.file.kind[self.portal], "CLevelPortal")
        self.assertEqual((self.file.size(self.level), self.file.size(self.portal)), (32, 24))

    def test_fields(self):
        self.assertEqual(self.file.word(self.level + 8), "Toad Village")
        self.assertEqual(self.file.real(self.level + 12), 83.5)
        self.assertEqual(self.file.link(self.level + 16), self.portal)

    def test_a_field_is_only_what_the_tables_say(self):
        self.assertIsNone(self.file.word(self.level + 12))
        self.assertIsNone(self.file.link(self.level + 8))
        self.assertIsNone(self.file.other(self.level + 8))

    def test_objects_of_other_files(self):
        self.assertEqual(self.file.other(self.portal + 8), ("CZoneInfo", "L301_ToadVillage_zoneInfo"))
        self.assertEqual(self.file.others(self.portal), [("CZoneInfo", "L301_ToadVillage_zoneInfo"),
                                                         ("Collectible_Gem_Clear", "common_effects")])

    def test_language_file(self):
        w = Writer()
        w.add("igObjectList", 40)
        for level, line in (("l301", "Toad Village"), ("l302", "Under Pressure")):
            at = w.add("igLocalizedStringData", 40)
            w.text(at + 16, line)
            w.other(at + 24, level, "zones", handle=True)
            w.other(at + 32, "_displayName", "fields", handle=True)
        self.assertEqual(Objects(w.bytes()).texts(), [("l301", "_displayName", "Toad Village"),
                                                      ("l302", "_displayName", "Under Pressure")])

    def test_another_version_is_refused(self):
        with self.assertRaises(ValueError):
            Objects(self.data[:4] + struct.pack("<I", 9) + self.data[8:])


if __name__ == "__main__":
    unittest.main()


def test_constructor_failures_close_stream_and_context_owns_success(tmp_path, monkeypatch):
    import io
    import pytest
    import alchemy as mod
    raw = archive({})
    # Both early validation and late/truncated metadata failures.
    for bad in (b"invalid", raw[:8]):
        stream = io.BytesIO(bad)
        monkeypatch.setattr(mod, 'open', lambda *a, **kw: stream, raising=False)
        try:
            with pytest.raises((ValueError, IndexError, struct.error)):
                mod.Archive("fixture")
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
        mod.Archive("fixture")
    assert stream.closed
    stream = io.BytesIO(raw)
    monkeypatch.setattr(mod, 'open', lambda *a, **kw: stream, raising=False)
    with pytest.raises(RuntimeError):
        with mod.Archive("fixture") as found:
            assert not found._file.closed
            raise RuntimeError('caller failed')
    assert stream.closed
    found.close()  # Idempotent release.
