"""Unit tests for Alan Wake 2 Northlight save blueprint and string_table.bin parser."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader


def _lp(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("<I", len(b)) + b


def _make_synthetic_slot(
    *,
    map_id: str = "brightfalls",
    ts: int = 1702000000,
    play_sec: float = 3600.0,
    diff: int = 1,
    active_acts: list[str] | None = None,
) -> tuple[bytes, bytes]:
    acts = active_acts or ["RE02_The_Heart", "IN03_Haunting"]
    hdr = (
        struct.pack("<III", 4, 4, 0)
        + _lp("header")
        + struct.pack("<II", 0, 8)
        + _lp("gameworld")
        + _lp(map_id)
        + _lp("JP_Test")
        + struct.pack("<BQdBBB", 0, ts, play_sec, 0, diff, 0)
        + _lp("start_of_the_game")
        + struct.pack("<QQ", 1, 2)
    )
    # 1 case, 2 items (1 placed clue, 1 unlocked manuscript), 1 Word of Power rank=2, 1 weapon upgrade
    case0 = struct.pack("<I", 3) + _lp("CASE_MAIN_FIND_TOR") + struct.pack("<III", 0, 2, 0)
    item0 = (
        struct.pack("<I", 11)
        + _lp("POLAROID_TEST_1")
        + _lp("CASE_MAIN_FIND_TOR")
        + bytes([1, 1, 0, 0, 0, 0])
        + b"\x00" * 16
        + struct.pack("<I", 0)
        + _lp("")
        + _lp("")
        + struct.pack("<III", 0, 0, 0)
        + bytes([0, 1])
        + _lp("")
        + struct.pack("<iBB", -1, 0, 0)
    )
    item1 = (
        struct.pack("<I", 11)
        + _lp("MANUSCRIPT_PAGE_TEST")
        + _lp("CASE_META_RETURN")
        + bytes([1, 0, 0, 0, 0, 0])
        + b"\x00" * 16
        + struct.pack("<I", 0)
        + _lp("")
        + _lp("")
        + struct.pack("<III", 0, 0, 0)
        + bytes([0, 1])
        + _lp("")
        + struct.pack("<iBB", -1, 0, 0)
    )
    upg0 = struct.pack("<II", 1, 2) + _lp("Upgrade_Alan_Health")
    pers = (
        struct.pack("<III", 4, 4, 0)
        + _lp("persistent")
        + struct.pack("<II", 1, 12)
        + struct.pack("<I", 1) + case0
        + struct.pack("<I", 2) + item0 + item1
        + struct.pack("<I", 1) + upg0
        + _lp("CASE_MAIN_FIND_TOR")
        + struct.pack("<d", 3500.0)
        + struct.pack("<II", 1, 12345)
        + struct.pack("<I", len(acts)) + b"".join(_lp(a) for a in acts)
        + struct.pack("<I", 1) + _lp("RE01_Invitation")
    )
    return hdr, pers


class AlanWake2BlueprintTests(unittest.TestCase):
    def test_proton_discovery_in_external_steam_library(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            library = Path(td) / "external-library"
            slot = library / "steamapps/compatdata/123/pfx/drive_c/users/steamuser/AppData/Local/Remedy/AlanWake2/aw2-savegame-slot-00"
            slot.mkdir(parents=True)
            header, persistent = _make_synthetic_slot()
            (slot / "header.chunk").write_bytes(header)
            (slot / "persistent.chunk").write_bytes(persistent)
            with patch.object(reader, "steam_libraries", return_value=[library]), patch.object(reader.Path, "home", return_value=Path(td)), patch.dict(reader.os.environ, {}, clear=True):
                self.assertEqual(reader.find(), slot)

    def test_corrupt_newer_chunk_does_not_hide_complete_older_slot(self) -> None:
        for bad_chunk in ("header.chunk", "persistent.chunk"):
            with self.subTest(chunk=bad_chunk), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                for index in (0, 1):
                    slot = root / f"aw2-savegame-slot-{index:02d}"
                    slot.mkdir()
                    header, persistent = _make_synthetic_slot(ts=index + 1)
                    (slot / "header.chunk").write_bytes(header)
                    (slot / "persistent.chunk").write_bytes(persistent)
                (slot / bad_chunk).write_bytes(b"corrupt")
                self.assertEqual(reader.find(root), root / "aw2-savegame-slot-00")
                self.assertEqual(reader.read(root)["progress"]["placed_clues"], 1)
                self.assertEqual(reader.read(slot)["progress"], {})

    def test_nonfinite_play_time_and_forged_counts_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            header, persistent = _make_synthetic_slot()
            (root / "persistent.chunk").write_bytes(persistent)
            for value in (float("nan"), float("inf"), -float("inf")):
                (root / "header.chunk").write_bytes(_make_synthetic_slot(play_sec=value)[0])
                self.assertEqual(reader.read(root)["progress"], {})
            (root / "header.chunk").write_bytes(header)
            # Case count immediately follows envelope and schema versions.
            forged = bytearray(persistent)
            struct.pack_into("<I", forged, 34, 0xffffffff)
            (root / "persistent.chunk").write_bytes(forged)
            self.assertEqual(reader.read(root)["progress"], {})

    def test_synthetic_slot_parses_and_sorts_by_header_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            acct = Path(td) / "76d896143a294b33b870215a99e16da5"
            s0 = acct / "aw2-savegame-slot-00"
            s1 = acct / "aw2-savegame-slot-01"
            s0.mkdir(parents=True)
            s1.mkdir(parents=True)
            h0, p0 = _make_synthetic_slot(map_id="cauldronlake", ts=1700000100)
            h1, p1 = _make_synthetic_slot(map_id="darkplace", ts=1700000900)
            (s0 / "header.chunk").write_bytes(h0)
            (s0 / "persistent.chunk").write_bytes(p0)
            (s1 / "header.chunk").write_bytes(h1)
            (s1 / "persistent.chunk").write_bytes(p1)

            card = reader.read(Path(td))
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["proven"], [])
            self.assertEqual(card["progress"]["map_id"], "darkplace")
            self.assertEqual(card["progress"]["chapter_key"], "SAVE_SLOT_INITIATION_3")
            self.assertEqual(card["progress"]["placed_clues"], 1)
            self.assertEqual(card["progress"]["manuscript_pages"], 1)
            self.assertEqual(card["progress"]["words_of_power"], 2)
            self.assertEqual(card["progress"]["weapon_upgrades"], 1)

    def test_corrupt_chunks_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s0 = Path(td) / "aw2-savegame-slot-00"
            s0.mkdir()
            (s0 / "header.chunk").write_bytes(b"corrupt")
            (s0 / "persistent.chunk").write_bytes(b"corrupt")
            self.assertEqual(reader.read(s0)["progress"], {})


if __name__ == "__main__":
    unittest.main()
