"""Synthetic CI tests for the Hades II reader — no real saves required.

Builds in-memory luabins blobs (raw and LZ4-framed) matching the formats
described in reader.py and confirmed from SaveLogic.lua.

LZ4 frame format tested:
  magic(4) + FLG(1) + BD(1) + header-checksum(1) + blocks + end-mark(4)
  Each block: block-size(4) + block-data
  MSB of block-size = 0 means compressed.
"""
import os
import struct
import tempfile
import unittest
from pathlib import Path

import reader as h2_reader
from reader import read, _lz4_decompress_block, _lz4_decompress_frame, LZ4_FRAME_MAGIC

HERE = Path(__file__).resolve().parent / "stages"
HAS_LOCAL_STAGES = any(HERE.glob("stage*"))


# ---------------------------------------------------------------------------
# luabins builder (same wire format as Hades 1)
# ---------------------------------------------------------------------------

def _nil() -> bytes:
    return b"\x00"

def _false() -> bytes:
    return b"\x01"

def _true() -> bytes:
    return b"\x02"

def _number(v: float) -> bytes:
    return b"\x03" + struct.pack("<d", v)

def _string(s: str) -> bytes:
    enc = s.encode("utf-8")
    return b"\x04" + struct.pack("<I", len(enc)) + enc

def _table(pairs: list) -> bytes:
    body = b"".join(k + v for k, v in pairs)
    return b"\x05" + struct.pack("<I", len(pairs)) + body


def _make_save(run_count: int, clear_count: int) -> bytes:
    run_history_pairs = []
    for i in range(1, run_count + 1):
        cleared = i <= clear_count
        run_pairs = [
            (_string("Cleared"), _true() if cleared else _false()),
            (_string("Seed"), _number(i * 1000.0)),
        ]
        run_history_pairs.append((_number(float(i)), _table(run_pairs)))

    cache_pairs = [
        (_string("RunHistory"), _table(run_history_pairs)),
        (_string("CompletedRunsCache"), _number(float(run_count))),
        (_string("ClearedRunsCache"), _number(float(clear_count))),
        (_string("Resources"), _table([])),
    ]
    root_pairs = [
        (_string("GameState"), _table(cache_pairs)),
        (_string("CurrentRun"), _nil()),
    ]
    return _table(root_pairs)


# ---------------------------------------------------------------------------
# Minimal LZ4 frame builder (for testing the frame decoder)
# ---------------------------------------------------------------------------

def _lz4_frame_wrap(payload: bytes) -> bytes:
    """Wrap payload in an uncompressed LZ4 frame (each block stored as-is)."""
    BLOCK_SIZE = 65536
    out = bytearray()
    out += struct.pack("<I", LZ4_FRAME_MAGIC)
    flg = (1 << 6) | (1 << 5)  # version=1, B.Indep=1
    out += bytes([flg, 0x70, 0x00])  # FLG, BD (64 KB), header checksum placeholder
    pos = 0
    while pos < len(payload):
        chunk = payload[pos:pos + BLOCK_SIZE]
        out += struct.pack("<I", len(chunk) | 0x80000000)  # uncompressed block
        out += chunk
        pos += BLOCK_SIZE
    out += struct.pack("<I", 0)  # end mark
    return bytes(out)


def _write_save(directory: Path, name: str, data: bytes) -> Path:
    p = directory / name
    p.write_bytes(data)
    return p


# ---------------------------------------------------------------------------
# LZ4 decompressor unit tests
# ---------------------------------------------------------------------------

class LZ4DecompressorTests(unittest.TestCase):
    def test_empty_block(self):
        result = _lz4_decompress_block(b"")
        self.assertEqual(result, b"")

    def test_literal_only_block(self):
        payload = b"Hello, Hades II!"
        lit_len = len(payload)
        if lit_len < 15:
            token = bytes([lit_len << 4])
        else:
            token = b"\xf0" + bytes([lit_len - 15])
        block = token + payload
        self.assertEqual(_lz4_decompress_block(block), payload)

    def test_lz4_frame_uncompressed(self):
        payload = b"GameState.RunHistory" * 100
        framed = _lz4_frame_wrap(payload)
        result = _lz4_decompress_frame(framed)
        self.assertEqual(result, payload)

    def test_lz4_frame_wrong_magic_raises(self):
        with self.assertRaises(ValueError):
            _lz4_decompress_frame(b"\xff\xff\xff\xff" + b"\x00" * 20)


