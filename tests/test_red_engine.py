"""tools/red_engine.py on small files written here: an archive, the objects of a file and the settings of the game."""
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from red_engine import Archive, Object, Ref, Settings, fnv, path_hash  # noqa: E402

spec = importlib.util.spec_from_file_location("cyberpunk_tables", ROOT / "games/cyberpunk2077/tables.py")
tables = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tables)


def text(line, wide=False):
    """A length in 6 + 7 bits and the letters; the top bit stands for UTF-8."""
    data = line.encode("utf-16-le" if wide else "utf-8")
    size = len(line) if wide else len(data)
    first = (0 if wide else 0x80) | size & 0x3F
    return (bytes((first | 0x40, size >> 6)) if size > 0x3F else bytes((first,))) + data


class Writer:
    """Writes the file that red_engine.Object reads."""

    def __init__(self):
        self.names, self.imports, self.objects = [""], [], []

    def name(self, line):
        if line not in self.names:
            self.names.append(line)
        return struct.pack("<H", self.names.index(line))

    def link(self, line):
        self.imports.append(line)
        return struct.pack("<H", len(self.imports))

    def fields(self, *rows):
        body = b"".join(self.name(name) + self.name(kind) + struct.pack("<I", 4 + len(data)) + data for name, kind, data in rows)
        return b"\0" + body + b"\0\0"

    def add(self, kind, *rows):
        self.name(kind)
        self.objects.append((kind, self.fields(*rows)))
        return len(self.objects) - 1

    def bytes(self):
        strings, offsets = b"", []
        for line in (*self.names, *self.imports):
            offsets.append(len(strings))
            strings += line.encode() + b"\0"
        at = 160
        rows, parts = [], [strings, b"".join(struct.pack("<II", offset, 0) for offset in offsets[:len(self.names)]),
                           b"".join(struct.pack("<II", offset, 0) for offset in offsets[len(self.names):])]
        for part, count in zip(parts, (len(strings), len(self.names), len(self.imports))):
            rows.append((at, count, 0))
            at += len(part)
        rows += [(0, 0, 0), (at, len(self.objects), 0)]
        at += 24 * len(self.objects)
        chunks = b""
        for kind, data in self.objects:
            chunks += struct.pack("<HHIIIII", self.names.index(kind), 0, 0, len(data), at, 0, 0)
            at += len(data)
        head = b"CR2W" + bytes(36) + b"".join(struct.pack("<III", *row) for row in rows)
        return head.ljust(160, b"\0") + b"".join(parts) + chunks + b"".join(data for _, data in self.objects)


def archive(files):
    body, segments, rows = b"", b"", b""
    for number, (name, data) in enumerate(files.items()):
        segments += struct.pack("<QII", 40 + len(body), len(data), len(data))
        rows += struct.pack("<QqIIIII20x", path_hash(name), 0, 0, number, number + 1, 0, 0)
        body += data
    index = bytes(16) + struct.pack("<III", len(files), len(files), 0) + rows + segments
    return struct.pack("<4sIQI20x", b"RDAR", 12, 40 + len(body), len(index)) + body + index


def settings(records, fields):
    """records: {name: kind}; fields: {kind: {full name: value}}."""
    kinds, body = b"", b""
    start = 32 + 4 + 20 * len(fields)
    for kind, known in fields.items():
        values = [struct.pack("<Q", value) if kind == "TweakDBID" else text(value) for value in known.values()]
        kinds += struct.pack("<QIII", fnv(kind.encode()), len(values), len(values), start + len(body))
        body += struct.pack("<I", len(values)) + b"".join(values) + struct.pack("<I", len(values))
        body += b"".join(struct.pack("<Qi", zlib.crc32(name.encode()) | len(name) << 32, number) for number, name in enumerate(known))
    rows = b"".join(struct.pack("<QI", zlib.crc32(name.encode()) | len(name) << 32, kind) for name, kind in records.items())
    head = bytes(16) + struct.pack("<IIII", 32, start + len(body), 0, 0)
    return head + struct.pack("<I", len(fields)) + kinds + body + struct.pack("<I", len(records)) + rows


