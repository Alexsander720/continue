"""tools/sucker_punch.py on small files written here: an archive with every way of packing, a language file, a story, a map."""
from pathlib import Path
import hashlib
import math
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "plugin/py_modules"), str(ROOT / "tests")]
from ghost_saves import number  # noqa: E402
from sucker_punch import Archive, Package, Placed, Story, World, inside, name_hash, plain, texts  # noqa: E402

BLOCK = 1 << 16


def lz4(data):
    """A block of literals only, the simplest thing LZ4 allows."""
    more = len(data) - 15
    head = bytes([min(len(data), 15) << 4]) + (b"\xff" * (more // 255) + bytes([more % 255]) if more >= 0 else b"")
    return head + data


def psarc(files):
    """files: {name: bytes}; the first file is the list of names. A block that zlib doesn't make smaller lies as it is."""
    listed = {"": "\n".join("/" + name for name in files).encode("utf-8"), **files}
    rows, sizes, body, table = b"", [], b"", 32 + 30 * len(listed)
    blocks = sum(-(-len(data) // BLOCK) for data in listed.values())
    for name, data in listed.items():
        rows += hashlib.md5(("/" + name).encode("utf-8")).digest() + struct.pack(">I", len(sizes))
        rows += len(data).to_bytes(5, "big") + (table + 2 * blocks + len(body)).to_bytes(5, "big")
        for at in range(0, len(data), BLOCK):
            part = data[at:at + BLOCK]
            small = zlib.compress(part, 9)
            small = small if len(small) < len(part) else part
            sizes.append(len(small) % BLOCK)                                # 0 stands for a whole block
            body += small
    head = struct.pack(">4sHH4sIIIII", b"PSAR", 1, 4, b"zlib", table + 2 * blocks, 30, len(listed), BLOCK, 0)
    return head + rows + b"".join(struct.pack(">H", size) for size in sizes) + body


def dsar(data, cuts):
    """cuts: [(size, method)]: 0 as it is, 3 is LZ4, 254 is a hole of zeros."""
    rows, body, start, place = b"", b"", 0, 32 + 32 * len(cuts)
    for size, method in cuts:
        part = data[start:start + size]
        packed = {0: part, 3: lz4(part), 254: b""}[method]
        rows += struct.pack("<QQIIB7x", start, place + len(body), size, len(packed), method)
        body += packed
        start += size
    assert start == len(data)
    return b"DSAR\x03\x00\x01\x00" + struct.pack("<I20x", len(cuts)) + rows + body


class Archives(unittest.TestCase):
    def open(self, data):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "gapack_misc_t.psarc"
        path.write_bytes(data)
        archive = Archive(path)
        self.addCleanup(archive._blocks._file.close)
        return archive

    def test_every_way_of_packing(self):
        noise = hashlib.shake_128(b"noise").digest(BLOCK + 500)              # zlib can't make it smaller
        files = {"tsu.xpps": b"island " * 30000, "deep/noise.bin": noise, "empty.txt": b""}
        whole = psarc(files)
        whole += bytes(64)                                                   # the hole before the next file
        cuts = [(300, 0), (len(whole) - 1364, 3), (1000, 0), (64, 254)]
        archive = self.open(dsar(whole, cuts))
        self.assertEqual(sorted(archive.names), sorted(files))
        self.assertEqual({name: archive.read(name) for name in files}, files)
        self.assertEqual(archive.find(r"^deep/"), ["deep/noise.bin"])
        self.assertIn("tsu.xpps", archive)
        self.assertNotIn("iki.xpps", archive)

    def test_other_files(self):
        with self.assertRaises(ValueError):
            self.open(b"PSAR" + bytes(60))
        with self.assertRaises(ValueError):
            self.open(dsar(b"NOPE" + bytes(60), [(64, 0)]))


class Memory:
    """A package written structure by structure; `at` is the place of the next one."""

    def __init__(self):
        self.data = bytearray(0x40)

    def add(self, *parts, line=8):
        self.data += bytes(-len(self.data) % line)
        at = len(self.data)
        self.data += b"".join(parts)
        return at

    def text(self, words):
        return self.add(words.encode("utf-8") + b"\0")

    def put(self, at, kind, *values):
        struct.pack_into("<" + kind, self.data, at, *values)

    def package(self):
        self.add(bytes(64))
        return Package(b"KCAP" + bytes(0x24) + struct.pack("<II", 0x30, len(self.data)) + bytes(self.data))


class Words(unittest.TestCase):
    def test_names_are_numbers(self):
        self.assertEqual(name_hash("ab"), ord("a") * 101 + ord("b"))
        self.assertEqual(name_hash("Rwdtask_L1_TITLE"), name_hash("rwdtask_l1_title"))
        self.assertEqual(name_hash("_name", name_hash("t_sword")), name_hash("t_sword_name"))
        self.assertEqual(name_hash("tgrp_restore_tsushima_rewards"), number("tgrp_restore_tsushima_rewards"))
        self.assertLess(name_hash("x" * 200), 1 << 64)

    def test_language_file(self):
        memory = Memory()
        said = {name_hash("one"): "Go to \uf004Komoda\uf005  Town.", name_hash("two"): "Хайку"}
        rows = [(key, memory.text(words)) for key, words in said.items()]
        head = memory.add(bytes(0x48))
        memory.put(head, "QQQ", head + 0x48, len(rows), head + 0x48 + 16 * len(rows))
        for row in rows:
            memory.add(struct.pack("<QQ", *row))
        found = texts(memory.package())
        self.assertEqual(found, said)
        self.assertEqual(plain(found[name_hash("one")]), "Go to Komoda Town.")

    def test_something_else(self):
        with self.assertRaises(ValueError):
            Package(b"PSAR" + bytes(100))
        with self.assertRaises(ValueError):
            texts(Memory().package())


class Tales(unittest.TestCase):
    def setUp(self):
        self.memory = memory = Memory()
        names = ["g_tales", "m_debt", "t_accept", "t_end_happy", "t_end_sad", "t_trophy_tales", "t_other"]
        self.key = {name: name_hash(name) for name in names}
        listed = [struct.pack("<QQ", self.key[name], memory.text(name)) for name in names]
        root = memory.add(bytes(0x100))
        memory.put(0x30, "Q", root)
        self.root = root
        self.table(Story._NAMES, listed)
        # an outer group and one tale in it: steps 0, 1 and 2
        group = memory.add(struct.pack("<Q4H", self.key["g_tales"], 1, 0, 0xFFFF, 0), bytes(0x50))
        tale = memory.add(struct.pack("<Q4H", self.key["m_debt"], 0, 1, 0, 0), bytes(0x20), struct.pack("<3H", 0, 0, 2),
                          bytes(10), struct.pack("<IIQ8xQ", 7, 2, 111, 222), bytes(16))
        self.table(Story._MISSIONS, [struct.pack("<Q", at) for at in (group, tale)])
        either = self.tree([(1, 1 | 3 << 16, 0), (0x4000E, self.path("g_tales", "m_debt", "t_end_happy"), 2),
                            (0x4000E, self.path("g_tales", "m_debt", "t_end_sad"), 2)])
        both = self.tree([(0, 1 | 3 << 16, 0), (0x4000E, self.path("t_other"), 2), (3, 555, 9)])
        self.table(Story._STEPS, [struct.pack("<Q", at) for at in (
            self.step("t_accept", 0, 1), self.step("t_end_happy", 1, 1, self.adds(888)), self.step("t_end_sad", 2, 1),
            self.step("t_trophy_tales", 3, 0xFFFF, self.condition(2, either), self.condition(1, both)), self.step("t_other", 4, 0xFFFF))])
        lines = memory.add(struct.pack("<Q", 1001), bytes(0x20), struct.pack("<Q", 1002), bytes(0x20))
        self.table(Story._OBJECTIVES, [struct.pack("<HH4xQQ", 0, 0, lines, 2), struct.pack("<HH4xQQ", 0, 2, lines, 1)])
        self.story = Story(memory.package())

    def table(self, place, rows):
        self.memory.put(self.root + place, "QQ", self.memory.add(*rows), len(rows))

    def step(self, name, own, mission, *parts):
        listed = self.memory.add(struct.pack(f"<{len(parts)}Q", *parts)) if parts else 0
        return self.memory.add(struct.pack("<QHH4x", self.key[name], own, mission), bytes(0x28), struct.pack("<QQ", listed, len(parts)))

    def path(self, *names):
        return self.memory.add(struct.pack(f"<Q{len(names)}Q", len(names), *(self.key[name] for name in names)))

    def tree(self, rows):
        return self.memory.add(*(struct.pack("<QQQ", *row) for row in rows))

    def condition(self, needed, tree):
        return self.memory.add(struct.pack("<IIfIQ", 10, 0, needed, 0, tree))

    def adds(self, variable):
        return self.memory.add(struct.pack("<IIQ", 9, 1, variable))

    def test_steps_and_tales(self):
        self.assertEqual([step.path for step in self.story.steps],
                         [("g_tales", "m_debt", "t_accept"), ("g_tales", "m_debt", "t_end_happy"), ("g_tales", "m_debt", "t_end_sad"),
                          ("t_trophy_tales",), ("t_other",)])
        group, tale = self.story.missions
        self.assertEqual((group.path, group.title), (("g_tales",), None))
        self.assertEqual((tale.path, tale.kind, tale.act, tale.title, tale.about, list(tale.steps)),
                         (("g_tales", "m_debt"), 7, 2, 111, 222, [0, 1, 2]))

    def test_objectives_belong_to_one_step(self):
        self.assertEqual([self.story.objective(index) for index in range(3)], [[1001, 1002], [], []])

    def test_either_and_both(self):
        happy, sad = (("step", ("g_tales", "m_debt", name), 2) for name in ("t_end_happy", "t_end_sad"))
        self.assertEqual(self.story.condition(self.story.by_path[("t_trophy_tales",)]),
                         [(2, ("any", [happy, sad])), (1, ("all", [("step", ("t_other",), 2), (">=", 555, 9)]))])
        self.assertEqual(self.story.condition(self.story.steps[0]), [])

    def test_what_adds_to_a_number(self):
        self.assertEqual({key: [step.path[-1] for step in steps] for key, steps in self.story.adding().items()}, {888: ["t_end_happy"]})


def box(memory, width, depth, height):
    """A volume with flat faces: the top and the bottom are enough to be seen from above."""
    corners = [(x * width, y * depth, z * height) for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    loops = [(4, 5, 6, 7, 4), (0, 3, 2, 1, 0)]
    corner_at = memory.add(*(struct.pack("<3f", *corner) for corner in corners))
    edge_at = memory.add(*(struct.pack("<HH", corner, 0) for loop in loops for corner in loop))
    plane_at = memory.add(struct.pack("<8f", 0, 0, 1, 0, 0, 0, -1, 0))
    face_at = memory.add(struct.pack("<6H", 0, 0, 0, 5, 0, 0))
    return struct.pack("<3ff4H4Q", 0, 0, 0, 0, 8, 10, 2, 2, corner_at, edge_at, plane_at, face_at)


class Map(unittest.TestCase):
    def test_outlines(self):
        memory = Memory()
        ball = memory.add(struct.pack("<3ff4H", 0, 0, 0, 50, 0, 0, 0, 0), bytes(32))
        solid = memory.add(box(memory, 10, 20, 5))
        world = World.__new__(World)
        world.package = memory.package()
        half = math.sqrt(.5)
        round_one = world.outline(Placed(1, 0, (2, 1, 3), (0, 0, 0, 1), (100, 200, 300), ball))
        self.assertEqual((round_one.low, round_one.high, len(round_one.rings[0])), (150, 450, 16))
        self.assertAlmostEqual(max(x for x, _ in round_one.rings[0]), 200, 3)
        self.assertAlmostEqual(max(y for _, y in round_one.rings[0]), 250, 3)
        turned = world.outline(Placed(2, 0, (1, 1, 1), (0, 0, half, half), (100, 200, 0), solid))       # a quarter to the left
        self.assertEqual({(round(x), round(y)) for x, y in turned.rings[0]}, {(100, 200), (100, 210), (80, 210), (80, 200)})
        self.assertEqual((len(turned.rings), round(turned.low), round(turned.high)), (1, 0, 5))
        self.assertTrue(inside(turned.rings, 90, 205))
        self.assertFalse(inside(turned.rings, 105, 205))
        self.assertIsNone(world.outline(Placed(3, 0, (1, 1, 1), (0, 0, 0, 1), (0, 0, 0), 0)))

    def test_objects_and_their_parts(self):
        memory = Memory()
        kind = memory.add(bytes(16))
        key, discovery, owner, zone = 1 << 60, (1 << 60) + 1, (1 << 60) + 2, (1 << 60) + 3
        names = memory.add(struct.pack("<Q", discovery))
        listed = memory.add(struct.pack("<QQQ", names, 1, 0))
        text = memory.add(struct.pack("<I", World._TEXT), bytes(0x34), struct.pack("<Q", key))
        found = memory.add(struct.pack("<I", World._LISTS[0]), bytes(0x34), struct.pack("<Q", listed))
        county = memory.add(struct.pack("<I", World._LISTS[0]), bytes(0x34), struct.pack("<Q", listed))
        first = memory.add(struct.pack("<Q", text))
        parts = memory.add(struct.pack("<QQ", 0, first))
        for number_, place in ((7, (1.0, 2.0, 3.0)), (9, (4.0, 5.0, 6.0))):
            memory.add(struct.pack("<QiIQQ16x3fI4f3ffQ", kind, -1, number_, parts if number_ == 7 else 0, 0, 1, 1, 1, 0, 0, 0, 0, 1, *place, 1, 0))
        memory.add(struct.pack("<9Q", zone, 5, text, zone, 6, found, owner, name_hash("prefecture"), county))
        world = World(memory.package())
        self.assertEqual({key_: item.at for key_, item in world.kinds[0].items()}, {7: (1, 2, 3), 9: (4, 5, 6)})
        self.assertEqual(world.parts(world.kinds[0][7])[:2], [("text", key), ("names", [discovery])])
        self.assertEqual(world.parts(world.kinds[0][9]), [])


if __name__ == "__main__":
    unittest.main()


def test_constructor_failures_close_stream_and_context_owns_success(tmp_path, monkeypatch):
    import io
    import pytest
    import sucker_punch as mod
    raw = dsar(psarc({}), [(len(psarc({})), 0)])
    # Both early validation and late/truncated metadata failures.
    for bad in (b"invalid", raw[:8], dsar(bytes(32), [(32, 0)])):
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
            assert not found._blocks._file.closed
            raise RuntimeError('caller failed')
    assert stream.closed
    found.close()  # Idempotent release.


def test_game_context_closes_cached_archives_on_failure(tmp_path):
    import sucker_punch as mod
    import pytest
    from unittest.mock import Mock
    archive = Mock()
    with pytest.raises(RuntimeError):
        with mod.Game(tmp_path) as game:
            game._open['t'] = archive
            raise RuntimeError('caller failed')
    archive.close.assert_called_once()
    game.close()
    archive.close.assert_called_once()
