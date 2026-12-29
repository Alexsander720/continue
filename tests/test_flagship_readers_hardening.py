"""Wave 35 regressions: synthetic saves only; no games, network or personal saves."""
import importlib
import json
import math
import os
from pathlib import Path
import runpy
import struct
import sys
from functools import lru_cache

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "plugin/py_modules"), str(ROOT / "tests")]
from ddsaves import _common, _supergiant


@lru_cache(None)
def fixture(slug):
    """Reuse format writers, isolating the game suites' legacy import names."""
    original_path = sys.path[:]
    original_modules = {key: sys.modules.pop(key, None) for key in ("reader", "tables")}
    try:
        sys.path.insert(0, str(ROOT / "games" / slug))
        return runpy.run_path(str(ROOT / "games" / slug / "test_reader.py"), run_name="fixture_" + slug)
    finally:
        sys.path[:] = original_path
        for key, value in original_modules.items():
            sys.modules.pop(key, None)
            if value is not None:
                sys.modules[key] = value


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "CONTINUE_HOME", "DECKY_USER_HOME"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("CONTINUE_LANG", "en")
    monkeypatch.setenv("CONTINUE_OTHER_ACCOUNTS", "")
    monkeypatch.setenv("CONTINUE_LIBRARIES", "[]")
    monkeypatch.setattr(_common, "steam_roots", lambda: [])


def reader(slug):
    if slug == "gk2_game":
        return fixture("graveyard_keeper_2")["gk2_reader"]
    return importlib.import_module("ddsaves." + slug)


def strict(card):
    json.dumps(card, allow_nan=False)
    return card


def facts(card):
    return {row["id"]: row for row in card["facts"]}


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path


FALLBACK = [
    ("celeste", "0.celeste", "1.celeste"),
    ("cult_of_the_lamb", "meta_0.json", "meta_1.json"),
    ("cyberpunk2077", "ManualSave-0/metadata.9.json", "ManualSave-1/metadata.9.json"),
    ("dead_cells", "user_0.dat", "user_1.dat"),
    ("dispatch", "SaveSlot0.sav", "SaveSlot1.sav"),
    ("expedition_33", "EXPEDITION_0.sav", "EXPEDITION_1.sav"),
    ("fran_bow", "FranBow_0.save", "FranBow_1.save"),
    ("ghost_of_tsushima", "manual_0000.sav", "manual_0001.sav"),
    ("graveyard_keeper_2", "Steam_1.info", "Steam_2.info"),
    ("gk2_game", "Steam_1.info", "Steam_2.info"),
    ("hades", "Profile1.sav", "Profile2.sav"),
    ("hades2", "Profile1.sav", "Profile2.sav"),
    ("hollow_knight", "user1.dat", "user2.dat"),
    ("it_takes_two", "profile1/SaveData.Nuts", "profile2/SaveData.Nuts"),
    ("life_is_strange_double_exposure", "SaveSlot_1_header.sav", "SaveSlot_2_header.sav"),
    ("little_nightmares", "1638_SaveSlot1_meta.sav", "1638_SaveSlot2_meta.sav"),
    ("little_nightmares_2", "ProgressionMetaData_0.sav", "ProgressionMetaData_1.sav"),
    ("nine_sols", "saveslot0/flags.sav", "saveslot1/flags.sav"),
    ("stardew_valley", "Farm_1/SaveGameInfo", "Farm_2/SaveGameInfo"),
    ("until_dawn", "SaveGame0.sav", "SaveGame1.sav"),
]


