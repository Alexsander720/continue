"""Synthetic unit tests for Fran Bow (362680) research blueprint."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader


class FranBowBlueprintTests(unittest.TestCase):
    def test_unity_adventure_creator_savj(self) -> None:
        savj = json.dumps({
            "mainData": {"currentScene": 14, "currentSceneName": "Ch2_House"},
            "playerData": [{"inventoryData": "1:1|4:1|9:1"}],
        }) + "|ROOMDELIMITER|{}"
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "FranBow_0.savj"
            f.write_text(savj, encoding="utf-8")
            card = reader.read(Path(td))
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["progress"]["scene_name"], "Ch2_House")
            self.assertEqual(card["progress"]["inventory_items"], 3)

    def test_classic_gamemaker_ini(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "Data.ini"
            f.write_text('[Save]\nchapter="3"\nroom="42"\n', encoding="utf-8")
            card = reader.read(f)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["progress"]["chapter"], 3)
            self.assertEqual(card["progress"]["room"], 42)


if __name__ == "__main__":
    unittest.main()
