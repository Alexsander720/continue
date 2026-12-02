"""Synthetic CI tests for the Hades reader — no real saves required.

All tests build in-memory luabins blobs using the same wire format the game
writes (confirmed from Hades/Content/Scripts/Main.lua line 1035).  Golden
values are defined here, not copied from the reader's output.

Luabins wire format (all little-endian):
  0x00 NIL | 0x01 FALSE | 0x02 TRUE
  0x03 NUMBER <f64> | 0x04 STRING <u32 len><bytes> | 0x05 TABLE <u32 count><kv…>
"""
import os
import struct
import tempfile
import unittest
from pathlib import Path

import reader as hades_reader
from reader import read

HERE = Path(__file__).resolve().parent / "stages"
HAS_LOCAL_STAGES = any(HERE.glob("stage*"))


# ---------------------------------------------------------------------------
# luabins builder helpers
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
    """Build a minimal valid Profile*.sav blob with the given counts."""
    run_history_pairs = []
    for i in range(1, run_count + 1):
        cleared = i <= clear_count
        run_pairs = [
            (_string("Cleared"), _true() if cleared else _false()),
            (_string("Seed"), _number(i * 100.0)),
        ]
        run_history_pairs.append((_number(float(i)), _table(run_pairs)))

    game_state_pairs = [
        (_string("RunHistory"), _table(run_history_pairs)),
        (_string("Resources"), _table([])),
    ]

    root_pairs = [
        (_string("GameState"), _table(game_state_pairs)),
        (_string("CurrentRun"), _nil()),
    ]
    return _table(root_pairs)


def _write_save(directory: Path, name: str, data: bytes) -> Path:
    p = directory / name
    p.write_bytes(data)
    return p


# ---------------------------------------------------------------------------
# Tests with no local saves (synthetic CI)
# ---------------------------------------------------------------------------

