"""Synthetic CI tests for the Cyberpunk 2077 reader — no real saves required.

Builds in-memory metadata.9.json files with known field values, then verifies
the reader decodes them correctly and keeps all facts hidden (BLOCKED).

Field names used here come from r6/cache/final.redscripts binary:
  saveVersion (offset 263939), gameVersion (263951), playTime (1784979),
  difficulty (135557), Nomad (10685), StreetKid (10706), Corpo (10664).
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

import reader as cp_reader
from reader import read

HERE = Path(__file__).resolve().parent / "stages"
HAS_LOCAL_STAGES = any(HERE.glob("stage*"))


def _write_meta(directory: Path, slot_name: str, meta: dict) -> Path:
    slot = directory / slot_name
    slot.mkdir(exist_ok=True)
    path = slot / "metadata.9.json"
    path.write_text(json.dumps(meta), encoding="utf-8")
    return path


def _make_meta(
    play_time: float = 3600.0,
    save_version: int = 194,
    game_version: str = "2.01",
    difficulty: str = "Normal",
    life_path: str = "Nomad",
) -> dict:
    return {
        "playTime": play_time,
        "saveVersion": save_version,
        "gameVersion": game_version,
        "difficulty": difficulty,
        "lifePath": life_path,
    }


class MetadataDecoderTests(unittest.TestCase):
    def test_basic_decode(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(7200.0, 194, "2.01", "Normal", "Nomad"))
            card = read(p)
            self.assertAlmostEqual(card["progress"]["play_time"], 7200.0)
            self.assertEqual(card["progress"]["save_version"], 194)
            self.assertEqual(card["progress"]["game_version"], "2.01")
            self.assertEqual(card["progress"]["difficulty"], "Normal")
            self.assertEqual(card["progress"]["life_path"], "Nomad")

    def test_all_lifepaths(self):
        for lp in ("Nomad", "StreetKid", "Corpo"):
            with tempfile.TemporaryDirectory() as tmp:
                p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(life_path=lp))
                card = read(p)
                self.assertEqual(card["progress"]["life_path"], lp, f"Failed for {lp!r}")

    def test_all_difficulties(self):
        for diff in ("Easy", "Normal", "Hard", "VeryHard"):
            with tempfile.TemporaryDirectory() as tmp:
                p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(difficulty=diff))
                card = read(p)
                self.assertEqual(card["progress"]["difficulty"], diff, f"Failed for {diff!r}")

    def test_unknown_difficulty_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(difficulty="Custom"))
            card = read(p)
            self.assertIsNone(card["progress"]["difficulty"])

    def test_unknown_lifepath_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(life_path="Unknown"))
            card = read(p)
            self.assertIsNone(card["progress"]["life_path"])

    def test_no_facts_while_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(7200.0))
            card = read(p)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["proven"], [])
            self.assertIsNone(card["place"])

    def test_known_fields_in_unproven(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(7200.0, 194, "2.01", "Hard", "Corpo"))
            card = read(p)
            self.assertIn("play_time", card["unproven"])
            self.assertIn("difficulty", card["unproven"])
            self.assertIn("life_path", card["unproven"])

    def test_directory_scan_finds_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            p1 = _write_meta(d, "AutoSave-0", _make_meta(1000.0))
            p2 = _write_meta(d, "ManualSave-0", _make_meta(5000.0))
            os.utime(p1, (1700000100, 1700000100))
            os.utime(p2, (1700000900, 1700000900))
            card = read(tmp)
            self.assertAlmostEqual(card["progress"]["play_time"], 5000.0)

    def test_nonexistent_path_returns_empty(self):
        card = read(HERE / "does_not_exist")
        self.assertEqual(card["facts"], [])
        self.assertEqual(card["progress"], {})

    def test_oversized_meta_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "metadata.9.json"
            p.write_bytes(b"x" * (64 * 1024 + 1))
            card = read(p)
            self.assertEqual(card["facts"], [])

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            real = _write_meta(d, "ManualSave-0", _make_meta(3600.0))
            link = d / "metadata.9.json"
            try:
                os.symlink(real, link)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not supported")
            card = read(link)
            self.assertEqual(card["facts"], [])

    def test_malformed_json_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "ManualSave-0"
            slot.mkdir()
            (slot / "metadata.9.json").write_text("{not valid json", encoding="utf-8")
            card = read(slot)
            self.assertEqual(card["facts"], [])

    def test_json_array_at_root_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "ManualSave-0"
            slot.mkdir()
            (slot / "metadata.9.json").write_text("[1,2,3]", encoding="utf-8")
            card = read(slot)
            self.assertEqual(card["facts"], [])

    def test_bool_play_time_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = _make_meta()
            meta["playTime"] = True
            p = _write_meta(Path(tmp), "ManualSave-0", meta)
            card = read(p)
            self.assertIsNone(card["progress"]["play_time"])

    def test_no_cyrillic_in_en_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta(3600.0, 194, "2.01", "Normal", "Nomad"))
            card = read(p)
            for fact in card.get("facts", []):
                for ch in str(fact.get("value", "")):
                    self.assertFalse("Ѐ" <= ch <= "ӿ", f"Cyrillic leak in EN fact: {fact!r}")

    def test_all_values_json_serializable(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_meta(Path(tmp), "ManualSave-0", _make_meta())
            card = read(p)
            json.dumps(card)

    def test_missing_optional_fields_handled(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "ManualSave-0"
            slot.mkdir()
            (slot / "metadata.9.json").write_text(
                json.dumps({"saveVersion": 194}),
                encoding="utf-8",
            )
            card = read(slot)
            self.assertEqual(card["progress"]["save_version"], 194)
            self.assertIsNone(card["progress"]["play_time"])
            self.assertIsNone(card["progress"]["difficulty"])
            self.assertIsNone(card["progress"]["life_path"])

    def test_no_facts_when_all_fields_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "ManualSave-0"
            slot.mkdir()
            (slot / "metadata.9.json").write_text("{}", encoding="utf-8")
            card = read(slot)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["unproven"], [])


@unittest.skipUnless(HAS_LOCAL_STAGES, "local proof stages not checked in")
class LocalStageTests(unittest.TestCase):
    def test_play_time_increases(self):
        stages = sorted(HERE.glob("stage*"))
        times = [read(s)["progress"]["play_time"] for s in stages]
        self.assertTrue(all(isinstance(t, float) for t in times))
        self.assertEqual(times, sorted(times))

    def test_life_path_constant(self):
        stages = sorted(HERE.glob("stage*"))
        paths = [read(s)["progress"]["life_path"] for s in stages]
        self.assertEqual(len(set(paths)), 1, f"LifePath changed across stages: {paths}")


if __name__ == "__main__":
    unittest.main()
