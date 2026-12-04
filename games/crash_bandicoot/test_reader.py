"""Synthetic offline unit tests for Crash Bandicoot N. Sane Trilogy (appid 731490) IGB save reader."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "plugin/py_modules") not in sys.path:
    sys.path.insert(0, str(ROOT / "plugin/py_modules"))

from ddsaves import crash_bandicoot  # noqa: E402


def make_synthetic_igb_save(
    percent: float = 23.0,
    crystals: int = 5,
    gems: int = 4,
    gold_relics: int = 1,
    lives: int = 19,
    prev_idx: int = 12,
    level_name: str = "crash3/l301_toadvillage/l301_toadvillage",
) -> bytes:
    entries: list[tuple[int, str, bytes]] = [
        (0, "save_version", struct.pack("<i", 75)),
        (0, "previous_level_progression_index", struct.pack("<i", prev_idx)),
        (0, "farthest_progression_index", struct.pack("<i", max(0, prev_idx + 1))),
        (2, "previous_level_name", level_name.encode("ascii") + b"\x00"),
        (1, "percent_complete", struct.pack("<f", percent)),
        (0, "life_count", struct.pack("<i", lives)),
        (0, "key_count", struct.pack("<i", 0)),
        (0, "gem_count", struct.pack("<i", gems)),
        (0, "sapphire_count", struct.pack("<i", 0)),
        (0, "gold_count", struct.pack("<i", gold_relics)),
        (0, "platinum_count", struct.pack("<i", 0)),
        (0, "crystal_count", struct.pack("<i", crystals)),
    ]
    table_buf = bytearray()
    keys_buf = bytearray()
    vals_buf = bytearray()
    for vtype, kname, vbytes in entries:
        koff = len(keys_buf)
        keys_buf.extend(kname.encode("ascii") + b"\x00")
        voff = len(vals_buf)
        vals_buf.extend(vbytes)
        table_buf.extend(struct.pack("<III", vtype, koff, voff))

    header = bytearray(0x30)
    struct.pack_into("<I", header, 0x2C, 0xB400000C)
    payload = (
        bytes(header)
        + struct.pack("<II", 3, len(table_buf))
        + bytes(table_buf)
        + struct.pack("<I", len(keys_buf))
        + bytes(keys_buf)
        + struct.pack("<I", len(vals_buf))
        + bytes(vals_buf)
    )
    return payload


class CrashBandicootReaderTests(unittest.TestCase):
    def test_decodes_summary_table_and_formats_facts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "SAVE_8.sav"
            slot.write_bytes(make_synthetic_igb_save(percent=19.0, crystals=10, gems=6, gold_relics=1, lives=6))
            card = crash_bandicoot.read(tmp, language="en")
            self.assertEqual(
                [(f["id"], f["value"]) for f in card["facts"]],
                [
                    ("completion", "19%"),
                    ("crystals", "10"),
                    ("gems", "6"),
                    ("relics", "1"),
                    ("lives", "6"),
                ],
            )
            self.assertEqual(card["progress"]["trilogy_part"], 3)

    def test_prefers_started_slot_over_newer_empty_slot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            played = Path(tmp) / "SAVE_0.sav"
            empty_slot = Path(tmp) / "SAVE_4.sav"
            played.write_bytes(make_synthetic_igb_save(percent=23.0, crystals=0, gems=1, gold_relics=0, lives=19, prev_idx=12))
            empty_slot.write_bytes(make_synthetic_igb_save(percent=0.0, crystals=0, gems=0, gold_relics=0, lives=4, prev_idx=-1, level_name=""))
            card = crash_bandicoot.read(tmp, language="en")
            self.assertEqual(card["progress"]["percent_complete"], 23.0)
            self.assertEqual(card["progress"]["lives"], 19)

    def test_ignores_options_and_corrupt_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ALCHEMYXSAVE_OPTIONS.sav").write_bytes(make_synthetic_igb_save())
            (Path(tmp) / "SAVE_0.sav").write_bytes(b"corrupt")
            res = crash_bandicoot.read(tmp)
            self.assertEqual(res["facts"], [])


if __name__ == "__main__":
    unittest.main()