class Files(unittest.TestCase):
    def file(self, data):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "file"
        path.write_bytes(data)
        return path

    def test_a_file_of_an_archive_is_found_by_its_name_only(self):
        found = Archive(self.file(archive({"base\\one.json": b"first", "base\\two.json": b"second"})))
        self.addCleanup(found.stream.close)
        self.assertEqual(found.read("base/Two.json"), b"second")
        self.assertIn("base/one.json", found)
        self.assertNotIn("base/three.json", found)
        with self.assertRaises(ValueError):
            Archive(self.file(b"PK\3\4" + bytes(60)))

    def test_a_field_of_a_record_is_found_by_the_key_of_the_record(self):
        base = Settings(self.file(settings(
            {"Districts.Watson": 7, "Districts.Kabuki": 7, "Items.Knife": 8},
            {"String": {"Districts.Kabuki.localizedName": "LocKey#10962", "Districts.Watson.localizedName": "Ї" * 40},
             "TweakDBID": {"Districts.Kabuki.parentDistrict": Settings.key("Districts.Watson")}})))
        kabuki = Settings.key("Districts.Kabuki")
        self.assertEqual(base.field(kabuki, "localizedName", "String"), "LocKey#10962")
        parent = base.field(kabuki, "parentDistrict", "TweakDBID")
        self.assertEqual(base.field(parent, "localizedName", "String"), "Ї" * 40)
        self.assertIsNone(base.field(kabuki, "enumName", "String"))
        self.assertEqual(sorted(base.like("Districts.Watson")), sorted((kabuki, parent)))


class Objects(unittest.TestCase):
    def test_every_kind_of_field(self):
        out = Writer()
        two = struct.pack("<I", 2)
        out.add("root", ("whole", "Uint32", struct.pack("<I", 7)), ("real", "Float", struct.pack("<f", 1.5)), ("yes", "Bool", b"\1"),
                ("plain", "String", text("Ви")), ("wide", "String", text("Ви", wide=True)), ("long", "String", text("x" * 200)),
                ("said", "LocalizationString", bytes(8) + text("LocKey#9860")), ("name", "CName", out.name("Watson")),
                ("state", "gameState", out.name("Succeeded")), ("child", "handle:entry", struct.pack("<i", 2)),
                ("nobody", "handle:entry", bytes(4)), ("file", "raRef:Resource", out.link("base\\one.quest")),
                ("list", "array:Uint16", two + struct.pack("<HH", 3, 4)), ("pair", "[2]Bool", two + b"\1\0"),
                ("inside", "place", out.fields(("whole", "Int8", b"\xff"))), ("other", "curve", b"\5\6\7"))
        out.add("entry", ("whole", "Uint8", b"\2"))
        item = Object(out.bytes())
        root = item[0]
        self.assertEqual(item.kinds, ["root", "entry"])
        self.assertEqual(item.of("entry"), [1])
        self.assertEqual(item.imports, ["base\\one.quest"])
        self.assertEqual(item[root.pop("child")], {"whole": 2})
        self.assertEqual(root, {
            "whole": 7, "real": 1.5, "yes": True, "plain": "Ви", "wide": "Ви", "long": "x" * 200, "said": "LocKey#9860",
            "name": "Watson", "state": "Succeeded", "nobody": None, "file": "base\\one.quest", "list": [3, 4],
            "pair": [True, False], "inside": {"whole": -1}, "other": b"\5\6\7"})
        with self.assertRaises(ValueError):
            Object(b"RDAR" + bytes(200))


