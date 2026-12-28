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
    # FinishedHackingLevels SetProperty of StrProperty (removed count, live count)
    hack_body = struct.pack("<ii", 0, hacks) + b"".join(_fstr(f"LV_Hacking_{i}") for i in range(hacks))
    sgp += (
        _fstr("FinishedHackingLevels")
        + _fstr("SetProperty")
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
    # UE4 omits the struct type for map keys. SavedEpisodeStats starts with
    # a binary GUID, which cannot be read as a tagged property list.
    episode_body = struct.pack("<ii", 0, 1) + bytes(range(16)) + _fstr("None")
    sgp += (
        _fstr("SavedEpisodeStats")
        + _fstr("MapProperty")
        + struct.pack("<ii", len(episode_body), 0)
        + _fstr("StructProperty")
        + _fstr("StructProperty")
        + b"\x00"
        + episode_body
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
            self.assertEqual(card["progress"]["career_rank"], 2)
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

    def test_missing_progress_is_omitted_but_explicit_zero_is_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "SaveSlot0.sav"
            raw = _build_minimal_dispatch_gvas(shifts=[], rating=0.0, hacks=0)
            slot.write_bytes(raw)
            card = read(slot, language="en")
            self.assertEqual([item["value"] for item in card["facts"]], ["0 / 13", "0 / 5", "17 / 20", "0"])

            # Rename one property at a time without changing any tag lengths.
            for tag, field, fact in (
                ("BranchRating", "branch_rating", "branch_rating"),
                ("CurrentCareerRank", "career_rank", None),
                ("FinishedHackingLevels", "hacks_completed", "hacks"),
                ("SavedShiftStats", "shifts_completed", "shifts"),
            ):
                with self.subTest(tag=tag):
                    slot.write_bytes(raw.replace(_fstr(tag), _fstr("X" + tag[1:])))
                    partial = read(slot, language="en")
                    self.assertNotIn(field, partial["progress"])
                    self.assertNotIn(field, partial["proven"])
                    self.assertEqual(partial["facts"], [f for f in card["facts"] if f["id"] != fact])
                    self.assertNotIn(fact, partial["fact_sources"])

    def test_corrupt_and_index_only_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            idx = Path(tmp) / "Index.sav"
            idx.write_bytes(b"GVAScorrupt")
            card = read(tmp, language="en")
            self.assertEqual(card["facts"], [])
            self.assertIsNone(card.get("source_path"))

    def test_real_progress_when_present(self):
        # Scalar values and collection counts from the last SGP_ in each slot.
        expected = {
            "stage_01": (2, 2.423076868057251, 1, 1, 2),
            "stage_02": (4, 3.1878788471221924, 2, 4, 6),
            "stage_03": (6, 4.219630241394043, 4, 8, 9),
            "stage_04": (8, 5.0, 4, 8, 13),
            "crosscheck_hero": (8, 5.0, 4, 8, 13),
        }
        stages = HERE / "stages"
        if not any((stages / name).is_dir() for name in expected):
            self.skipTest("local gitignored stages absent")
        fields = ("episodes_reached", "branch_rating", "career_rank", "hacks_completed", "shifts_completed")
        for name, values in expected.items():
            with self.subTest(stage=name):
                card = read(stages / name, language="en")
                self.assertTrue(set(fields).issubset(card["proven"]))
                self.assertEqual(tuple(card["progress"][key] for key in fields), values)


if __name__ == "__main__":
    unittest.main()
