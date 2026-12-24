"""Unit and golden tests for Dispatch (appid 2592160) GVAS save reader."""
from __future__ import annotations

from pathlib import Path
import struct
import tempfile
import unittest

from reader import read

HERE = Path(__file__).resolve().parent


def _fstr(text: str) -> bytes:
    if not text:
        return struct.pack("<i", 0)
    enc = text.encode("utf-8") + b"\x00"
    return struct.pack("<i", len(enc)) + enc


def _build_minimal_dispatch_gvas(
    *,
    episodes: int = 3,
    shifts: list[str] = ("Shift_1", "Shift_2", "Shift_3a"),
    rating: float = 3.5,
    hacks: int = 2,
) -> bytes:
    """Construct a minimal valid UE4 GVAS stream for UAdHocSaveGameV2."""
    # Inner SGP_ struct props
    sgp = bytearray()
    # BranchRating FloatProperty
    sgp += _fstr("BranchRating") + _fstr("FloatProperty") + struct.pack("<iiB", 4, 0, 0) + struct.pack("<f", rating)
    # CurrentCareerRank IntProperty
    sgp += _fstr("CurrentCareerRank") + _fstr("IntProperty") + struct.pack("<iiB", 4, 0, 0) + struct.pack("<i", 2)
    # FinishedHackingLevels ArrayProperty of StrProperty
    hack_body = struct.pack("<i", hacks) + b"".join(_fstr(f"LV_Hacking_{i}") for i in range(hacks))
    sgp += (
        _fstr("FinishedHackingLevels")
        + _fstr("ArrayProperty")
        + struct.pack("<ii", len(hack_body), 0)
        + _fstr("StrProperty")
        + b"\x00"
        + hack_body
    )
    # SavedShiftStats MapProperty (EnumProperty -> StructProperty empty)
    map_body = struct.pack("<ii", 0, len(shifts))
    for sh in shifts:
        map_body += _fstr(f"EShiftName::{sh}") + _fstr("None")
    sgp += (
        _fstr("SavedShiftStats")
        + _fstr("MapProperty")
        + struct.pack("<ii", len(map_body), 0)
        + _fstr("EnumProperty")
        + _fstr("StructProperty")
        + b"\x00"
        + map_body
    )
    sgp += _fstr("None")

    # Inner PHD_ hero struct props
    phd = bytearray()
    phd += _fstr("Level") + _fstr("IntProperty") + struct.pack("<iiB", 4, 0, 0) + struct.pack("<i", 5)
    scen = (
        _fstr("ScenariosSent") + _fstr("IntProperty") + struct.pack("<iiB", 4, 0, 0) + struct.pack("<i", 20)
        + _fstr("ScenariosPassed") + _fstr("IntProperty") + struct.pack("<iiB", 4, 0, 0) + struct.pack("<i", 17)
        + _fstr("None")
    )
    phd += (
        _fstr("ScenarioData")
        + _fstr("StructProperty")
        + struct.pack("<ii", len(scen), 0)
        + _fstr("HeroScenarioStats")
        + b"\x00" * 17
        + scen
    )
    phd += _fstr("None")

    def _container_struct(payload: bytes) -> bytes:
        arr = struct.pack("<i", len(payload)) + payload
        return (
            _fstr("Data")
            + _fstr("ArrayProperty")
            + struct.pack("<ii", len(arr), 0)
            + _fstr("ByteProperty")
            + b"\x00"
            + arr
            + _fstr("None")
        )

    # KeyDataPairs MapProperty(StrProperty -> StructProperty)
    kv_entries = [
        ("EC_E538B94C824B484D9D761A3CF5BC7AD0", _container_struct(b"\x01")),
        ("CHOICE_Test1", _container_struct(b"\x01")),
        ("SGP_Main", _container_struct(bytes(sgp))),
        ("PHD_95aKZaF6Zkane31zuLSOTQ", _container_struct(bytes(phd))),
    ]
    kv_body = struct.pack("<ii", 0, len(kv_entries)) + b"".join(_fstr(k) + v for k, v in kv_entries)
    snap_props = (
        _fstr("KeyDataPairs")
        + _fstr("MapProperty")
        + struct.pack("<ii", len(kv_body), 0)
        + _fstr("StrProperty")
        + _fstr("StructProperty")
        + b"\x00"
        + kv_body
        + _fstr("None")
    )
    # SceneSnapshots ArrayProperty of StructProperty (UE4 StructProperty array includes inner element tag header)
    elem_hdr = (
        _fstr("SceneSnapshots")
        + _fstr("StructProperty")
        + struct.pack("<ii", len(snap_props), 0)
        + _fstr("AdHocSceneSnapshotV2")
        + b"\x00" * 17
    )
    snaps_body = struct.pack("<i", 1) + elem_hdr + snap_props

    # GlobalDataSection MapProperty(StrProperty -> StructProperty)
    gd_body = struct.pack("<ii", 0, episodes)
    for ep in range(1, episodes + 1):
        gd_body += _fstr(f"PlayerChoices.Episode{ep}") + _fstr("None")

    root = bytearray()
    root += b"GVAS"
    root += struct.pack("<ii", 2, 522)  # save_version=2, package_version=522 (UE4.27)
    root += struct.pack("<HHHI", 4, 27, 2, 0) + _fstr("++UE4+Release-4.27")
    root += struct.pack("<ii", 3, 0)  # custom_version_format=3, 0 custom entries
    root += _fstr("/Script/AdHocSaveGame.AdHocSaveGameV2")
    root += (
        _fstr("SceneSnapshots")
        + _fstr("ArrayProperty")
        + struct.pack("<ii", len(snaps_body), 0)
        + _fstr("StructProperty")
        + b"\x00"
        + snaps_body
    )
    root += (
        _fstr("GlobalDataSection")
        + _fstr("MapProperty")
        + struct.pack("<ii", len(gd_body), 0)
        + _fstr("StrProperty")
        + _fstr("StructProperty")
        + b"\x00"
        + gd_body
    )
    root += _fstr("None")
    return bytes(root)


