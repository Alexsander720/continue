"""Regression checks for Graveyard Keeper 2 (AppID 4358690) runtime integration (v0.1.6)."""
from __future__ import annotations

import ast
import json
import os
import struct
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugin"
MODULES = PLUGIN / "py_modules"
if str(MODULES) not in sys.path:
    sys.path.insert(0, str(MODULES))
if str(ROOT / "pc") not in sys.path:
    sys.path.insert(0, str(ROOT / "pc"))


def _make_dat(variables: list[tuple[str, float]]) -> bytes:
    chunks = [b"\x00\x01GK2RT\x00"]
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


def test_gk2_registered_and_public_assets_in_sync():
    import deck_saves
    import public_game_assets as plugin_assets

    assert 4358690 in deck_saves.READERS
    assert 4358690 in plugin_assets.ALLOWED_APPIDS
    assert (ROOT / "pc/public_game_assets.py").read_bytes() == (
        MODULES / "public_game_assets.py"
    ).read_bytes()


@pytest.mark.parametrize(
    ("lang", "expected_labels"),
    [
        ("en", ["Day", "Graveyard", "Church", "Happiness"]),
        ("ru", ["День", "Кладбище", "Церковь", "Счастье"]),
        ("uk", ["День", "Кладовище", "Церква", "Щастя"]),
    ],
)
def test_gk2_runtime_localization_and_contract(tmp_path, monkeypatch, lang, expected_labels):
    from ddsaves import graveyard_keeper_2 as gk2

    _write_slot(
        tmp_path,
        "Steam_1",
        {
            "day": 117,
            "saveDateTime": "11/26/2026 08:15:30 PM",
            "isAutoSave": False,
            "gameSaveVersion": 4,
            "graveyardQuality": 23,
            "churchQuality": 29,
            "villageRep": 17,
            "townCitizens": 20,
        },
        _make_dat([("happiness", 10.0)]),
    )
    monkeypatch.setenv("CONTINUE_LANG", lang)
    card = gk2.read(tmp_path)
    assert [f["id"] for f in card["facts"]] == [
        "day",
        "graveyard_quality",
        "church_quality",
        "happiness",
    ]
    assert [f["label"] for f in card["facts"]] == expected_labels
    assert [f["value"] for f in card["facts"]] == ["117", "23", "29", "10"]
    assert all("/" not in f["value"] for f in card["facts"])  # no /20 cap
    assert card["place"] is None
    assert "village_rep" in card["unproven"] and "village_rep" not in card["proven"]
    assert "town_citizens" in card["unproven"] and "town_citizens" not in card["proven"]
    assert isinstance(card["observed_at"], float)
    assert card["source_path"].endswith("Steam_1.info")


def test_gk2_missing_dat_ambiguous_and_corrupt_inputs(tmp_path):
    from ddsaves import graveyard_keeper_2 as gk2

    # Missing .dat hides happiness, preserves other 3 facts
    no_dat = tmp_path / "no_dat"
    no_dat.mkdir()
    _write_slot(no_dat, "Steam_1", {"day": 42, "graveyardQuality": 12, "churchQuality": 18})
    c1 = gk2.read(no_dat)
    assert [f["id"] for f in c1["facts"]] == ["day", "graveyard_quality", "church_quality"]
    assert "happiness" in c1["unproven"]

    # Ambiguous happiness values in .dat are rejected
    ambig = tmp_path / "ambig"
    ambig.mkdir()
    _write_slot(
        ambig,
        "Steam_1",
        {"day": 43, "graveyardQuality": 12, "churchQuality": 18},
        _make_dat([("happiness", 3.0), ("happiness", 9.0)]),
    )
    c2 = gk2.read(ambig)
    assert c2["progress"]["happiness"] is None
    assert "happiness" in c2["unproven"]

    # Corrupt JSON / missing path
    bad = tmp_path / "bad.info"
    bad.write_text("{corrupt", encoding="utf-8")
    assert gk2.read(bad)["facts"] == []
    assert gk2.read(tmp_path / "missing.info")["facts"] == []


def test_gk2_find_picks_newest_across_candidate_dirs(tmp_path):
    from ddsaves import graveyard_keeper_2 as gk2

    d1, d2 = tmp_path / "lib1", tmp_path / "lib2"
    d1.mkdir()
    d2.mkdir()
    p1 = _write_slot(d1, "Steam_1", {"day": 5, "graveyardQuality": 1, "churchQuality": 1})
    p2 = _write_slot(d2, "Steam_2", {"day": 88, "graveyardQuality": 19, "churchQuality": 27})
    os.utime(p1, (1700000100, 1700000100))
    os.utime(p2, (1700000800, 1700000800))
    with mock.patch.object(gk2, "_candidate_dirs", return_value=[d1, d2]):
        card = gk2.read()
    assert card["progress"]["day"] == 88
    assert card["source_path"] == str(p2)


def test_gk2_sandbox_validate_card_and_icons(tmp_path, monkeypatch):
    from ddsaves import graveyard_keeper_2 as gk2
    from public_game_assets import seed_game_icons
    import reader_sandbox

    _write_slot(
        tmp_path,
        "Steam_1",
        {"day": 117, "graveyardQuality": 23, "churchQuality": 29},
        _make_dat([("happiness", 10.0)]),
    )
    monkeypatch.setenv("CONTINUE_LANG", "en")
    raw = gk2.read(tmp_path)
    # Emulate deck_saves._plain payload passed through reader_sandbox.validate_card
    wrapped = {
        "save": {
            "place": raw.get("place"),
            "objective": raw.get("objective"),
            "facts": raw.get("facts"),
            "unproven": raw.get("unproven"),
            "observed_at": raw.get("observed_at"),
            "source_path": raw.get("source_path"),
        },
        "facts": raw.get("facts"),
    }
    validated = reader_sandbox.validate_card(wrapped)
    assert validated is not None
    assert len(validated["facts"]) == 4

    # Verify all 4 icons resolve cleanly via seed_game_icons + main._apply_icons
    seed_dir = tmp_path / "data"
    seed_game_icons(PLUGIN / "assets/game_icons", seed_dir)
    manifest = json.loads((seed_dir / "icons/manifest.json").read_text(encoding="utf-8"))
    tree = ast.parse((PLUGIN / "main.py").read_text(encoding="utf-8"))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_apply_icons")
    ns = {"os": os, "DATA": str(seed_dir)}
    exec(compile(ast.Module(body=[method], type_ignores=[]), "main._apply_icons", "exec"), ns)
    plugin = types.SimpleNamespace(_icon_map=lambda: manifest)
    ns["_apply_icons"](plugin, validated, [4358690])
    for f in validated["facts"]:
        assert f["icon"].startswith("img:icons/4358690/")
        assert (seed_dir / f["icon"][4:].split("?")[0]).is_file()
