"""Golden values read by hand from the eight stage folders plus portable synthetic CI tests."""
import json
import os
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import reader as gk2_reader
from reader import read

HERE = Path(__file__).resolve().parent / "stages"
HAS_LOCAL_STAGES = (HERE / "stage1_day110").exists()

# (day, graveyardQuality, churchQuality) typed from each JSON file by eye; happiness is the
# value the player read from the HUD thumbs-up counter at that point (0, 3, 0, 5, 10 of 20).
GOLDEN = {
    "stage1_day110": (110, 28, 36, 0),
    "stage2_day111": (111, 28, 36, 3),
    "stage3_day113": (113, 28, 36, 3),
    "stage4_day114": (114, 28, 36, 0),
    "stage5_day116": (116, 23, 36, 5),
    "stage6_day117": (117, 23, 36, 5),
    "stage7_day117": (117, 23, 29, 5),
    "stage8_day117": (117, 23, 29, 10),
}


def _make_dat(variables: list[tuple[str, float]]) -> bytes:
    """Build a synthetic .dat fragment matching Unity's UTF-16 typed variable layout."""
    chunks = [b"\x00\x01GK2SYNTH\x00"]
    for name, val in variables:
        chunks.append(
            b"\x01"
            + struct.pack("<I", len(name))
            + name.encode("utf-16-le")
            + b"\x1f\x01\x05\x00\x00\x00"
            + "value".encode("utf-16-le")
            + struct.pack("<f", val)
        )
        chunks.append(b"\x00\x00")
    return b"".join(chunks)


def _write_slot(directory: Path, stem: str, info: dict, dat_bytes: bytes | None = None) -> Path:
    info_path = directory / f"{stem}.info"
    info_path.write_text(json.dumps(info), encoding="utf-8")
    if dat_bytes is not None:
        (directory / f"{stem}.dat").write_bytes(dat_bytes)
    return info_path


@unittest.skipUnless(HAS_LOCAL_STAGES, "local proof stages not checked in")
class ReaderTests(unittest.TestCase):
    def test_stage_values_and_facts(self):
        for name, (day, graveyard, church, happiness) in GOLDEN.items():
            card = read(HERE / name)
            self.assertEqual(card["progress"]["day"], day, name)
            self.assertEqual(card["progress"]["graveyard_quality"], graveyard, name)
            self.assertEqual(card["progress"]["church_quality"], church, name)
            self.assertEqual(card["progress"]["happiness"], happiness, name)
            self.assertEqual(card["facts"], [
                {"id": "day", "icon": "day", "value": str(day)},
                {"id": "graveyard_quality", "icon": "graveyard_quality", "value": str(graveyard)},
                {"id": "church_quality", "icon": "church_quality", "value": str(church)},
                {"id": "happiness", "icon": "happiness", "value": str(happiness)},
            ], name)
            for field in ("day", "graveyard_quality", "church_quality", "happiness"):
                self.assertIn(field, card["proven"])
                self.assertEqual(card["fact_sources"][field], field)

    def test_quality_fields_declare_nonmonotonic(self):
        card = read(HERE / "stage8_day117")
        for field in ("graveyard_quality", "church_quality", "happiness"):
            self.assertTrue(card["nonmonotonic"][field].strip())
        self.assertNotIn("day", card["nonmonotonic"])

    def test_saved_at_is_parsed_and_increases(self):
        times = [read(HERE / n)["progress"]["saved_at"] for n in sorted(HERE.glob("stage*"))]
        self.assertTrue(all(isinstance(t, float) for t in times))
        self.assertEqual(times, sorted(times))

    def test_unverified_fields_stay_hidden(self):
        card = read(HERE / "stage8_day117")
        self.assertEqual(card["progress"]["village_rep"], 17)  # HUD reputation moved 0 -> 10 while this stayed 17: not the HUD value
        self.assertEqual(card["progress"]["town_citizens"], 20)
        for field in ("village_rep", "town_citizens"):
            self.assertIn(field, card["unproven"])
            self.assertNotIn(field, card["proven"])
        self.assertIsNone(card["place"])

    def test_directory_picks_newest_info(self):
        card = read(HERE)
        self.assertEqual(card["progress"]["day"], 117)
        self.assertEqual(card["progress"]["church_quality"], 29)
        self.assertEqual(card["progress"]["happiness"], 10)

    def test_info_without_dat_hides_happiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(HERE / "stage8_day117" / "Steam_1.info", tmp)
            card = read(tmp)
            self.assertEqual(card["progress"]["day"], 117)
            self.assertIsNone(card["progress"]["happiness"])
            self.assertIn("happiness", card["unproven"])
            self.assertEqual([f["id"] for f in card["facts"]], ["day", "graveyard_quality", "church_quality"])


