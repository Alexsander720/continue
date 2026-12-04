"""Unit and optional stage tests for Ghost of Tsushima DIRECTOR'S CUT (2215430)."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves.ghost_of_tsushima import read

STAGES_DIR = Path(__file__).resolve().parent / "stages"


def build_synthetic_got_sav(*, tier: int = 3, unlocked_slots: int = 4, supplies: int = 520, flowers: int = 18) -> bytes:
    body = bytearray(512)
    body.extend(b"\x04\x00\x00\x00\x07\x00\x00\x00Izuhara\x00\x08\x00\x00\x00Toyotama\x00\x09\x00\x00\x00Kamiagata\x00\x03\x00\x00\x00Iki\x00")
    body.extend(b"\x00" * 512)
    for i in range(1, 7):
        key = f"ArmorAcc{i}".encode("ascii")
        item = b"AccOmamori01" if i <= unlocked_slots else b"Nil"
        body.extend(struct.pack("<I", len(key)) + key)
        body.extend(struct.pack("<I", len(item)) + item)
        body.append(1 if i <= unlocked_slots else 0)
    body.extend(b"\x0b\x00\x00\x00SwordKatana" + b"\xff" * 8 + struct.pack("<I", tier) + b"\x03\x00\x00\x00Nil\x00\x00")
    for name, qty in (("Supplies", supplies), ("Flowers", flowers)):
        nb = name.encode("ascii")
        body.extend(struct.pack("<I", len(nb)) + nb + struct.pack("<5I", 1 if qty else 0, qty, 0, 0, 0xFFFFFFFF))
    total_len = 8 + len(body)
    return struct.pack("<II", 334, total_len) + bytes(body)


class GhostOfTsushimaReaderTests(unittest.TestCase):
    def test_synthetic_slot_across_7_languages(self) -> None:
        raw = build_synthetic_got_sav(tier=4, unlocked_slots=5, supplies=840, flowers=32)
        with tempfile.TemporaryDirectory() as td:
            slot = Path(td) / "manual_0007.sav"
            slot.write_bytes(raw)
            for code in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
                card = read(Path(td), language=code)
                self.assertEqual(card["progress"], {"katana_level": 5, "charm_slots": 5, "supplies": 840, "flowers": 32})
                self.assertEqual([f["value"] for f in card["facts"]], ["5", "5 / 6", "840", "32"])

    def test_ignores_user_sav_and_corrupt_headers(self) -> None:
        raw = build_synthetic_got_sav()
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "user.sav").write_bytes(raw)
            self.assertEqual(read(Path(td))["facts"], [])
            bad = Path(td) / "auto.sav"
            bad.write_bytes(b"NOT_A_GOT_SAVE" * 100)
            self.assertEqual(read(bad)["facts"], [])

    @unittest.skipUnless((STAGES_DIR / "stage_01/auto.sav").is_file(), "gitignored stages absent")
    def test_real_7_stages_progression(self) -> None:
        c1 = read(STAGES_DIR / "stage_01")
        c4 = read(STAGES_DIR / "stage_04")
        c7 = read(STAGES_DIR / "stage_07")
        self.assertEqual([c1["progress"]["katana_level"], c4["progress"]["katana_level"], c7["progress"]["katana_level"]], [1, 4, 8])
        self.assertEqual([c1["progress"]["charm_slots"], c4["progress"]["charm_slots"], c7["progress"]["charm_slots"]], [2, 3, 6])
        self.assertEqual(c7["progress"]["supplies"], 2074)


if __name__ == "__main__":
    unittest.main()
