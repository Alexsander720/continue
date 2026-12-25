"""A save may hold text in the language the game is played in: such a card must not depend on one language."""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))

from ddsaves import horizon_forbidden_west, uncharted_lot  # noqa: E402


def uncharted(folder, *lines, minutes=121):
    raw = bytearray(0xA20)
    raw[:4] = bytes.fromhex("91ea0000")
    text = "\n".join(lines).encode("utf-8")
    raw[0x108:0x108 + len(text)] = text
    struct.pack_into("<I", raw, 0x9F0, minutes * 60000)
    path = folder / "W.save"
    path.write_bytes(raw)
    return uncharted_lot.read(path)


@pytest.mark.parametrize("lines,minutes,title", [
    (("5. Hector Alcázar", "18% Complete (2 hr 1 min)", "Collected 2 Treasures"), 121, "5. Hector Alcázar"),
    (("5. Гектор Алькасар", "18% Завершено (2 ч. 1 мин.)", "Найдено сокровищ: 2"), 121, "5. Hector Alcázar"),
    (("5. Kapitel fünf", "18 % abgeschlossen (2 Std. 1 Min.)", "2 Schätze gefunden"), 121, "5. Kapitel fünf"),
    (("5. Beşinci bölüm", "%18 Tamamlandı (2 sa 1 dk)", "2 Hazine Toplandı"), 121, "5. Beşinci bölüm"),
    (("5. Kapitel fünf", "18 % abgeschlossen (45 Min.)", "2 Schätze gefunden"), 45, "5. Kapitel fünf"),
])
def test_uncharted_in_any_language(tmp_path, monkeypatch, lines, minutes, title):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    out = uncharted(tmp_path, *lines, minutes=minutes)
    assert out["chapter"] == title
    assert out["progress"]["completion_percent"] == 18
    assert out["progress"]["treasures_collected"] == 2
    assert out["progress"]["play_time_minutes"] == minutes


@pytest.mark.parametrize("lines", [
    ("5. Hector Alcázar", "18% Complete (3 hr 1 min)", "Collected 2 Treasures"),       # not the time of the file
    ("5. Hector Alcázar", "118% Complete (2 hr 1 min)", "Collected 2 Treasures"),
    ("5. Hector Alcázar", "18% Complete (2 hr 1 min)", "Collected 2 of 9 Treasures"),  # not the text we know
    ("5. Hector Alcázar", "18% Complete (2 hr 1 min)"),
    ("", "18% Complete (2 hr 1 min)", "Collected 2 Treasures"),
])
def test_uncharted_shows_nothing_it_is_not_sure_of(tmp_path, lines):
    assert uncharted(tmp_path, *lines)["facts"] == []


@pytest.mark.parametrize("caption,level", [
    ("The Broken Sky - Level 11 - 02:58:46", 11),
    ("Сломанные небеса - 11-й уровень - 02:58:46", 11),
    ("Der zerbrochene Himmel - Stufe 11 - 02:58:46", 11),
    ("破碎的天空 - 11级 - 02:58:46", 11),
    ("The Broken Sky - Level - 02:58:46", None),
])
def test_horizon_in_any_language(tmp_path, caption, level):
    image = b"\0" * 16
    body = bytearray(0x194)
    text = caption.encode("utf-8")
    body[0x14:0x14 + len(text)] = text
    size = horizon_forbidden_west.HEADER_SIZE
    raw = body.ljust(size, b"\0")
    struct.pack_into("<4sIIII", raw, 0, b"GGDS", 1, horizon_forbidden_west.SAVE_TYPE_ID, 0, len(image))
    path = tmp_path / "manualsave0.dat"
    path.write_bytes(bytes(raw) + image)
    out = horizon_forbidden_west.read(path)
    assert out["chapter"] == caption.split(" - ")[0]
    assert out["progress"].get("aloy_level") == level
    assert out["progress"]["play_time_seconds"] == 10726
