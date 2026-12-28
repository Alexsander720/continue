"""Unit and golden tests for Dispatch (appid 2592160) GVAS save reader."""
from __future__ import annotations

from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from ddsaves import dispatch
from reader import read

HERE = Path(__file__).resolve().parent


def _fstr(text: str) -> bytes:
    if not text:
        return struct.pack("<i", 0)
    enc = text.encode("utf-8") + b"\x00"
    return struct.pack("<i", len(enc)) + enc


def _property(name, kind, body, *inner):
    return (_fstr(name) + _fstr(kind) + struct.pack("<ii", len(body), 0)
            + b"".join(_fstr(t) for t in inner) + b"\x00" + body)


def _progress(
    *,
    shifts=("Shift_1", "Shift_2", "Shift_3a"),
    rating: float = 3.5,
    hacks: int = 2,
    overrides=None,
) -> bytes:
    hack_body = struct.pack("<ii", 0, hacks) + b"".join(_fstr(f"LV_Hacking_{i}") for i in range(hacks))
    map_body = struct.pack("<ii", 0, len(shifts)) + b"".join(
        _fstr(f"EShiftName::{sh}") + _fstr("None") for sh in shifts
    )
    fields = {
        "BranchRating": ("FloatProperty", struct.pack("<f", rating)),
        "CurrentCareerRank": ("IntProperty", struct.pack("<i", 2)),
        "FinishedHackingLevels": ("SetProperty", hack_body, "StrProperty"),
        "SavedShiftStats": ("MapProperty", map_body, "EnumProperty", "StructProperty"),
    }
    fields.update(overrides or {})
    sgp = b"".join(_property(name, *args) for name, args in fields.items())
    # UE4 omits the struct type for map keys. SavedEpisodeStats starts with
    # a binary GUID, which cannot be read as a tagged property list.
    episode_body = struct.pack("<ii", 0, 1) + bytes(range(16)) + _fstr("None")
    sgp += _property("SavedEpisodeStats", "MapProperty", episode_body, "StructProperty", "StructProperty")
    return sgp + _fstr("None")


def _hero(sent=20, passed=17) -> bytes:
    phd = _property("Level", "IntProperty", struct.pack("<i", 5))
    scen = b"".join(
        _property(name, "IntProperty", struct.pack("<i", value))
        for name, value in (("ScenariosSent", sent), ("ScenariosPassed", passed))
        if value is not None
    ) + _fstr("None")
    phd += (
        _fstr("ScenarioData")
        + _fstr("StructProperty")
        + struct.pack("<ii", len(scen), 0)
        + _fstr("PersistentHeroScenarioData")
        + b"\x00" * 17
        + scen
    )
    return phd + _fstr("None")


HERO_KEY = "PHD_95aKZaF6Zkane31zuLSOTQ"


def _snapshot(entries):
    def _container_struct(payload: bytes) -> bytes:
        arr = struct.pack("<i", len(payload)) + payload
        return _property("Data", "ArrayProperty", arr, "ByteProperty") + _fstr("None")

    # KeyDataPairs MapProperty(StrProperty -> StructProperty)
    kv_body = struct.pack("<ii", 0, len(entries)) + b"".join(
        _fstr(k) + _container_struct(v) for k, v in entries
    )
    return _property("KeyDataPairs", "MapProperty", kv_body, "StrProperty", "StructProperty") + _fstr("None")