def bundle(slug, path, monkeypatch):
    if slug in ("graveyard_keeper_2", "gk2_game"):
        t = fixture("graveyard_keeper_2")
        write(path.with_suffix(".dat"), t["_make_dat"]([("happiness", 3.0)]))
        return b'{"day":7,"graveyardQuality":-5}'
    t = fixture(slug)
    if slug == "celeste":
        return t["save"](t["PROLOGUE"])
    if slug == "cult_of_the_lamb":
        write(path.with_name(path.name.replace("meta_", "slot_")), json.dumps(t["world"]()).encode())
        return json.dumps(t["metadata"]()).encode()
    if slug == "cyberpunk2077":
        return t["description"]()
    if slug in ("dead_cells", "fran_bow"):
        return t["save"]()
    if slug == "until_dawn":
        from test_gvas_only import _build_ue4_gvas, _tag_ue4, _fstr
        trackers = b"".join(_tag_ue4(key, "MapProperty", struct.pack("<ii", 0, 0),
                                   _fstr("NameProperty") + _fstr("NameProperty"))
                            for key in ("ClueTracker", "TotemTracker", "ButterflyTracker"))
        game = _tag_ue4("GameSaveData", "StructProperty", trackers + _fstr("None"),
                        _fstr("GameSaveData") + bytes(16))
        return _build_ue4_gvas(game)
    if slug == "dispatch":
        return t["_build_minimal_dispatch_gvas"]()
    if slug == "expedition_33":
        from test_gvas_only import _build_ue4_gvas, _tag_ue4, _fstr
        key, quest = t["story"](2, 3)
        steps = struct.pack("<ii", 0, len(quest["ObjectivesStatus"]))
        steps += b"".join(_fstr(step) + _fstr(status) for step, status in quest["ObjectivesStatus"])
        quest_body = _tag_ue4("ObjectivesStatus", "MapProperty", steps,
                              _fstr("NameProperty") + _fstr("NameProperty")) + _fstr("None")
        quests = _tag_ue4("QuestStatuses", "MapProperty", struct.pack("<ii", 0, 1) + _fstr(key) + quest_body,
                         _fstr("NameProperty") + _fstr("StructProperty"))
        place = _tag_ue4("MapToLoad", "NameProperty", _fstr("Level_Goblu_Main_V5"))
        return _build_ue4_gvas(place + quests)
    if slug == "ghost_of_tsushima":
        return t["slot"]()
    if slug in ("hades", "hades2"):
        return t["save"](16 if slug == "hades" else 18, "Location_Home",
                         (30, 0, 0) if slug == "hades" else (30, 0, 0, 0, 0),
                         {"GameState": {}, "CurrentRun": t["underway"]()})
    if slug == "hollow_knight":
        return t["pack"](json.dumps({"playerData": t["player"](), "sceneData": {}}))
    if slug == "it_takes_two":
        return json.dumps({"LastSaveChapter": t["SPACE"]}).encode()
    if slug == "life_is_strange_double_exposure":
        number = path.stem.split("_")[1]
        write(path.with_name(f"SaveSlot_{number}.sav"), t["slot"](["EP1_S1_A"], []))
        return t["header"]("EP1_S1_A")
    if slug == "little_nightmares":
        return t["slot"](t["PRISON"])
    if slug == "little_nightmares_2":
        return t["progression"](t["SCHOOL"], deaths=3)
    if slug == "nine_sols":
        return t["save"](t["slot"](), {})
    if slug == "stardew_valley":
        return t["record"]()
    raise AssertionError(slug)


@pytest.mark.parametrize("slug,old_name,new_name", FALLBACK)
def test_corrupt_newest_retries_same_slot_bundle(tmp_path, monkeypatch, slug, old_name, new_name):
    mod = reader(slug)
    old, new = tmp_path / old_name, tmp_path / new_name
    raw = bundle(slug, old, monkeypatch)
    write(old, raw)
    write(new, bundle(slug, new, monkeypatch))
    os.utime(old, (1700000000, 1700000000))
    os.utime(new, (1700000100, 1700000100))
    assert Path(strict(mod.read(tmp_path))["source_path"]) == new
    expected = strict(mod.read(old))
    assert expected["progress"]
    # Retain Hades' header prefilter so corruption is detected during parsing.
    write(new, raw[:20] + b"\xff" * (len(raw) - 20) if slug in ("hades", "hades2")
          else b"CORRUPT" + bytes(len(raw)))
    os.utime(new, (1700000200, 1700000200))
    card = strict(mod.read(tmp_path))
    assert Path(card["source_path"]) == old
    assert card["progress"] == expected["progress"]
    assert card["facts"] == expected["facts"]
    assert not strict(mod.read(new))["facts"]


