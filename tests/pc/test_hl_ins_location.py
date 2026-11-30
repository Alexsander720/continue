"""Regression tests for Hogwarts Legacy location/quest and Inscryption Kaycee's Mod region."""
from __future__ import annotations

import json
import sqlite3
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "plugin" / "py_modules"
if str(MODULES) not in sys.path:
    sys.path.insert(0, str(MODULES))

from ddsaves import hogwarts_legacy, inscryption  # noqa: E402
import hubcard  # noqa: E402


def _fstr(text: str) -> bytes:
    raw = text.encode("utf-8") + b"\x00"
    return struct.pack("<i", len(raw)) + raw


def _gvas_str_prop(name: str, value: str) -> bytes:
    val = _fstr(value)
    return _fstr(name) + _fstr("StrProperty") + struct.pack("<QB", len(val), 0) + val


def _gvas_bool_prop(name: str, value: bool) -> bytes:
    return _fstr(name) + _fstr("BoolProperty") + struct.pack("<QBB", 0, 1 if value else 0, 0)


def _make_sgl(entries: list[tuple[str, bool, str, str]]) -> bytes:
    chunks = [b"GVAS" + b"\x00" * 16]
    for slot, used, cur_map, cur_action in entries:
        chunks.append(_gvas_str_prop("FilenameSlot", slot))
        chunks.append(_gvas_bool_prop("bIsUsed", used))
        chunks.append(_gvas_str_prop("CurrentMap", cur_map))
        chunks.append(_gvas_str_prop("CurrentAction", cur_action))
        chunks.append(_fstr("None"))
    return b"".join(chunks)