def _build_minimal_dispatch_gvas(*, episodes=3, snapshots=None, **progress) -> bytes:
    """Construct a minimal valid UE4 GVAS stream for UAdHocSaveGameV2."""
    if snapshots is None:
        snapshots = [_snapshot([
            ("EC_E538B94C824B484D9D761A3CF5BC7AD0", b"\x01"),
            ("CHOICE_Test1", b"\x01"),
            ("SGP_Main", _progress(**progress)),
            (HERO_KEY, _hero()),
        ])]
    snap_props = b"".join(snapshots)
    # SceneSnapshots ArrayProperty of StructProperty (UE4 StructProperty array includes inner element tag header)
    elem_hdr = (
        _fstr("SceneSnapshots")
        + _fstr("StructProperty")
        + struct.pack("<ii", len(snap_props), 0)
        + _fstr("AdHocSceneSnapshotV2")
        + b"\x00" * 17
    )
    snaps_body = struct.pack("<i", len(snapshots)) + elem_hdr + snap_props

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
    root += _property("SceneSnapshots", "ArrayProperty", snaps_body, "StructProperty")
    root += _property("GlobalDataSection", "MapProperty", gd_body, "StrProperty", "StructProperty")
    root += _fstr("None")
    return bytes(root)


class DispatchReaderTests(unittest.TestCase):
    def _card(self, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "SaveSlot0.sav"
            slot.write_bytes(_build_minimal_dispatch_gvas(**kwargs))
            return read(slot, language="en")

    def _assert_omitted(self, card, field, fact):
        self.assertNotIn(field, card["progress"])
        self.assertNotIn(field, card["proven"])
        self.assertNotIn(field, card["field_sources"])
        self.assertNotIn(fact, card["fact_sources"])
        self.assertNotIn(fact, [item["id"] for item in card["facts"]])

    def test_unique_shift_and_hack_ids_only(self):
        hacks = struct.pack("<ii", 0, 3) + _fstr("LV_Hacking_1") * 2 + _fstr("LV_Hacking_2")
        card = self._card(shifts=["Shift_1", "Shift_2", "Shift_1"], overrides={
            "FinishedHackingLevels": ("SetProperty", hacks, "StrProperty"),
        })
        self.assertEqual(card["progress"]["shifts_completed"], 2)
        self.assertEqual(card["progress"]["hacks_completed"], 2)
        self.assertEqual(card["facts"][0]["value"], "2 / 13")

    def test_invalid_or_excess_shifts_are_not_proven(self):
        for shifts in (["Shift_99"], [f"Shift_{n}" for n in range(1, 15)]):
            with self.subTest(shifts=shifts):
                card = self._card(shifts=shifts)
                self._assert_omitted(card, "shifts_completed", "shifts")
                self.assertEqual(card["progress"]["hacks_completed"], 2)

    def test_collection_schemas_and_removed_counts(self):
        negative = struct.pack("<ii", -1, 0)
        empty = struct.pack("<ii", 0, 0)
        for args in (
            ("ArrayProperty", struct.pack("<i", 25000) + bytes(25000), "ByteProperty"),
            ("SetProperty", empty, "IntProperty"),
            ("SetProperty", negative, "StrProperty"),
            ("SetProperty", struct.pack("<ii", 0, 1) + _fstr(""), "StrProperty"),
            ("SetProperty", empty + b"trailing", "StrProperty"),
        ):
            with self.subTest(schema=args[0], inner=args[2], size=len(args[1])):
                card = self._card(overrides={"FinishedHackingLevels": args})
                self._assert_omitted(card, "hacks_completed", "hacks")
                self.assertEqual(card["progress"]["shifts_completed"], 3)
        for args in (
            ("MapProperty", negative, "EnumProperty", "StructProperty"),
            ("MapProperty", empty, "StrProperty", "StructProperty"),
            ("MapProperty", empty, "EnumProperty", "IntProperty"),
            ("MapProperty", struct.pack("<ii", 0, 1) + _fstr("EShiftName::Shift_1"),
             "EnumProperty", "StructProperty"),
        ):
            with self.subTest(schema=args):
                card = self._card(overrides={"SavedShiftStats": args})
                self._assert_omitted(card, "shifts_completed", "shifts")
                self.assertEqual(card["progress"]["hacks_completed"], 2)

    def test_scalar_type_and_size_must_agree(self):
        for args in (("IntProperty", struct.pack("<i", 3)),
                     ("FloatProperty", struct.pack("<ff", 3.0, 0.0)),
                     ("DoubleProperty", struct.pack("<f", 3.0))):
            with self.subTest(schema=args):
                card = self._card(overrides={"BranchRating": args})
                self._assert_omitted(card, "branch_rating", "branch_rating")
                self.assertEqual(card["progress"]["career_rank"], 2)
        for args in (("UInt32Property", struct.pack("<I", 2)), ("IntProperty", struct.pack("<q", 2))):
            with self.subTest(schema=args):
                card = self._card(overrides={"CurrentCareerRank": args,
                                             "BranchRating": ("DoubleProperty", struct.pack("<d", 4.25))})
                self._assert_omitted(card, "career_rank", None)
                self.assertEqual(card["progress"]["branch_rating"], 4.25)

    def test_unreadable_latest_snapshot_cannot_restore_older_progress(self):
        old = _snapshot([("SGP_Main", _progress(rating=2.0)), (HERO_KEY, _hero())])
        other = [(f"EC_{i}", b"") for i in range(16384)]
        oversized = _snapshot(other + [("SGP_Main", _progress(rating=4.0))])
        truncated = _progress()[:-len(_fstr("None"))]
        for latest in (oversized, _snapshot([("SGP_Main", b"")]), _snapshot([("SGP_Main", truncated)]), _fstr("None")):
            with self.subTest(size=len(latest)):
                card = self._card(snapshots=[old, latest])
                for field, fact in (("branch_rating", "branch_rating"), ("career_rank", None),
                                    ("shifts_completed", "shifts"), ("hacks_completed", "hacks")):
                    self._assert_omitted(card, field, fact)
        # A valid scene with no SGP_ entry is common after the last update.
        valid = self._card(snapshots=[old, _snapshot([])])
        self.assertEqual(valid["progress"]["branch_rating"], 2.0)

    def test_latest_hero_record_replaces_older_totals_even_when_invalid(self):
        old = _snapshot([(HERO_KEY, _hero())])
        for data in (b"", _hero(sent=None), _hero()[:-len(_fstr("None"))]):
            with self.subTest(size=len(data)):
                card = self._card(snapshots=[old, _snapshot([(HERO_KEY, data)])])
                self._assert_omitted(card, "scenarios_sent", "dispatches")
                self._assert_omitted(card, "scenarios_passed", "dispatches")
                if not data:
                    self.assertNotIn("hero_levels_sum", card["proven"])

    def test_episode_deduplication_has_linear_comparison_cost(self):
        class Key(str):
            comparisons = 0
            __hash__ = str.__hash__

            def __eq__(self, other):
                Key.comparisons += 1
                return super().__eq__(other)

        def reached(n):
            pairs = [(Key(f"EC_{i}"), {}) for i in range(n)] * 2
            props = {"SceneSnapshots": [{"KeyDataPairs": pairs}], "GlobalDataSection": []}
            with patch.object(dispatch.gvas, "read", return_value={"class": "AdHocSaveGameV2", "props": props}):
                return dispatch._parse_slot(b"GVAS" + bytes(32))["episodes_reached"]

        self.assertEqual(reached(3), 3)
        self.assertEqual(reached(1024), 8)
        self.assertLess(Key.comparisons, 1024 * 8)

    def test_dispatches_require_complete_consistent_hero_stats(self):
        missing = _hero().replace(_fstr("ScenarioData"), _fstr("XcenarioData"))
        invalid_struct = _hero().replace(_fstr("PersistentHeroScenarioData"), _fstr("Unknown"))
        for hero in (missing, invalid_struct, _hero(sent=None), _hero(passed=None),
                     _hero(sent=0), _hero(sent=16), _hero(passed=-1)):
            for extra in ([], [("PHD_-p-VsXbF0kSrSTXW_cJ1Rw", _hero())]):
                with self.subTest(hero=hero, other=bool(extra)):
                    snap = _snapshot([("SGP_Main", _progress()), (HERO_KEY, hero)] + extra)
                    card = self._card(snapshots=[snap])
                    for field in ("scenarios_sent", "scenarios_passed"):
                        self._assert_omitted(card, field, "dispatches")
                    self.assertEqual(card["progress"]["career_rank"], 2)
        for entries in ([], [(HERO_KEY, _hero(0, 0))]):
            card = self._card(snapshots=[_snapshot(entries)])
            self.assertNotIn("dispatches", card["fact_sources"])
        card = self._card(snapshots=[_snapshot([(HERO_KEY, _hero(passed=0))])])
        self.assertEqual(card["facts"][0]["value"], "0 / 20")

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
        # Last SGP_ and the latest complete scenario counters for each hero.
        expected = {
            "stage_01": (2, 2.423076868057251, 1, 1, 2, 13, 16),
            "stage_02": (4, 3.1878788471221924, 2, 4, 6, 67, 98),
            "stage_03": (6, 4.219630241394043, 4, 8, 9, 128, 165),
            "stage_04": (8, 5.0, 4, 8, 13, 193, 254),
            "crosscheck_hero": (8, 5.0, 4, 8, 13, 181, 241),
        }
        stages = HERE / "stages"
        if not any((stages / name).is_dir() for name in expected):
            self.skipTest("local gitignored stages absent")
        fields = ("episodes_reached", "branch_rating", "career_rank", "hacks_completed",
                  "shifts_completed", "scenarios_passed", "scenarios_sent")
        for name, values in expected.items():
            with self.subTest(stage=name):
                card = read(stages / name, language="en")
                self.assertTrue(set(fields).issubset(card["proven"]))
                self.assertEqual(tuple(card["progress"][key] for key in fields), values)

    def test_malformed_key_data_pairs_zero_count_with_trailing_bytes_rejected(self):
        first = _snapshot([("SGP_Main", _progress(rating=2.0)), (HERO_KEY, _hero())])
        # Build a second snapshot whose KeyDataPairs declares 0 entries while its
        # byte size still wraps a full newer progress entry (rating 4.0).
        inner = _fstr("SGP_Main") + _property(
            "Data", "ArrayProperty",
            struct.pack("<i", len(_progress(rating=4.0))) + _progress(rating=4.0),
            "ByteProperty",
        ) + _fstr("None")
        malformed_kv = struct.pack("<ii", 0, 0) + inner
        second = _property("KeyDataPairs", "MapProperty", malformed_kv, "StrProperty", "StructProperty") + _fstr("None")
        raw = _build_minimal_dispatch_gvas(snapshots=[first, second])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "SaveSlot1.sav").write_bytes(raw)
            card = read(tmp, language="en")
            self.assertEqual(card["progress"], {})
            self.assertEqual(card["facts"], [])
            self.assertEqual(card["proven"], [])
            self.assertEqual(card["reason"], "dispatch: SaveFormatError")

    def test_stats_struct_requires_strict_null_terminated_none(self):
        base = _progress(rating=3.5)
        none_suffix = _fstr("None")
        self.assertTrue(base.endswith(none_suffix))
        stem = base[:-len(none_suffix)]
        bad_terminators = {
            "empty_utf8_fstr": struct.pack("<i", 1) + b"\x00",
            "empty_utf16_fstr": struct.pack("<i", -1) + b"\x00\x00",
            "non_null_none": struct.pack("<i", 5) + b"None!",
        }
        for label, term in bad_terminators.items():
            with self.subTest(terminator=label):
                snap = _snapshot([("SGP_Main", stem + term), (HERO_KEY, _hero())])
                raw = _build_minimal_dispatch_gvas(snapshots=[snap])
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / "SaveSlot1.sav").write_bytes(raw)
                    card = read(tmp, language="en")
                    self.assertIsNotNone(card)
                    self.assertNotIn("branch_rating", card["progress"])
                    self.assertNotIn("branch_rating", card["proven"])


if __name__ == "__main__":
    unittest.main()
