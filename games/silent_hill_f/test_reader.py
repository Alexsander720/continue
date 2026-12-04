"""Synthetic offline unit tests for SILENT HILL f (appid 2947440) GVAS save reader."""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "plugin/py_modules") not in sys.path:
    sys.path.insert(0, str(ROOT / "plugin/py_modules"))

from ddsaves import silent_hill_f  # noqa: E402


def _fs(text: str) -> bytes:
    if not text:
        return struct.pack("<i", 0)
    raw = text.encode("utf-8") + b"\x00"
    return struct.pack("<i", len(raw)) + raw


def _bool_prop(name: str, val: bool) -> bytes:
    return _fs(name) + _fs("BoolProperty") + struct.pack("<iiBB", 0, 0, 1 if val else 0, 0)


def _int_prop(name: str, val: int) -> bytes:
    return _fs(name) + _fs("IntProperty") + struct.pack("<iiBi", 4, 0, 0, val)


def _int64_prop(name: str, val: int) -> bytes:
    return _fs(name) + _fs("Int64Property") + struct.pack("<iiBq", 8, 0, 0, val)


def _name_prop(name: str, val: str) -> bytes:
    body = _fs(val)
    return _fs(name) + _fs("NameProperty") + struct.pack("<iiB", len(body), 0, 0) + body


def _bool_array_prop(name: str, values: list[bool]) -> bytes:
    body = struct.pack("<i", len(values)) + bytes(1 if x else 0 for x in values)
    return _fs(name) + _fs("ArrayProperty") + struct.pack("<ii", len(body), 0) + _fs("BoolProperty") + b"\x00" + body


def _byte_array_prop(name: str, payload: bytes) -> bytes:
    body = struct.pack("<i", len(payload)) + payload
    return _fs(name) + _fs("ArrayProperty") + struct.pack("<ii", len(body), 0) + _fs("ByteProperty") + b"\x00" + body


def make_synthetic_shf_slot(
    chapter_tag: str = "Progress.Story.Ch06.0630_RinkoArea.01",
    location: str = "WorshipHall",
    docs_true: int = 98,
    journal_true: int = 40,
    omamori_count: int = 11,
    endings_mask: int = 3,
) -> bytes:
    inv_props = (
        _bool_array_prop("Letters", [True] * docs_true + [False] * (229 - docs_true))
        + _bool_array_prop("NotebookCharacterIDs", [True] * journal_true + [False] * (60 - journal_true))
        + _bool_array_prop("NotebookEnemyIDs", [False] * 40)
        + _bool_array_prop("NotebookInfoIDs", [False] * 100)
        + _bool_array_prop("NotebookPuzzleIDs", [False] * 79)
        + _bool_array_prop("ViewedOmamories", [True] * omamori_count + [False] * (41 - omamori_count))
        + _bool_array_prop("Omamories", [True] * omamori_count)
        + _fs("None")
    )
    inv_blob = b"\x00" + inv_props

    comp_elem = (
        _fs("Class")
        + _fs("ObjectProperty")
        + struct.pack("<iiB", len(_fs("/Script/GameNoce.NocePlayerInventoryComponent")), 0, 0)
        + _fs("/Script/GameNoce.NocePlayerInventoryComponent")
        + _byte_array_prop("Data", inv_blob)
        + _fs("None")
    )
    comp_header = (
        _fs("ComponentRecords")
        + _fs("StructProperty")
        + struct.pack("<ii", len(comp_elem), 0)
        + _fs("NoceComponentRecord")
        + b"\x00" * 17
    )
    comp_array_body = struct.pack("<i", 1) + comp_header + comp_elem
    comp_array = (
        _fs("ComponentRecords")
        + _fs("ArrayProperty")
        + struct.pack("<ii", len(comp_array_body), 0)
        + _fs("StructProperty")
        + b"\x00"
        + comp_array_body
    )

    psr_blob = b"\x00" + _int_prop("FaithValue", 450) + _fs("None")
    psr_body = comp_array + _byte_array_prop("Data", psr_blob) + _fs("None")
    psr_prop = (
        _fs("PlayerStateRecord")
        + _fs("StructProperty")
        + struct.pack("<ii", len(psr_body), 0)
        + _fs("NoceActorRecord")
        + b"\x00" * 17
        + psr_body
    )

    tag_body = _name_prop("TagName", chapter_tag) + _fs("None")
    tag_prop = (
        _fs("GameProgressTag")
        + _fs("StructProperty")
        + struct.pack("<ii", len(tag_body), 0)
        + _fs("GameplayTag")
        + b"\x00" * 17
        + tag_body
    )

    header = (
        b"GVAS"
        + struct.pack("<iii", 3, 522, 0)
        + struct.pack("<HHHI", 5, 4, 2, 0)
        + _fs("++NOCEDev+Release_CI")
        + struct.pack("<ii", 3, 0)
        + _fs("/Script/GameNoce.NoceSaveGame")
    )
    return (
        header
        + tag_prop
        + _name_prop("LocationName", location)
        + _int64_prop("GameplayTime", 717_939_326_117)
        + _int64_prop("SaveDate", 638_943_844_064_910_000)
        + _int_prop("ManualSaveCount", 27)
        + _int_prop("EndingClearedBit", endings_mask)
        + psr_prop
        + _fs("None")
    )


class SilentHillFReaderTests(unittest.TestCase):
    def test_decodes_synthetic_slot_in_en_and_ru(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp) / "SaveSlot6.sav"
            slot.write_bytes(make_synthetic_shf_slot())
            with patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                card_en = silent_hill_f.read(tmp)
            self.assertEqual(card_en["place"], "Worship Hall")
            self.assertEqual(
                [(f["id"], f["value"]) for f in card_en["facts"]],
                [
                    ("story_chapter", "6"),
                    ("documents", "98 / 229"),
                    ("journal", "40 / 279"),
                    ("omamori", "11 / 41"),
                    ("endings", "2 / 5"),
                ],
            )
            with patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                card_ru = silent_hill_f.read(tmp)
            self.assertEqual(card_ru["place"], "Зал поклонения")

    def test_ignores_system_only_save_and_corrupt_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sys_only = Path(tmp) / "SaveSlotSystem.sav"
            sys_only.write_bytes(b"GVAScorrupt")
            res = silent_hill_f.read(tmp)
            self.assertIsNone(res["place"])
            self.assertEqual(res["facts"], [])

    def test_picks_newest_save_date_slot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s1 = Path(tmp) / "SaveSlot1.sav"
            s2 = Path(tmp) / "SaveSlot2.sav"
            s1.write_bytes(make_synthetic_shf_slot(chapter_tag="Progress.Story.Ch02", location="Torii", docs_true=10))
            raw2 = make_synthetic_shf_slot(chapter_tag="Progress.Story.Ch11", location="TreasureHouse", docs_true=50)
            raw2 = raw2.replace(struct.pack("<q", 638_943_844_064_910_000), struct.pack("<q", 638_944_547_760_200_000))
            s2.write_bytes(raw2)
            card = silent_hill_f.read(tmp, language="en")
            self.assertEqual(card["place"], "Treasure Hall")
            self.assertEqual(card["progress"]["story_chapter_num"], 11)


if __name__ == "__main__":
    unittest.main()
