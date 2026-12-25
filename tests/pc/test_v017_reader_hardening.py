"""Regression tests for v0.1.7 reader fuzz hardening and deck_saves appid guard."""
from __future__ import annotations

import importlib
import json
import os
import struct
import sys
import zlib
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "plugin" / "py_modules"
if str(MODULES) not in sys.path:
    sys.path.insert(0, str(MODULES))

from ddsaves import _common  # noqa: E402


def _fstr(text: str) -> bytes:
    raw = text.encode("utf-8") + b"\0"
    return struct.pack("<i", len(raw)) + raw


def _gvas_header(cls: str = "FuzzSave") -> bytes:
    return b"GVAS" + struct.pack("<ii", 2, 0) + bytes(10) + _fstr("") + struct.pack("<ii", 3, 0) + _fstr(cls)


def _deflate(raw: bytes) -> bytes:
    comp = zlib.compressobj(wbits=-15)
    return comp.compress(raw) + comp.flush()


def _pack_nine_sols(meta: dict) -> bytes:
    text = json.dumps(meta).encode("utf-8")
    return _deflate(b"\x93\xc0\xda" + struct.pack(">H", len(text)) + text + b"\x80")


def _make_dir_link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
        return
    except OSError:
        if os.name != "nt":
            pytest.skip("directory symlink unavailable")
    import _winapi

    _winapi.CreateJunction(str(target), str(link))


def test_spider_man_2_handles_short_dat1_and_oserror(tmp_path):
    from ddsaves import spider_man_2

    short_save = tmp_path / "slot0-s.save"
    short_save.write_bytes(b"short")
    card = spider_man_2.read(short_save)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None

    with mock.patch.object(spider_man_2, "read_bytes", side_effect=PermissionError("denied")):
        err_card = spider_man_2.read(short_save)
    assert isinstance(err_card, dict)
    assert err_card["facts"] == []
    assert "PermissionError" in (err_card.get("reason") or "")


def test_inscryption_handles_deeply_nested_json(tmp_path):
    from ddsaves import inscryption

    deep = tmp_path / "SaveFile.gwsave"
    deep.write_bytes(b"[" * 1400 + b"0" + b"]" * 1400)
    card = inscryption.read(deep)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None
    assert card.get("source_path") is None


def test_it_takes_two_handles_unhashable_chapter(tmp_path):
    from ddsaves import it_takes_two

    save = tmp_path / "SaveData.Nuts"
    save.write_text('{"LastSaveChapter": []}', encoding="utf-8")
    card = it_takes_two.read(save)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None


def test_little_nightmares_handles_empty_cpl_and_preserves_absent_cpl(tmp_path):
    from ddsaves import little_nightmares

    empty_cpl = tmp_path / "SaveSlot0_meta.sav"
    empty_cpl.write_bytes(
        _gvas_header("AtlasMetaState")
        + _fstr("None")
        + struct.pack("<ii", 0, 1)
        + _fstr("CPL")
        + struct.pack("<i", 0)
    )
    card = little_nightmares.read(empty_cpl)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None

    absent_cpl = tmp_path / "SaveSlot1_meta.sav"
    absent_cpl.write_bytes(
        _gvas_header("AtlasMetaState")
        + _fstr("None")
        + struct.pack("<ii", 0, 0)
    )
    ok_card = little_nightmares.read(absent_cpl)
    assert isinstance(ok_card, dict)
    assert ok_card["place"] is None
    assert ok_card["facts"] == [] and ok_card["progress"]["nomes"] == 0      # nothing found, nothing named


def test_nine_sols_handles_unhashable_scene_and_teleport_keys(tmp_path):
    from ddsaves import nine_sols

    bad_scene = tmp_path / "flags.sav"
    bad_scene.write_bytes(_pack_nine_sols({"atSceneGuid": []}))
    card = nine_sols.read(bad_scene)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None

    bad_tp = tmp_path / "flags_tp.sav"
    bad_tp.write_bytes(_pack_nine_sols({"atSceneGuid": None, "lastTeleportPointPath": [], "deathCount": []}))
    card2 = nine_sols.read(bad_tp)
    assert isinstance(card2, dict)
    assert card2["place"] is None


def test_slay_the_spire_handles_unhashable_level_name(tmp_path):
    from ddsaves import slay_the_spire

    save = tmp_path / "IRONCLAD.autosave"
    save.write_text('{"level_name": []}', encoding="utf-8")
    card = slay_the_spire.read(save)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None