class DispatchReaderTests(unittest.TestCase):
    def test_synthetic_slot_gives_the_episode_and_four_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "SaveSlot0.sav"
            slot.write_bytes(_build_minimal_dispatch_gvas())
            card = read(tmp, language="en")
            self.assertIsNone(card["place"])
            self.assertEqual(card["chapter"], "Episode 3 of 8")
            self.assertEqual(read(tmp, language="ru")["chapter"], "Эпизод 3 из 8")
            self.assertEqual(read(tmp, language="ru")["facts"][1]["value"], "3,5 / 5")
            self.assertEqual(
                [(f["id"], f["value"]) for f in card["facts"]],
                [
                    ("shifts", "3 / 13"),
                    ("branch_rating", "3.5 / 5"),
                    ("dispatches", "17 / 20"),
                    ("hacks", "2"),
                ],
            )

    def test_corrupt_and_index_only_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            idx = Path(tmp) / "Index.sav"
            idx.write_bytes(b"GVAScorrupt")
            card = read(tmp, language="en")
            self.assertEqual(card["facts"], [])
            self.assertIsNone(card.get("source_path"))

    def test_real_stages_monotonic_when_present(self):
        s1 = HERE / "stages/stage_01"
        s4 = HERE / "stages/stage_04"
        if not s1.is_dir() or not s4.is_dir():
            self.skipTest("local gitignored stages absent")
        c1 = read(s1, language="en")
        c4 = read(s4, language="ru")
        self.assertEqual(c1["progress"]["episodes_reached"], 2)
        self.assertEqual(c4["progress"]["episodes_reached"], 8)
        self.assertEqual(c1["progress"]["shifts_completed"], 2)
        self.assertEqual(c4["progress"]["shifts_completed"], 13)
        self.assertLess(c1["progress"]["branch_rating"], c4["progress"]["branch_rating"])


if __name__ == "__main__":
    unittest.main()