@pytest.mark.parametrize("slug", ["graveyard_keeper_2", "gk2_game", "cult_of_the_lamb", "little_nightmares_2"])
def test_fallback_never_borrows_another_profile_companion(tmp_path, slug):
    if slug in ("graveyard_keeper_2", "gk2_game"):
        t = fixture("graveyard_keeper_2")
        old = write(tmp_path / "Steam_1.info", b'{"day":7}')
        new = write(tmp_path / "Steam_2.info", b"corrupt")
        write(old.with_suffix(".dat"), t["_make_dat"]([("happiness", 3.0)]))
        write(new.with_suffix(".dat"), t["_make_dat"]([("happiness", 10.0)]))
        expected_field, expected_value = "happiness", 3
    elif slug == "cult_of_the_lamb":
        t = fixture(slug)
        old = write(tmp_path / "meta_0.json", json.dumps(t["metadata"]()).encode())
        new = write(tmp_path / "meta_1.json", b"corrupt")
        for slot, count in ((0, 20), (1, 40)):
            write(tmp_path / f"slot_{slot}.json", json.dumps(t["world"](
                Objectives=[t["quest"](33, "NAMES/Ratau", 50, count)])).encode())
        expected_field = expected_value = None
    else:
        t = fixture(slug)
        old = write(tmp_path / "ProgressionMetaData_111_0.sav", t["progression"](t["SCHOOL"]))
        new = write(tmp_path / "ProgressionMetaData_222_0.sav", b"corrupt")
        write(tmp_path / "MetaData_111.sav", t["profile"](["MASK_SCOUT"], []))
        write(tmp_path / "MetaData_222.sav", t["profile"](["MASK_TINCAN"], []))
        expected_field = expected_value = None
    os.utime(old, (1700000000,) * 2)
    os.utime(new, (1700000100,) * 2)
    mod = reader(slug)
    expected = strict(mod.read(old))
    actual = strict(mod.read(tmp_path))
    assert actual["facts"] == expected["facts"]
    assert actual["objective"] == expected["objective"]
    if expected_field:
        assert actual["progress"][expected_field] == expected_value
    elif slug == "cult_of_the_lamb":
        assert "20/50" in actual["objective"] and "40/50" not in actual["objective"]
    else:
        names = [cell["name"] for group in facts(actual)["hats"]["groups"] for cell in group["people"]]
        assert names == ["Raccoon cap"]


BAD = [float("nan"), float("inf"), -float("inf"), -1, 1.5, True, 2**80, "9" * 5000]


@pytest.mark.parametrize("value", BAD)
def test_it_takes_two_invalid_wins(tmp_path, value):
    path = tmp_path / "SaveData.Nuts"
    write(path, json.dumps({"LastSaveChapter": fixture("it_takes_two")["SPACE"],
                           "MinigameCounter.Plunger_MayWinsData": value}).encode())
    assert not strict(reader("it_takes_two").read(path))["facts"]


@pytest.mark.parametrize("value", [0, "0", 2, "27", 2.0, 2**31 - 1])
def test_it_takes_two_valid_wins(tmp_path, value):
    path = tmp_path / "SaveData.Nuts"
    write(path, json.dumps({"LastSaveChapter": fixture("it_takes_two")["SPACE"],
                           "MinigameCounter.Plunger_MayWinsData": value}).encode())
    assert strict(reader("it_takes_two").read(path))["progress"]["may_wins"] == int(value)


@pytest.mark.parametrize("error", [OverflowError, ValueError, TypeError, RecursionError])
def test_it_takes_two_public_boundary_contains_conversion_errors(tmp_path, monkeypatch, error):
    mod = reader("it_takes_two")
    path = write(tmp_path / "SaveData.Nuts", b"{}")
    def broken(*args):
        raise error("synthetic malformed data")
    monkeypatch.setattr(mod, "_card", broken)
    assert not strict(mod.read(path))["facts"]
    assert not strict(mod.read(tmp_path))["facts"]


@pytest.mark.parametrize("slug,filename", [("it_takes_two", "SaveData.Nuts"),
                                           ("graveyard_keeper_2", "bad.info"), ("gk2_game", "bad.info")])
@pytest.mark.parametrize("depth", [200, 50000])
@pytest.mark.parametrize("objects", [False, True])
def test_deep_json_file_and_directory(tmp_path, slug, filename, depth, objects):
    raw = ('{"child":' * depth + '0' + '}' * depth if objects else '[' * depth + '0' + ']' * depth)
    path = write(tmp_path / filename, raw.encode())
    assert not strict(reader(slug).read(path))["facts"]
    assert not strict(reader(slug).read(tmp_path))["facts"]


@pytest.mark.parametrize("slug", ["graveyard_keeper_2", "gk2_game"])
@pytest.mark.parametrize("value", BAD)
def test_gk2_nonnegative_integer_day(tmp_path, slug, value):
    path = write(tmp_path / "bad.info", json.dumps({"day": value}).encode())
    assert not strict(reader(slug).read(path))["facts"]