def test_common_oversize_guards_reject_above_cap(tmp_path):
    oversize = tmp_path / "huge.sav"
    with oversize.open("wb") as stream:
        stream.write(b"{")
        stream.truncate(_common.MAX_SAVE_BYTES + 1)

    with pytest.raises(ValueError):
        _common.read_bytes(oversize)
    with pytest.raises(ValueError):
        _common.read_text(oversize)
    with pytest.raises(ValueError):
        _common.read_prefix(oversize, 16)
    with pytest.raises(ValueError):
        _common.read_prefix(oversize, -1)
    assert _common.newest([oversize]) is None


@pytest.mark.parametrize(
    ("slug", "filename"),
    [
        ("expedition_33", "EXPEDITION_0.sav"),
        ("god_of_war_ragnarok", "GOWRSAVE0"),
        ("hogwarts_legacy", "HL-00-00.sav"),
        ("hollow_knight", "user1.dat"),
        ("inscryption", "SaveFile.gwsave"),
        ("it_takes_two", "SaveData.Nuts"),
        ("life_is_strange_2", "GameSave_Slot1.sav"),
        ("life_is_strange_double_exposure", "SaveSlot_0_header.sav"),
        ("little_nightmares", "SaveSlot0_meta.sav"),
        ("little_nightmares_2", "ProgressionMetaData_0.sav"),
        ("nier_automata", "SlotData_0.dat"),
        ("nine_sols", "flags.sav"),
        ("reanimal", "UserMetaData.sav"),
        ("sally_face", "SallyFaceGameSave_0.save"),
        ("silent_hill_2", "SaveGameData_0.sav"),
        ("slay_the_spire", "IRONCLAD.autosave"),
        ("spider_man_2", "slot0-s.save"),
        ("the_last_of_us_part_ii", "SAVEFILE1/params.json"),
        ("uncharted_lot", "slot.save"),
        ("undertale", "file0"),
    ],
)
def test_readers_reject_oversize_file_without_reading_payload(tmp_path, slug, filename):
    reader = importlib.import_module(f"ddsaves.{slug}")
    target = tmp_path / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as stream:
        stream.write(b"{")
        stream.truncate(_common.MAX_SAVE_BYTES + 1)

    card = reader.read(target)
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card["place"] is None


def test_parent_link_or_junction_blocked_for_helpers_and_readers(tmp_path):
    from ddsaves import graveyard_keeper_2, it_takes_two, sally_face, spider_man_2, undertale

    outside = tmp_path / "outside"
    outside.mkdir()
    save_root = tmp_path / "save"
    save_root.mkdir()
    link = save_root / "linked"
    _make_dir_link(link, outside)

    canary = outside / "Steam_1.info"
    canary.write_text(
        json.dumps({"day": 77, "graveyardQuality": 10, "churchQuality": 12}),
        encoding="utf-8",
    )
    linked_canary = link / "Steam_1.info"

    assert _common._linked_path(linked_canary) is True
    assert _common.newest([linked_canary]) is None
    with pytest.raises(OSError):
        _common.read_bytes(linked_canary)
    with pytest.raises(OSError):
        _common.read_text(linked_canary)
    with pytest.raises(OSError):
        _common.read_prefix(linked_canary, 16)

    assert graveyard_keeper_2.read(linked_canary)["facts"] == []
    assert graveyard_keeper_2.read(link)["facts"] == []

    (outside / "SaveData.Nuts").write_text('{"LastSaveChapter": "unknown"}', encoding="utf-8")
    assert it_takes_two.read(link / "SaveData.Nuts")["facts"] == []

    (outside / "file0").write_text("Chara\n" + "1\n" * 548, encoding="utf-8")
    assert undertale.read(link / "file0")["facts"] == []

    (outside / "slot0-s.save").write_bytes(b"0" * 32)
    assert spider_man_2.read(link / "slot0-s.save")["facts"] == []

    (outside / "SallyFaceGameSave_0.save").write_bytes(b"invalid")
    assert sally_face.read(link / "SallyFaceGameSave_0.save")["facts"] == []


@pytest.mark.parametrize(
    ("bad_appid", "expected_exc"),
    [
        ("invalid", "ValueError"),
        (None, "TypeError"),
        (float("inf"), "OverflowError"),
        (float("nan"), "ValueError"),
        ([], "TypeError"),
        ({}, "TypeError"),
    ],
)
def test_deck_saves_read_guards_invalid_appid(tmp_path, bad_appid, expected_exc):
    import deck_saves

    before = getattr(deck_saves._CURRENT, "appid", None)
    result = deck_saves.read(bad_appid, str(tmp_path))
    assert isinstance(result, dict)
    assert result.get("error", "").startswith(expected_exc + ":")
    assert getattr(deck_saves._CURRENT, "appid", None) == before


def test_deck_saves_read_unknown_numeric_appid_still_returns_none(tmp_path):
    import deck_saves

    assert deck_saves.read(999999999, str(tmp_path)) is None
