"""Synthetic tests for Life is Strange: Reunion (2624870) research blueprint."""
from __future__ import annotations

from pathlib import Path
import os
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader


class LisReunionBlueprintTests(unittest.TestCase):
    def test_corrupt_newest_slot_does_not_shadow_valid_older_header(self) -> None:
        valid = b"GVAS" + struct.pack("<II", 3, 522) + bytes(40)
        for bad in (b"", valid[:8], b"corrupt", b"x" * 100):
            with self.subTest(size=len(bad)), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                old, new = root / "SaveSlot_1.sav", root / "SaveSlot_2.sav"
                old.write_bytes(valid)
                new.write_bytes(bad)
                os.utime(old, (10, 10))
                os.utime(new, (20, 20))
                with patch.object(reader, "MAX_BYTES", 64):
                    self.assertEqual(reader.find(root), old)
                    self.assertEqual(reader.read(root)["progress"]["gvas_version"], 3)
                    self.assertEqual(reader.read(new)["progress"], {})

    def test_proton_discovery_uses_appid_and_relative_documents_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            user = Path(td) / "pfx/drive_c/users/steamuser"
            folder = user / "Documents/My Games/LifeisStrangeReunion/Steam/Saved"
            folder.mkdir(parents=True)
            slot = folder / "SaveSlot_1.sav"
            slot.write_bytes(b"GVAS" + struct.pack("<II", 3, 522) + bytes(40))
            with patch.object(reader, "documents_dirs", return_value=[]), patch.object(reader, "proton_user", return_value=[user]) as helper:
                self.assertEqual(reader.find(), slot)
                helper.assert_called_once_with(2624870)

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