@pytest.mark.parametrize("slug", ["graveyard_keeper_2", "gk2_game"])
@pytest.mark.parametrize("date", ["01/01/0001 12:00:00 AM", "01/01/1601 12:00:00 AM",
                                  "01/01/1960 12:00:00 AM", "01/01/2101 12:00:00 AM", "garbage"])
def test_gk2_invalid_date_preserves_day_and_negative_quality(tmp_path, slug, date):
    path = write(tmp_path / "Steam_1.info", json.dumps({"day": 7, "graveyardQuality": -5, "saveDateTime": date}).encode())
    card = strict(reader(slug).read(path))
    assert card["progress"]["saved_at"] is None
    assert card["progress"]["day"] == 7
    assert facts(card)["graveyard_quality"]["value"] == "-5"


@pytest.mark.parametrize("slug", ["graveyard_keeper_2", "gk2_game"])
@pytest.mark.parametrize("embedded", [False, True])
def test_gk2_combines_nested_and_root_and_ranks_embedded_time(tmp_path, slug, embedded):
    old_info, new_info = {"day": 1}, {"day": 2}
    if embedded:
        old_info["saveDateTime"] = "12/27/2026 12:00:00 PM"
        new_info["saveDateTime"] = "12/28/2026 12:00:00 PM"
    old = write(tmp_path / "root.info", json.dumps(old_info).encode())
    new = write(tmp_path / "nested/new.info", json.dumps(new_info).encode())
    os.utime(old, (1700000200 if embedded else 1700000000,) * 2)
    os.utime(new, (1700000100,) * 2)
    card = strict(reader(slug).read(tmp_path))
    assert card["progress"]["day"] == 2
    assert Path(card["source_path"]) == new


@pytest.mark.parametrize("slug", ["hades", "hades2"])
@pytest.mark.parametrize("field", ["Health", "MaxHealth", "Mana", "MaxMana"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), 1e300, -1.0])
def test_hades_bad_hero_stats_are_hidden(tmp_path, slug, field, value):
    t = fixture(slug)
    run = t["underway"]()
    run["Hero"][field] = value
    path = write(tmp_path / "Profile1.sav", t["save"](16 if slug == "hades" else 18, "Location_Home",
                 (30, 0, 0) if slug == "hades" else (30, 0, 0, 0, 0), {"CurrentRun": run, "GameState": {}}))
    card = strict(reader(slug).read(path))
    assert card["place"]
    if field in ("Health", "MaxHealth"):
        assert "hit_points" not in facts(card)
    elif slug == "hades2":
        assert "magick" not in facts(card)


@pytest.mark.parametrize("slug", ["hades", "hades2"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), 1e300])
def test_hades_optional_counters_never_render_nonfinite(tmp_path, slug, value):
    t = fixture(slug)
    state = {"TimesCleared": value, "NumCerberusPettings": value, "FrogPetRunCount": value}
    path = write(tmp_path / "Profile1.sav", t["save"](16 if slug == "hades" else 18, "Location_Home",
                 (30, 0, 0) if slug == "hades" else (30, 0, 0, 0, 0), {"CurrentRun": t["home"](), "GameState": state}))
    card = strict(reader(slug).read(path))
    assert "petted" not in facts(card) and "escapes" not in facts(card)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_common_numeric_formatters_reject_nonfinite(value):
    with pytest.raises(ValueError):
        _common.num(value)
    assert _common.dur(value) == ""
    assert _supergiant.number(value) == 0


@pytest.mark.parametrize("ticks", ["9" * 400, "9" * 5000, "１２３４", "²", "-1", "1e99"])
def test_ds_invalid_metadata_ticks_use_safe_fallback(tmp_path, ticks):
    t = fixture("death_stranding_dc")
    path = write(tmp_path / "checkpoint.dat", t["make_checkpoint_dat"](mod_ticks=ticks))
    card = strict(reader("death_stranding_dc").read(path))
    assert card["progress"]["order_id"] == 14
    assert card["observed_at"] == path.stat().st_mtime


@pytest.mark.parametrize("value", [float("inf"), -float("inf"), float("nan"), "Infinity", "1e9999"])
def test_sts_nonfinite_completion_is_not_100_percent(tmp_path, value):
    write(tmp_path / "preferences/STSDataWatcher", b'{"WIN_COUNT":"1"}')
    write(tmp_path / "preferences/STSSaveSlots", json.dumps({"COMPLETION": value}).encode())
    card = strict(reader("slay_the_spire").read(tmp_path))
    assert "completion" not in card["progress"] and "completion" not in facts(card)


