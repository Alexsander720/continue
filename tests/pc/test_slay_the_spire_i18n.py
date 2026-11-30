"""Regression tests for Slay the Spire 7-language localization from desktop-1.0.jar."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "plugin" / "py_modules"
if str(MODULES) not in sys.path:
    sys.path.insert(0, str(MODULES))

from ddsaves import slay_the_spire  # noqa: E402

CYRILLIC = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")


def _make_sts_dir(root: Path, *, level_name: str = "Exordium", char_file: str = "THE_SILENT.autosave") -> Path:
    saves = root / "saves"
    prefs = root / "preferences"
    saves.mkdir(parents=True, exist_ok=True)
    prefs.mkdir(parents=True, exist_ok=True)
    autosave = {
        "act_num": 1,
        "floor_num": 9,
        "current_health": 54,
        "max_health": 70,
        "gold": 145,
        "ascension_level": 4,
        "level_name": level_name,
        "seed": 42,
        "play_time": 600,
    }
    (saves / char_file).write_text(json.dumps(autosave), encoding="utf-8")
    (prefs / "STSDataTheSilent").write_text(json.dumps({"WIN_COUNT": "3", "ASCENSION_LEVEL": "5"}), encoding="utf-8")
    (prefs / "STSDataWatcher").write_text(json.dumps({"WIN_COUNT": "2", "ASCENSION_LEVEL": "3"}), encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("lang_code", "expected_place", "expected_char", "expected_wins_part"),
    [
        ("en", "Exordium", "The Silent", "The Silent: 3"),
        ("ru", "Преддверие", "Безмолвная", "Безмолвная: 3"),
        ("uk", "Ворота", "Тиша", "Тиша: 3"),
        ("de", "Exordium", "Die Stille", "Die Stille: 3"),
        ("es", "Exordium", "La Silenciosa", "La Silenciosa: 3"),
        ("pt-br", "Exórdio", "A Sorrateira", "A Sorrateira: 3"),
        ("zh-cn", "塔底", "静默猎手", "静默猎手: 3"),
    ],
)
def test_slay_the_spire_all_seven_languages(tmp_path, monkeypatch, lang_code, expected_place, expected_char, expected_wins_part):
    monkeypatch.setenv("CONTINUE_LANG", lang_code)
    save_dir = _make_sts_dir(tmp_path)
    card = slay_the_spire.read(save_dir)

    assert card["place"] == expected_place
    assert card["progress"]["character"] == expected_char
    facts_by_id = {f["id"]: f for f in card["facts"]}
    assert facts_by_id["character"]["value"] == expected_char
    assert expected_wins_part in facts_by_id["wins"]["value"]
    assert expected_char in facts_by_id["unlocked_ascension"]["value"]

    if lang_code not in ("ru", "uk"):
        all_text = [card["place"]] + [f["label"] for f in card["facts"]] + [str(f["value"]) for f in card["facts"]]
        for text in all_text:
            assert not CYRILLIC.search(str(text)), f"Cyrillic leaked in {lang_code}: {text!r}"


@pytest.mark.parametrize(
    ("dungeon_id", "expected_en"),
    [
        ("Exordium", "Exordium"),
        ("TheCity", "The City"),
        ("TheBeyond", "The Beyond"),
        ("TheEnding", "The Ending"),
    ],
)
def test_slay_the_spire_en_dungeons_and_watcher(tmp_path, monkeypatch, dungeon_id, expected_en):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    save_dir = _make_sts_dir(tmp_path, level_name=dungeon_id, char_file="WATCHER.autosave")
    card = slay_the_spire.read(save_dir)
    assert card["place"] == expected_en
    assert card["progress"]["character"] == "The Watcher"
    assert not any(CYRILLIC.search(f"{f['label']} {f['value']}") for f in card["facts"])