def _make_hl_save(path: Path, focus_mission: str | None = "COM_05") -> None:
    db_path = path.with_suffix(".sqlite.tmp")
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE MiscDataDynamic (DataOwner TEXT, DataName TEXT, DataValue TEXT);
        CREATE TABLE InventoryDynamic (CharacterID TEXT, ItemID TEXT, HolderID TEXT, Count INTEGER);
        CREATE TABLE LocksDynamic (LockID TEXT);
        CREATE TABLE MissionDynamic (Type TEXT, MissionID TEXT, Text1 TEXT);
        CREATE TABLE SphinxPuzzleDynamic (SphinxPuzzleGUID TEXT, EInteractiveState INTEGER);
        CREATE TABLE CollectionDynamic (CategoryID TEXT, SubcategoryID TEXT, ItemID TEXT, ItemState TEXT);
        CREATE TABLE MapLocationDataDynamic (MapLocationID TEXT, State INTEGER);
        """
    )
    con.execute("INSERT INTO MiscDataDynamic VALUES ('Player', 'HouseID', 'Gryffindor')")
    con.execute("INSERT INTO MiscDataDynamic VALUES ('Player', 'World', 'Overland')")
    con.execute("INSERT INTO LocksDynamic VALUES ('Progression_PlayerLevel12')")
    con.execute("INSERT INTO InventoryDynamic VALUES ('Player0', 'Knuts', 'ResourceInventory', 450)")
    con.execute("INSERT INTO InventoryDynamic VALUES ('Player0', 'WoundCleaning', 'HealthItemStorage', 6)")
    con.execute("INSERT INTO SphinxPuzzleDynamic VALUES ('guid_1', 34)")
    con.execute("INSERT INTO CollectionDynamic VALUES ('Cat', 'Sub', 'Item1', 'Obtained')")
    if focus_mission:
        con.execute("INSERT INTO MissionDynamic VALUES ('FocusMission', '', ?)", (focus_mission,))
    con.commit()
    con.close()
    raw_sqlite = db_path.read_bytes()
    db_path.unlink()
    path.write_bytes(b"GVAS\x00\x00\x00\x00" + raw_sqlite)


def _make_inscryption_save(
    path: Path,
    *,
    ascension: bool = True,
    has_run: bool = True,
    lives: int = 2,
    region_tier: int = 1,
    region_order: list[int] | None = None,
    completed: bool = False,
    gave_up: bool = False,
) -> None:
    order = [1, 2, 0] if region_order is None else region_order
    run_obj = None
    if has_run:
        run_obj = {
            "currency": 14,
            "skullTeeth": 2,
            "playerLives": lives,
            "maxPlayerLives": 2,
            "regionTier": region_tier,
            "regionOrder": {"$plength": len(order), "$pcontent": order},
            "currentNodeId": 1,
            "completed": completed,
            "gaveUp": gave_up,
            "runIntroCompleted": True,
            "playerDeck": {
                "cardIds": {"$rlength": 2, "$rcontent": ["Wolf", "Stoat"]},
                "cardIdModInfos": {"$rlength": 0, "$rcontent": []},
            },
            "map": {"nodeData": {"$rlength": 0, "$rcontent": []}},
        }
    payload = {
        "$type": "0|SaveFile, Assembly-CSharp",
        "ascensionActive": ascension,
        "currentScene": "GBC_Starting_Island",
        "storyEvents": {"completedEvents": {"$rlength": 0, "$rcontent": []}},
        "dialogueData": {"eventData": {"$rlength": 0, "$rcontent": []}},
        "unlockedAchievements": {"$rlength": 0, "$rcontent": []},
        "ascensionData": {
            "currentRun": run_obj,
            "currentRunSeed": 12345,
            "challengeLevel": 1,
            "activeChallenges": {"$rlength": 0, "$rcontent": []},
            "conqueredChallenges": {"$rlength": 0, "$rcontent": []},
            "conqueredStarterDecks": {"$rlength": 0, "$rcontent": []},
            "stats": {
                "allTimeStats": {"$rlength": 1, "$rcontent": [{"type": 4, "value": 12}]},
                "currentRunStats": {"$rlength": 0, "$rcontent": []},
            },
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize(
    ("lang_code", "expected_map", "expected_obj"),
    [
        ("en", "Transfiguration Courtyard", "The Daedalian Keys"),
        ("ru", "Двор трансфигурации", "Хитроумные ключи"),
    ],
)
def test_hogwarts_legacy_reads_sgl_place_and_focus_objective(tmp_path, monkeypatch, lang_code, expected_map, expected_obj):
    monkeypatch.setenv("CONTINUE_LANG", lang_code)
    sav = tmp_path / "HL-00-12.sav"
    _make_hl_save(sav, focus_mission="COM_19")
    (tmp_path / "SaveGameList.sav").write_bytes(
        _make_sgl(
            [
                ("HL-00-10", True, "Overland", "COM_05_QuestTitle"),
                ("HL-00-12", True, "HOG_TransfigurationCourtyard", "COM_19_TheDaedalianKeys_QuestTitle"),
            ]
        )
    )

    card = hogwarts_legacy.read(sav)
    assert card["place"] == expected_map
    assert card["objective"] == expected_obj
    assert "place" in card["proven"]
    assert "place" not in card["unproven"]
    assert "objective" in card["proven"]
    assert "objective" not in card["unproven"]

    prog = dict(card["progress"])
    prog["objective_desc"] = card["objective"]
    block = hubcard.block_from_save(
        {"place": card["place"], "observed_at": card["observed_at"], "progress": prog, "unproven": card["unproven"]}
    )
    assert block is not None
    assert block["title"] == expected_map
    assert block["detail"] == expected_obj


def test_hogwarts_legacy_hides_place_without_sgl_or_with_unknown_or_corrupt_sgl(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sav = tmp_path / "HL-00-10.sav"
    _make_hl_save(sav, focus_mission=None)

    # No SaveGameList.sav and no FocusMission -> both stay None and unproven
    card = hogwarts_legacy.read(sav)
    assert card["place"] is None
    assert card["objective"] is None
    assert "place" in card["unproven"]
    assert "objective" in card["unproven"]

    # Corrupt SaveGameList.sav must not crash and leaves place=None
    (tmp_path / "SaveGameList.sav").write_bytes(b"NOT_GVAS_GARBAGE")
    card_corrupt = hogwarts_legacy.read(sav)
    assert card_corrupt["place"] is None
    assert card_corrupt["facts"]

    # Unused slot or unknown internal map stays hidden
    (tmp_path / "SaveGameList.sav").write_bytes(
        _make_sgl([("HL-00-10", False, "HOG_TransfigurationCourtyard", "UNKNOWN")])
    )
    assert hogwarts_legacy.read(sav)["place"] is None

    (tmp_path / "SaveGameList.sav").write_bytes(
        _make_sgl([("HL-00-10", True, "INTERNAL_UNMAPPED_ROOM_99", "UNKNOWN")])
    )
    assert hogwarts_legacy.read(sav)["place"] is None


@pytest.mark.parametrize(
    ("lang_code", "tier", "order", "expected_place"),
    [
        ("en", 0, [1, 2, 0], "The Wetlands"),
        ("en", 1, [1, 2, 0], "The Snow Line"),
        ("en", 2, [1, 2, 0], "The Woodlands"),
        ("ru", 0, [1, 2, 0], "Болотистый край"),
        ("ru", 1, [1, 2, 0], "Снеговая линия"),
        ("ru", 2, [1, 2, 0], "Редколесье"),
    ],
)
def test_inscryption_ascension_active_run_resolves_region_order(tmp_path, monkeypatch, lang_code, tier, order, expected_place):
    monkeypatch.setenv("CONTINUE_LANG", lang_code)
    sav = tmp_path / "SaveFile.gwsave"
    _make_inscryption_save(sav, ascension=True, has_run=True, lives=2, region_tier=tier, region_order=order)

    card = inscryption.read(sav)
    assert card["place"] == expected_place
    assert "place" in card["proven"]
    assert "place" not in card["unproven"]

    block = hubcard.block_from_save(
        {"place": card["place"], "observed_at": card["observed_at"], "progress": card["progress"], "unproven": card["unproven"]}
    )
    assert block is not None
    assert block["title"] == expected_place


def test_inscryption_hides_place_for_dead_null_final_tier_and_story(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sav = tmp_path / "SaveFile.gwsave"

    # Dead run (lives=0)
    _make_inscryption_save(sav, ascension=True, has_run=True, lives=0, region_tier=1)
    dead = inscryption.read(sav)
    assert dead["place"] is None
    assert "place" in dead["unproven"]

    # Between runs (currentRun=null)
    _make_inscryption_save(sav, ascension=True, has_run=False)
    no_run = inscryption.read(sav)
    assert no_run["place"] is None
    assert "place" in no_run["unproven"]

    # Tier 3 (finale cabin / pirateville — no multi-stage fixture proof)
    _make_inscryption_save(sav, ascension=True, has_run=True, lives=2, region_tier=3, region_order=[1, 2, 0])
    tier3 = inscryption.read(sav)
    assert tier3["place"] is None
    assert "place" in tier3["unproven"]

    # Story mode (non-Ascension)
    _make_inscryption_save(sav, ascension=False, has_run=False)
    story = inscryption.read(sav)
    assert story["place"] is None
    assert "place" in story["unproven"]