class SyntheticReaderTests(unittest.TestCase):
    def test_synthetic_slot_reads_all_four_proven_facts_and_hides_unproven(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_slot(
                root,
                "Steam_1",
                {
                    "day": 117,
                    "saveDateTime": "11/26/2026 08:15:30 PM",
                    "isAutoSave": True,
                    "gameSaveVersion": 4,
                    "graveyardQuality": 23,
                    "churchQuality": 29,
                    "villageRep": 17,
                    "townCitizens": 20,
                },
                _make_dat([("other_stat", 99.0), ("happiness", 10.0)]),
            )
            card = read(root)
            self.assertEqual(card["progress"]["day"], 117)
            self.assertEqual(card["progress"]["graveyard_quality"], 23)
            self.assertEqual(card["progress"]["church_quality"], 29)
            self.assertEqual(card["progress"]["happiness"], 10)
            self.assertIsInstance(card["progress"]["saved_at"], float)
            self.assertEqual(card["facts"], [
                {"id": "day", "icon": "day", "value": "117"},
                {"id": "graveyard_quality", "icon": "graveyard_quality", "value": "23"},
                {"id": "church_quality", "icon": "church_quality", "value": "29"},
                {"id": "happiness", "icon": "happiness", "value": "10"},
            ])
            for field in ("day", "graveyard_quality", "church_quality", "happiness"):
                self.assertIn(field, card["proven"])
                self.assertEqual(card["fact_sources"][field], field)
            for hidden in ("village_rep", "town_citizens", "is_autosave", "game_save_version"):
                self.assertIn(hidden, card["unproven"])
                self.assertNotIn(hidden, card["proven"])
            for nm in ("graveyard_quality", "church_quality", "happiness"):
                self.assertTrue(card["nonmonotonic"][nm].strip())
            self.assertNotIn("day", card["nonmonotonic"])
            self.assertIsNone(card["place"])

    def test_missing_dat_fallback_hides_happiness_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_slot(
                root,
                "Steam_1",
                {"day": 42, "graveyardQuality": 12, "churchQuality": 18, "villageRep": 5},
                dat_bytes=None,
            )
            card = read(root)
            self.assertEqual(card["progress"]["day"], 42)
            self.assertIsNone(card["progress"]["happiness"])
            self.assertIn("happiness", card["unproven"])
            self.assertEqual([f["id"] for f in card["facts"]], ["day", "graveyard_quality", "church_quality"])

    def test_ambiguous_happiness_in_dat_is_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_slot(
                root,
                "Steam_1",
                {"day": 55, "graveyardQuality": 10, "churchQuality": 14},
                _make_dat([("happiness", 3.0), ("happiness", 7.0)]),
            )
            card = read(root)
            self.assertIsNone(card["progress"]["happiness"])
            self.assertIn("happiness", card["unproven"])
            self.assertNotIn("happiness", card["proven"])
            self.assertEqual([f["id"] for f in card["facts"]], ["day", "graveyard_quality", "church_quality"])

    def test_duplicate_identical_happiness_values_still_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_slot(
                root,
                "Steam_1",
                {"day": 56, "graveyardQuality": 11, "churchQuality": 15},
                _make_dat([("happiness", 5.0), ("happiness", 5.0)]),
            )
            card = read(root)
            self.assertEqual(card["progress"]["happiness"], 5)
            self.assertIn("happiness", card["proven"])

    def test_malformed_json_and_bool_day_return_empty_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "bad.info"
            bad.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(read(bad)["facts"], [])
            non_dict = root / "list.info"
            non_dict.write_text("[1, 2, 3]", encoding="utf-8")
            self.assertEqual(read(non_dict)["facts"], [])
            bool_day = root / "bool.info"
            bool_day.write_text(json.dumps({"day": True}), encoding="utf-8")
            self.assertEqual(read(bool_day)["facts"], [])

    def test_find_picks_newest_across_all_candidate_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dir_old = root / "lib_a"
            dir_new = root / "lib_b"
            dir_old.mkdir()
            dir_new.mkdir()
            p_old = _write_slot(dir_old, "Steam_1", {"day": 10, "graveyardQuality": 1, "churchQuality": 2})
            p_new = _write_slot(dir_new, "Steam_2", {"day": 99, "graveyardQuality": 20, "churchQuality": 30})
            os.utime(p_old, (1700000100, 1700000100))
            os.utime(p_new, (1700000900, 1700000900))
            with mock.patch.object(gk2_reader, "_candidate_dirs", return_value=[dir_old, dir_new]):
                found = gk2_reader.find()
                self.assertEqual(found, p_new)
                card = read()
                self.assertEqual(card["progress"]["day"], 99)

    def test_missing_input_displays_nothing(self):
        card = read(HERE / "does_not_exist.info")
        self.assertEqual(card["facts"], [])
        self.assertEqual(card["proven"], [])


if __name__ == "__main__":
    unittest.main()
