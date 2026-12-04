"""Synthetic tests for Life is Strange: Reunion (2624870) research blueprint."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader


class LisReunionBlueprintTests(unittest.TestCase):
    def test_ignores_preferences_sav_and_reads_slot_gvas_header(self) -> None:
        gvas = b"GVAS" + struct.pack("<II", 3, 522) + b"\x00" * 40
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "Preferences.sav").write_bytes(gvas)
            self.assertEqual(reader.read(p)["progress"], {})
            (p / "SaveSlot_1.sav").write_bytes(gvas)
            card = reader.read(p)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["progress"]["gvas_version"], 3)


if __name__ == "__main__":
    unittest.main()
