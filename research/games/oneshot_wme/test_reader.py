"""Synthetic tests for OneShot: World Machine Edition (2915460) research blueprint."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader
import tables


class OneShotWmeBlueprintTests(unittest.TestCase):
    def test_corrupt_optional_perma_data_preserves_main_save(self) -> None:
        valid = b'{"tileMapSaveData":{"currentMap":67},"inventoryData":[true,false],"flagData":[0,0,0,0,0,0,0,0]}'
        bad_values = (b"", b"\xff", b'{"permaVarData":[0,NaN]}',
                      b'{"permaVarData":[0,Infinity]}', b'{"permaVarData":[0,-Infinity]}',
                      b'{"permaVarData":[0,1e999]}', b"[" * 2000 + b"]" * 2000,
                      b'{"permaVarData":[0,-1]}', b'{"permaVarData":[0,100001]}',
                      b'{"permaVarData":[0,true]}', b"x" * 256)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save.dat").write_bytes(valid)
            for bad in bad_values:
                with self.subTest(prefix=bad[:32]):
                    (root / "p-settings.dat").write_bytes(bad)
                    with patch.object(reader, "MAX_BYTES", 128):
                        card = reader.read(root)
                    self.assertEqual(card["progress"]["current_map"], 67)
                    self.assertEqual(card["progress"]["inventory_count"], 1)
                    self.assertNotIn("times_cleared", card["progress"])
                    self.assertEqual(card["facts"], [])

    def test_optional_parser_recursion_error_is_isolated(self) -> None:
        main = {"tileMapSaveData": {"currentMap": 7}, "inventoryData": [], "flagData": []}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save.dat").write_text("{}", encoding="utf-8")
            (root / "p-settings.dat").write_text("{}", encoding="utf-8")
            with patch.object(reader, "parse_json_safe", side_effect=[main, RecursionError()]):
                self.assertEqual(reader.read(root)["progress"]["current_map"], 7)

    def test_invalid_main_numbers_remain_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "save.dat"
            for value in (-1, 10001, True, float("nan"), float("inf")):
                obj = {"tileMapSaveData": {"currentMap": value}, "inventoryData": [], "flagData": []}
                path.write_text(json.dumps(obj), encoding="utf-8")
                self.assertEqual(reader.read(path)["progress"], {})

    def test_decodes_json_save_and_redacts_player_name(self) -> None:
        words = [0] * 8
        words[401 // 64] |= 1 << (401 % 64)  # 1 wallpaper
        words[426 // 64] |= 1 << (426 % 64)  # 1 friend
        words[461 // 64] |= 1 << (461 % 64)  # 1 theme
        save_obj = {
            "version": 1,
            "playerName": "PRIVATE_PLAYER",
            "tileMapSaveData": {"currentMap": 67},
            "inventoryData": [True, False, True, True],
            "flagData": words,
            "varData": [0] * 10,
        }
        perma_obj = {"playerName": "PRIVATE_PLAYER", "permaFlagData": [0], "permaVarData": [0, 2]}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "save.dat").write_text(json.dumps(save_obj), encoding="utf-8")
            (p / "p-settings.dat").write_text(json.dumps(perma_obj), encoding="utf-8")
            card = reader.read(p)
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["proven"], [])
            self.assertEqual(card["progress"]["current_map"], 67)
            self.assertEqual(card["progress"]["inventory_count"], 3)
            self.assertEqual(card["progress"]["wallpapers_unlocked"], 1)
            self.assertEqual(card["progress"]["friends_unlocked"], 1)
            self.assertEqual(card["progress"]["themes_unlocked"], 1)
            self.assertEqual(card["progress"]["times_cleared"], 2)
            self.assertNotIn("PRIVATE_PLAYER", json.dumps(card))

    def test_po_table_generator_synthetic(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            g = Path(td) / "game"
            (g / "gamedata/loc/ru").mkdir(parents=True)
            (g / "gamedata/oneshot_map_names.json").write_text('{"map_names":[{"id":67,"name":"Burial Grounds"}]}', encoding="utf-8")
            (g / "gamedata/oneshot_map_zone_names.json").write_text('{"Blue":"The Barrens",}', encoding="utf-8")
            (g / "gamedata/loc/ru/map_name_strs.po").write_text('msgid "67=Burial Grounds"\nmsgstr "Погост"\n', encoding="utf-8")
            (g / "gamedata/loc/ru/map_zone_name_strs.po").write_text('msgid "Blue=The Barrens"\nmsgstr "Пустошь"\n', encoding="utf-8")
            out = Path(td) / "out"
            gen = tables.generate(g, out)
            self.assertIn("en", gen)
            self.assertIn("ru", gen)
            ru_strings = json.loads(gen["ru"].read_text("utf-8"))["strings"]
            self.assertEqual(ru_strings["map.67"], "Погост")
            self.assertEqual(ru_strings["zone.Blue"], "Пустошь")


if __name__ == "__main__":
    unittest.main()