class Graph:
    """A quest graph: phases, counters of a district and the lines between them."""

    def __init__(self):
        self.out, self.sockets = Writer(), {}

    def node(self, kind, *rows):
        socket = self.out.add("socket")
        number = self.out.add(kind, ("sockets", "array:handle:socket", struct.pack("<Ii", 1, socket + 1)), *rows)
        self.sockets[number] = socket
        return number

    def phase(self, name):
        return self.node("questPhaseNodeDefinition", ("phaseResource", "raRef:questPhase", self.out.link(f"base\\{name}.questphase")))

    def counter(self, fact, node="questFactsDBManagerNodeDefinition", **more):
        kind = self.out.add("questSetVar", ("factName", "String", text(fact)),
                            *((key, "Uint32", struct.pack("<I", value)) for key, value in more.items()))
        return self.node(node, ("type", "handle:questSetVar", struct.pack("<i", kind + 1)))

    def line(self, source, destination):
        self.out.add("graphGraphConnectionDefinition", ("source", "handle:socket", struct.pack("<i", self.sockets[source] + 1)),
                     ("destination", "handle:socket", struct.pack("<i", self.sockets[destination] + 1)))

    def object(self):
        return Object(self.out.bytes())


class Achievements(unittest.TestCase):
    def game(self, watson):
        """One gig that counts by itself, two scanner hustles that share a counter, and one that leads nowhere."""
        gig, small, root = Graph(), Graph(), Graph()
        gig.counter("wat_achievement")
        phases = [small.phase(name) for name in ("ma_wat_kab_01_phase", "ma_wat_kab_03_phase", "ma_wat_kab_04_phase")]
        hub, counter = small.node("questLogicalHubNodeDefinition"), small.counter("wat_achievement")
        small.line(phases[0], hub)
        small.line(phases[1], hub)
        small.line(hub, counter)
        for fact in tables.COUNTERS:
            root.counter(fact, "questAchievementManagerNodeDefinition", maxValue=watson if fact == "wat_achievement" else 0)
        repair = Graph()
        repair.counter("wat_achievement")
        graphs = {"base/sts_wat_kab_05_openworld.questphase": gig, "base/kabuki_minor_activities.questphase": small,
                  "base/sts_wat_kab_09_bugfixing.questphase": repair, "base/quest/cyberpunk2077.quest": root}
        for name in graphs:
            if name != "base/quest/cyberpunk2077.quest":
                root.out.link(name.replace("/", "\\"))

        class Game:
            objects = {name: graph.object() for name, graph in graphs.items()}

            def object(self, name):
                return self.objects.get(name)

        return Game()

    def test_what_counts_for_a_district(self):
        found, named = tables.counted(self.game(watson=3))
        self.assertEqual(found, dict.fromkeys(("ma_wat_kab_01", "ma_wat_kab_03", "sts_wat_kab_05"), "watson"))
        self.assertLessEqual({"sts_wat_kab_05", "sts_wat_kab_09"}, named)

    def test_the_script_stops_when_the_achievement_asks_for_another_number(self):
        with self.assertRaises(AssertionError):
            tables.counted(self.game(watson=4))

    def test_a_handle_is_not_a_number(self):
        self.assertIsInstance(self.game(watson=3).object("base/sts_wat_kab_05_openworld.questphase")[2]["sockets"][0], Ref)


if __name__ == "__main__":
    unittest.main()


def test_constructor_failures_close_stream_and_context_owns_success(tmp_path, monkeypatch):
    import io
    import pytest
    import red_engine as mod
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
            assert not found.stream.closed
            raise RuntimeError('caller failed')
    assert stream.closed
    found.close()  # Idempotent release.


def test_game_constructor_closes_prior_archives_and_temporary_language_archive(monkeypatch, tmp_path):
    import red_engine as mod
    import pytest
    from unittest.mock import Mock
    for failed_open in (2, None):
        opened = []
        def open_archive(path):
            if len(opened) + 1 == failed_open:
                raise ValueError('fixture archive failed')
            archive = Mock()
            archive.read.return_value = b'invalid object'
            archive.__enter__ = Mock(return_value=archive)
            archive.__exit__ = Mock(side_effect=lambda *a: (archive.close(), False)[1])
            opened.append(archive)
            return archive
        monkeypatch.setattr(mod, 'Archive', open_archive)
        with pytest.raises(ValueError):
            mod.Game(tmp_path)
        assert opened
        for archive in opened:
            archive.close.assert_called_once()