class LuabinsDecoderTests(unittest.TestCase):
    def test_nil_value(self):
        from reader import _decode
        root = _decode(_table([(_string("x"), _nil())]))
        self.assertIsNone(root["x"])

    def test_bool_values(self):
        from reader import _decode
        root = _decode(_table([
            (_string("a"), _true()),
            (_string("b"), _false()),
        ]))
        self.assertIs(root["a"], True)
        self.assertIs(root["b"], False)

    def test_number_value(self):
        from reader import _decode
        root = _decode(_table([(_string("n"), _number(42.5))]))
        self.assertAlmostEqual(root["n"], 42.5)

    def test_string_value(self):
        from reader import _decode
        root = _decode(_table([(_string("s"), _string("Tartarus"))]))
        self.assertEqual(root["s"], "Tartarus")

    def test_nested_table(self):
        from reader import _decode
        inner = _table([(_string("k"), _number(7.0))])
        root = _decode(_table([(_string("outer"), inner)]))
        self.assertAlmostEqual(root["outer"]["k"], 7.0)

    def test_zero_run_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(0, 0))
            card = read(p)
            self.assertEqual(card["progress"]["run_count"], 0)
            self.assertEqual(card["progress"]["clear_count"], 0)

    def test_nonzero_run_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(5, 2))
            card = read(p)
            self.assertEqual(card["progress"]["run_count"], 5)
            self.assertEqual(card["progress"]["clear_count"], 2)

    def test_run_count_in_unproven(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(3, 1))
            card = read(p)
            self.assertIn("run_count", card["unproven"])
            self.assertIn("clear_count", card["unproven"])
            self.assertEqual(card["proven"], [])
            self.assertEqual(card["facts"], [])

    def test_no_facts_shown_while_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(10, 3))
            card = read(p)
            self.assertEqual(card["facts"], [])
            self.assertIsNone(card["place"])

    def test_directory_picks_newest_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            p1 = _write_save(d, "Profile1.sav", _make_save(2, 0))
            p2 = _write_save(d, "Profile2.sav", _make_save(7, 3))
            os.utime(p1, (1700000100, 1700000100))
            os.utime(p2, (1700000900, 1700000900))
            card = read(tmp)
            self.assertEqual(card["progress"]["run_count"], 7)

    def test_missing_game_state_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = _table([(_string("SomeOtherKey"), _number(1.0))])
            p = _write_save(Path(tmp), "Profile1.sav", data)
            card = read(p)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["progress"], {})

    def test_nonexistent_path_returns_empty(self):
        card = read(HERE / "does_not_exist.sav")
        self.assertEqual(card["facts"], [])
        self.assertEqual(card["progress"], {})

    def test_oversized_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "Profile1.sav"
            big.write_bytes(b"\x00" * (64 * 1024 * 1024 + 1))
            card = read(big)
            self.assertEqual(card["facts"], [])

    def test_symlink_is_rejected(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            real = _write_save(d, "real.sav", _make_save(3, 1))
            link = d / "Profile1.sav"
            try:
                os.symlink(real, link)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not supported")
            card = read(link)
            self.assertEqual(card["facts"], [])

    def test_truncated_save_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = _make_save(5, 2)[:20]
            p = _write_save(Path(tmp), "Profile1.sav", data)
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_wrong_magic_returns_empty(self):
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
                val = str(fact.get("value", ""))
                for ch in val:
                    self.assertFalse(
                        "Ѐ" <= ch <= "ӿ",
                        f"Cyrillic leak in EN fact value: {val!r}",
                    )

    def test_all_returned_values_are_json_serializable(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", _make_save(4, 2))
            card = read(p)
            json.dumps(card)

    def test_nesting_depth_too_deep_returns_empty(self):
        def deeply_nested(depth):
            if depth == 0:
                return _number(1.0)
            return _table([(_string("x"), deeply_nested(depth - 1))])

        with tempfile.TemporaryDirectory() as tmp:
            p = _write_save(Path(tmp), "Profile1.sav", deeply_nested(70))
            card = read(p)
            self.assertEqual(card["facts"], [])


def _hades_game_dir() -> Path | None:
    """Return the Hades game dir if present; set HADES_GAME_DIR to override."""
    import os
    env = os.environ.get("HADES_GAME_DIR", "")
    if env:
        p = Path(env)
        return p if p.is_dir() else None
    # Probe common installations without hard-coding drive letters
    for base_env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "PROGRAMDATA"):
        b = os.environ.get(base_env, "")
        if b:
            probe = Path(b) / "Steam" / "steamapps" / "common" / "Hades"
            if (probe / "Content").is_dir():
                return probe
    return None


class TablesTests(unittest.TestCase):
    def test_build_table_en(self):
        import tables as hades_tables
        game_dir = _hades_game_dir()
        if game_dir is None or not (game_dir / "Content/Game/Text/en/HelpText.en.sjson").is_file():
            self.skipTest("Hades game files not present (set HADES_GAME_DIR)")
        table = hades_tables.build_table(game_dir, "en")
        self.assertEqual(table["lang"], "en")
        self.assertIn("Tartarus", table["biomes"])
        self.assertEqual(table["biomes"]["Tartarus"], "Tartarus")
        self.assertIn("SwordWeapon", table["weapons"])
        self.assertEqual(table["weapons"]["SwordWeapon"], "Stygian Blade")

    def test_build_table_ru(self):
        import tables as hades_tables
        game_dir = _hades_game_dir()
        if game_dir is None or not (game_dir / "Content/Game/Text/ru/HelpText.ru.sjson").is_file():
            self.skipTest("Hades game files not present (set HADES_GAME_DIR)")
        table = hades_tables.build_table(game_dir, "ru")
        self.assertEqual(table["lang"], "ru")
        self.assertIn("Tartarus", table["biomes"])
        self.assertEqual(table["biomes"]["Tartarus"], "Тартар")
        self.assertIn("SwordWeapon", table["weapons"])
        self.assertEqual(table["weapons"]["SwordWeapon"], "Стигийский клинок")

    def test_no_cyrillic_in_non_cyrillic_langs(self):
        import tables as hades_tables
        game_dir = _hades_game_dir()
        if game_dir is None or not (game_dir / "Content").is_dir():
            self.skipTest("Hades game files not present (set HADES_GAME_DIR)")
        for lang in ("en", "de", "es", "pt-BR", "zh-CN"):
            path = game_dir / "Content/Game/Text" / lang / f"HelpText.{lang}.sjson"
            if not path.is_file():
                continue
            table = hades_tables.build_table(game_dir, lang)
            for section in ("biomes", "weapons"):
                for key, val in table[section].items():
                    for ch in val:
                        self.assertFalse(
                            "Ѐ" <= ch <= "ӿ",
                            f"Cyrillic in {lang}/{section}/{key}: {val!r}",
                        )


@unittest.skipUnless(HAS_LOCAL_STAGES, "local proof stages not checked in")
class LocalStageTests(unittest.TestCase):
    def test_stage_values_increase(self):
        stages = sorted(HERE.glob("stage*"))
        counts = [read(s)["progress"]["run_count"] for s in stages]
        self.assertTrue(all(isinstance(c, int) for c in counts))
        self.assertEqual(counts, sorted(counts))

    def test_clear_count_non_decreasing(self):
        stages = sorted(HERE.glob("stage*"))
        clears = [read(s)["progress"]["clear_count"] for s in stages]
        for a, b in zip(clears, clears[1:]):
            self.assertLessEqual(a, b)


if __name__ == "__main__":
    unittest.main()