# ---------------------------------------------------------------------------
# Reader tests: raw luabins saves
# ---------------------------------------------------------------------------

class RawLuabinsTests(unittest.TestCase):
    def test_zero_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(0, 0))
            card = read(p)
            self.assertEqual(card["progress"]["run_count"], 0)
            self.assertEqual(card["progress"]["clear_count"], 0)

    def test_nonzero_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(8, 3))
            card = read(p)
            self.assertEqual(card["progress"]["run_count"], 8)
            self.assertEqual(card["progress"]["clear_count"], 3)

    def test_no_facts_while_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(5, 1))
            card = read(p)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["proven"], [])
            self.assertIsNone(card["place"])

    def test_fields_in_unproven(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(4, 2))
            card = read(p)
            self.assertIn("run_count", card["unproven"])
            self.assertIn("clear_count", card["unproven"])

    def test_directory_picks_newest(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            p1 = _write_save(d, "Profile1.sav", _make_save(2, 0))
            p2 = _write_save(d, "Profile2.sav", _make_save(9, 4))
            os.utime(p1, (1700000100, 1700000100))
            os.utime(p2, (1700000900, 1700000900))
            card = read(tmp)
            self.assertEqual(card["progress"]["run_count"], 9)

    def test_missing_game_state_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = _table([(_string("OtherKey"), _number(1.0))])
            p = _write_save(Path(tmp), "Profile1.sav", data)
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_nonexistent_path_returns_empty(self):
        card = read(HERE / "does_not_exist.sav")
        self.assertEqual(card["facts"], [])

    def test_oversized_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "Profile1.sav"
            big.write_bytes(b"\x00" * (64 * 1024 * 1024 + 1))
            card = read(big)
            self.assertEqual(card["facts"], [])

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            real = _write_save(d, "real.sav", _make_save(2, 1))
            link = d / "Profile1.sav"
            try:
                os.symlink(real, link)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not supported")
            card = read(link)
            self.assertEqual(card["facts"], [])

    def test_truncated_save_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = _make_save(3, 1)[:20]
            p = _write_save(Path(tmp), "Profile1.sav", data)
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_bad_magic_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", b"\xff\xfe" + b"\x00" * 50)
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_empty_file_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", b"")
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_no_cyrillic_in_en_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(3, 1))
            card = read(p)
            for fact in card.get("facts", []):
                for ch in str(fact.get("value", "")):
                    self.assertFalse("Ѐ" <= ch <= "ӿ")

    def test_all_values_json_serializable(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(5, 2))
            card = read(p)
            json.dumps(card)


# ---------------------------------------------------------------------------
# Reader tests: LZ4-framed saves
# ---------------------------------------------------------------------------

class LZ4FramedSaveTests(unittest.TestCase):
    def test_lz4_framed_save_decoded(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = _make_save(6, 2)
            framed = _lz4_frame_wrap(raw)
            p = _write_save(Path(tmp), "Profile1.sav", framed)
            card = read(p)
            self.assertEqual(card["progress"]["run_count"], 6)
            self.assertEqual(card["progress"]["clear_count"], 2)

    def test_lz4_framed_zero_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            framed = _lz4_frame_wrap(_make_save(0, 0))
            p = _write_save(Path(tmp), "Profile1.sav", framed)
            card = read(p)
            self.assertEqual(card["progress"]["run_count"], 0)

    def test_lz4_framed_still_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            framed = _lz4_frame_wrap(_make_save(10, 5))
            p = _write_save(Path(tmp), "Profile1.sav", framed)
            card = read(p)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["proven"], [])

    def test_truncated_lz4_frame_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            framed = _lz4_frame_wrap(_make_save(3, 1))[:30]
            p = _write_save(Path(tmp), "Profile1.sav", framed)
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_lz4_frame_wrong_magic_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = b"\x04\x22\x4d\x18" + b"\x00" * 50
            p = _write_save(Path(tmp), "Profile1.sav", data)
            card = read(p)
            self.assertEqual(card["facts"], [])