@pytest.mark.parametrize("rating", [4.994, 4.995, 4.999, 4.99999, 5.0, 5.0001, -0.0001])
def test_dispatch_rating_validates_before_rounding(tmp_path, rating):
    path = write(tmp_path / "SaveSlot0.sav", fixture("dispatch")["_build_minimal_dispatch_gvas"](rating=rating))
    card = strict(reader("dispatch").read(path))
    if not 0 <= rating <= 5:
        assert "branch_rating" not in card["progress"]
        assert "branch_rating" not in facts(card)
    else:
        raw = struct.unpack("<f", struct.pack("<f", rating))[0]
        assert card["progress"]["branch_rating"] == raw
        assert (facts(card)["branch_rating"]["value"] == "5 / 5") == (raw == 5)


def test_dispatch_explicit_bcp47_casing(tmp_path):
    path = write(tmp_path / "SaveSlot0.sav", fixture("dispatch")["_build_minimal_dispatch_gvas"]())
    mod = reader("dispatch")
    assert mod.read(path, language=" pt-BR ") == mod.read(path, language="pt-br")
    assert mod.read(path, language="pt-br")["chapter"] != mod.read(path, language="en")["chapter"]


@pytest.mark.parametrize("locale", _common.LANGUAGES)
@pytest.mark.parametrize("done", [20, float("nan"), float("inf"), -float("inf")])
def test_cult_localized_wool_progress_and_nonfinite_omission(tmp_path, monkeypatch, locale, done):
    monkeypatch.setenv("CONTINUE_LANG", locale)
    t = fixture("cult_of_the_lamb")
    path = write(tmp_path / "meta_0.json", json.dumps(t["metadata"]()).encode())
    write(tmp_path / "slot_0.json", json.dumps(t["world"](Objectives=[t["quest"](33, "NAMES/Ratau", 50, done)])).encode())
    card = strict(reader("cult_of_the_lamb").read(path))
    if math.isfinite(done):
        template = _common.select(_common.table("cult_of_the_lamb")["quest"]["wool_bet"])
        assert "20/50" in card["objective"]
        if "{done}" not in template:
            assert card["objective"].endswith(" (20/50)")
    else:
        assert card["objective"] is None
    assert card["place"]


@pytest.mark.parametrize("slug", ["celeste", "stardew_valley", "nine_sols", "death_stranding_dc"])
@pytest.mark.parametrize("seconds", [36_000_000, 36_000_001, 999999999])
def test_duration_cap_hides_outlier_without_replacing_it(tmp_path, slug, seconds):
    t = fixture(slug)
    if slug == "celeste":
        path = write(tmp_path / "0.celeste", t["save"](t["PROLOGUE"], ticks=seconds * 10_000_000))
    elif slug == "stardew_valley":
        path = write(tmp_path / "Farm_1/SaveGameInfo", t["record"](ms=seconds * 1000))
    elif slug == "nine_sols":
        path = write(tmp_path / "saveslot0/flags.sav", t["save"](t["slot"](playTime=seconds), {}))
    else:
        hours, rest = divmod(seconds, 3600)
        minutes, sec = divmod(rest, 60)
        path = write(tmp_path / "checkpoint.dat", t["make_checkpoint_dat"](
            title=f'Order in Progress: [Order No. 14] "Delivery" - {hours}:{minutes:02d}:{sec:02d}'))
    card = strict(reader(slug).read(path))
    assert card["progress"]
    if seconds <= 36_000_000:
        assert card["play_seconds"] == seconds
    else:
        assert card["play_seconds"] is None
        assert not {"play_seconds", "playtime_seconds", "play_time"} & facts(card).keys()
        assert not {"play_seconds", "playtime_seconds", "play_time"} & set(card["proven"])
        assert seconds not in card["progress"].values()


@pytest.mark.parametrize("value", BAD)
def test_nine_sols_rejects_invalid_integral_level(tmp_path, value):
    t = fixture("nine_sols")
    path = write(tmp_path / "saveslot0/flags.sav", t["save"](t["slot"](level=value), {}))
    assert not strict(reader("nine_sols").read(path))["facts"]


@pytest.mark.parametrize("value", [36_000_001, 10**400, float("inf"), float("nan"), -1])
def test_common_duration_cap(value):
    assert _common.play_seconds(value) is None
    assert _common.dur(value) == ""