# ---------------------------------------------------------------------------
# Tables tests
# ---------------------------------------------------------------------------

def _hades2_game_dir() -> Path | None:
    """Return the Hades II game dir if present; set HADES2_GAME_DIR to override."""
    import os
    env = os.environ.get("HADES2_GAME_DIR", "")
    if env:
        p = Path(env)
        return p if p.is_dir() else None
    for base_env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "PROGRAMDATA"):
        b = os.environ.get(base_env, "")
        if b:
            probe = Path(b) / "Steam" / "steamapps" / "common" / "Hades II"
            if (probe / "Content").is_dir():
                return probe
    return None


class TablesTests(unittest.TestCase):
    def test_build_table_en(self):
        import tables as h2_tables
        game_dir = _hades2_game_dir()
        if game_dir is None or not (game_dir / "Content/Game/Text/en/HelpText.en.sjson").is_file():
            self.skipTest("Hades II game files not present (set HADES2_GAME_DIR)")
        table = h2_tables.build_table(game_dir, "en")
        self.assertEqual(table["lang"], "en")
        self.assertEqual(table["biomes"]["BiomeF"], "Erebus")
        self.assertEqual(table["biomes"]["BiomeG"], "Oceanus")
        self.assertEqual(table["weapons"]["Staff"], "The Witch's Staff")
        self.assertEqual(table["weapons"]["Axe"], "The Moonstone Axe")

    def test_build_table_ru(self):
        import tables as h2_tables
        game_dir = _hades2_game_dir()
        if game_dir is None or not (game_dir / "Content/Game/Text/ru/HelpText.ru.sjson").is_file():
            self.skipTest("Hades II game files not present (set HADES2_GAME_DIR)")
        table = h2_tables.build_table(game_dir, "ru")
        self.assertEqual(table["biomes"]["BiomeF"], "Эреб")
        self.assertEqual(table["weapons"]["Staff"], "Колдовской посох")

    def test_build_table_uk(self):
        import tables as h2_tables
        game_dir = _hades2_game_dir()
        if game_dir is None or not (game_dir / "Content/Game/Text/uk/HelpText.uk.sjson").is_file():
            self.skipTest("Hades II game files not present (set HADES2_GAME_DIR)")
        table = h2_tables.build_table(game_dir, "uk")
        self.assertEqual(table["biomes"]["BiomeF"], "Ереб")
        self.assertEqual(table["weapons"]["Staff"], "Відьомський посох")

    def test_no_cyrillic_in_non_cyrillic_langs(self):
        import tables as h2_tables
        game_dir = _hades2_game_dir()
        if game_dir is None or not (game_dir / "Content").is_dir():
            self.skipTest("Hades II game files not present (set HADES2_GAME_DIR)")
        for lang in ("en", "de", "es", "pt-BR", "zh-CN"):
            path = game_dir / "Content/Game/Text" / lang / f"HelpText.{lang}.sjson"
            if not path.is_file():
                continue
            table = h2_tables.build_table(game_dir, lang)
            for section in ("biomes", "weapons"):
                for key, val in table[section].items():
                    for ch in val:
                        self.assertFalse(
                            "Ѐ" <= ch <= "ӿ",
                            f"Cyrillic in {lang}/{section}/{key}: {val!r}",
                        )


@unittest.skipUnless(HAS_LOCAL_STAGES, "local proof stages not checked in")
class LocalStageTests(unittest.TestCase):
    def test_stage_run_counts_increase(self):
        stages = sorted(HERE.glob("stage*"))
        counts = [read(s)["progress"]["run_count"] for s in stages]
        self.assertTrue(all(isinstance(c, int) for c in counts))
        self.assertEqual(counts, sorted(counts))

    def test_clear_counts_non_decreasing(self):
        stages = sorted(HERE.glob("stage*"))
        clears = [read(s)["progress"]["clear_count"] for s in stages]
        for a, b in zip(clears, clears[1:]):
            self.assertLessEqual(a, b)


if __name__ == "__main__":
    unittest.main()
