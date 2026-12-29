"""Wave 18: offline synthetic regressions for all thirteen audit finding groups.

No installed games or personal saves are used. Binary framing, SQLite storage,
proof contracts and card construction are exercised separately where useful.
"""
import copy
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import sys
import types
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves import (god_of_war_ragnarok as gow, hogwarts_legacy as hl,
                     horizon_forbidden_west as hfw, inscryption, life_is_strange_2 as lis,
                     reanimal, sally_face, silent_hill_2 as sh2, spider_man_2 as sm2,
                     undertale, until_dawn)
from ddsaves._common import LANGUAGES, percent, table
from tools.gate.check_cards import shown


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    """Make accidental discovery harmless, including helper libraries and Proton."""
    from ddsaves import _common
    monkeypatch.setenv("CONTINUE_LANG", "en")
    for name in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "CONTINUE_HOME", "DECKY_USER_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(_common, "steam_roots", lambda: [])
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))


def strict(card):
    json.dumps(card, allow_nan=False)
    return card


def facts(card):
    return {fact["id"]: fact for fact in card["facts"]}


def cells(card):
    return {cell["key"]: cell for fact in card["facts"]
            for group in fact.get("groups", []) for cell in group["people"]}


def fstr(value):
    data = value.encode("utf-8") + b"\0"
    return struct.pack("<i", len(data)) + data


def sh2_property(name, tree, value):
    # SH2 uses UE5 version 1008, before complete type names (1012).
    extra = b"".join(fstr(child[0]) for child in tree[1:])
    return fstr(name) + fstr(tree[0]) + struct.pack("<Q", len(value)) + extra + b"\0" + value


def sh2_slot(properties):
    payload = b"GVAS" + b"".join(properties)
    header = (b"VASb" + bytes(4) + struct.pack("<I", 0xDEAD0001) + fstr("/Script/SHProto.SHSaveGame")
              + bytes(4) + fstr("Manual") + bytes(16) + struct.pack("<q", 1) + bytes(8)
              + struct.pack("<Iq", 0xDEAD0001, 600000000) + fstr("ObservationDeck"))
    header = header[:4] + struct.pack("<i", len(header) - 10) + header[8:]
    compressed = zlib.compress(payload)
    return header + b"\1\2YDBx" + struct.pack("<II", len(compressed), len(payload)) + compressed


@pytest.mark.parametrize("field", ["HealthValue", "ReceivedDamage"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), -1.0])
def test_p1_01_sh2_nonfinite_binary_fields(tmp_path, field, value):
    path = tmp_path / "SaveGameData_0.sav"
    path.write_bytes(sh2_slot([sh2_property(field, ["FloatProperty"], struct.pack("<f", value))]))
    decoded = sh2.reader.state(path)["health" if field == "HealthValue" else "damage_received"]
    assert type(decoded) is float
    assert math.isnan(decoded) if math.isnan(value) else decoded == value
    card = strict(sh2.read(path))
    if field == "HealthValue":
        assert card["progress"]["health"] is None
        assert "sh2:health" not in cells(card)
        assert "health" not in card["proven"]
    else:
        assert card["progress"]["sh2_dossier"]["stats"]["damage_received"] is None


def test_p1_01_card_construction_is_guarded(tmp_path, monkeypatch):
    path = tmp_path / "fixture.sav"
    path.write_bytes(b"fixture")
    monkeypatch.setattr(sh2, "find", lambda _: path)
    monkeypatch.setattr(sh2.reader, "state", lambda _: {"items": [], "health": 40})
    assert strict(sh2.read(path))["facts"] == []


def test_sh2_valid_binary_float_fields(tmp_path):
    path = tmp_path / "SaveGameData_0.sav"
    path.write_bytes(sh2_slot([sh2_property("HealthValue", ["FloatProperty"], struct.pack("<f", 99.5)),
                               sh2_property("ReceivedDamage", ["FloatProperty"], struct.pack("<f", 123.75))]))
    card = strict(sh2.read(path))
    assert card["progress"]["health"] == 99.5
    assert cells(card)["sh2:health"]["done"] == 99
    assert card["progress"]["sh2_dossier"]["stats"]["damage_received"] == 124


@pytest.mark.parametrize("count,size", [(-1, 0), (100000, 0), (10001, 40004), (2, 4)])
def test_p1_02_uca_count_bound(tmp_path, monkeypatch, count, size):
    path = tmp_path / "UcaSave.sav"
    path.write_bytes(b"VHCA" + bytes(4) + struct.pack("<i", count) + bytes(size))
    def forbidden(*args):
        pytest.fail("unbounded count reached the string loop")
    monkeypatch.setattr(sh2.reader, "_read_fstr", forbidden)
    assert sh2.reader._extract_ucasave_file(path) == set()


def test_p1_02_uca_requires_advancement_and_keeps_fallback(tmp_path, monkeypatch):
    path = tmp_path / "UcaSave.sav"
    marker = b"\x0f\0\0\0GlimpsesOfPast\0" + struct.pack("<i4I", 1, 1, 2, 3, 4)
    path.write_bytes(b"VHCA" + bytes(4) + struct.pack("<i", 2) + bytes(8) + marker)
    calls = []
    def stalled(raw, position):
        calls.append(position)
        return "", position
    monkeypatch.setattr(sh2.reader, "_read_fstr", stalled)
    assert len(sh2.reader._extract_ucasave_file(path)) == 1
    assert len(calls) == 1


@pytest.mark.parametrize("count", [0, 1, 10000])
def test_p1_02_uca_valid_bounded_counts(tmp_path, monkeypatch, count):
    path = tmp_path / "UcaSave.sav"
    path.write_bytes(b"VHCA" + bytes(4) + struct.pack("<i", count) + bytes(count * 4))
    original = sh2.reader._read_fstr
    calls = []
    def read_string(raw, position):
        calls.append(position)
        return original(raw, position)
    monkeypatch.setattr(sh2.reader, "_read_fstr", read_string)
    assert sh2.reader._extract_ucasave_file(path) == set()
    assert len(calls) == count


@pytest.fixture
def sm_card(tmp_path, monkeypatch):
    path = tmp_path / "slot0.save"
    path.write_bytes(b"synthetic")
    data = {"ObjectiveSystem": {"SystemData": {"Obj": {"PlayerSelectedMission": 1}},
             "GraphDataTable": {"0": {"GraphAsset": 7, "NodeDataTable": {"1": {"NodeData": {"Obj": {"MissionState": "kActive"}}}}}}},
            "CollectibleSystemGame": {"TypeSaveData": {str(sm2.crc32(key)): {"NumCompleted": 1} for key in sm2.COUNTED_GROUPS}},
            "HeroSystem": {"DisplayLevel": 12}, "SaveFile": {"GamePercent": .995}, "DifficultySystem": {}}
    names = {"missions": {"1": {"mission": "GP_fixture", "title": {"ru": "Fixture mission"}, "completion_weight": 1,
              "description": {"ru": "Fixture goal"}, "override_district": "fixture"}},
             "districts": [{"district": "fixture", "name": {"ru": "Fixture district"}, "missions": {},
                            "estimates": {key: 2 for key in sm2.COUNTED_GROUPS}}],
             "meta": {"mission_graph_asset": "7", "difficulty": {}}}
    monkeypatch.setattr(sm2, "save_systems", lambda _: data)
    monkeypatch.setattr(sm2, "tables", lambda: names)
    return data, lambda: strict(sm2.read(path))


def test_p1_03_sm2_incompatible_graph_hides_names(sm_card):
    data, read = sm_card
    valid = read()
    assert (valid["place"], valid["chapter"], valid["objective"]) == ("Fixture district", "Fixture mission", "Fixture goal")
    data["ObjectiveSystem"]["GraphDataTable"]["0"]["GraphAsset"] = 0
    card = read()
    for key in ("place", "chapter", "objective"):
        assert card[key] is None and key not in card["proven"] and key in card["unproven"]


def uncharted_file(tmp_path, completion="18% Complete (2 hr 1 min)", treasure="Collected 2 Treasures"):
    raw = bytearray(0xA20)
    raw[:4] = bytes.fromhex("91ea0000")
    text = ("Fixture chapter\n" + completion + "\n" + treasure).encode()
    raw[0x108:0x108 + len(text)] = text
    struct.pack_into("<I", raw, 0x9F0, 121 * 60000)
    path = tmp_path / "fixture.save"
    path.write_bytes(raw)
    return path


def test_p1_04_uncharted_redirected_saved_games_first(tmp_path, monkeypatch):
    from ddsaves import uncharted_lot as uc
    # Replace only this module's os view, keeping pathlib portable on Linux CI.
    monkeypatch.setattr(uc, "os", types.SimpleNamespace(name="nt", environ=os.environ, path=os.path))
    monkeypatch.setenv("FIXTURE_SAVED_GAMES", str(tmp_path / "redirected"))
    class Key:
        def __enter__(self): return self
        def __exit__(self, *args): pass
    queries = []
    def query(key, name):
        queries.append(name)
        return "$FIXTURE_SAVED_GAMES/nested", 2
    monkeypatch.setitem(sys.modules, "winreg", types.SimpleNamespace(HKEY_CURRENT_USER=0, OpenKey=lambda *args: Key(), QueryValueEx=query))
    monkeypatch.setattr(uc, "proton_user", lambda _: [tmp_path / "proton"])
    folders = []
    for root in (tmp_path / "redirected/nested", tmp_path / "Saved Games", tmp_path / "proton/Saved Games"):
        folder = root / "Uncharted Legacy of Thieves Collection/users/123/1/saves"
        folder.mkdir(parents=True)
        folders.append(folder)
    source = uncharted_file(folders[0])
    assert uc.default_dirs() == folders
    assert queries == ["{4C5C32FF-BB9D-43b0-B5B4-2D72E54EAAA4}"]
    assert uc.find() == [source]
    assert strict(uc.read())["facts"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_p2_01_sally_scalar_gate_contract_without_spoilers(tmp_path, monkeypatch, language):
    monkeypatch.setenv("CONTINUE_LANG", language)
    path = tmp_path / "fixture.save"
    path.write_bytes(b"fixture")
    names = json.loads(sally_face.TABLE.read_text("utf-8"))
    scene_id, scene = next((k, v) for k, v in names["scenes"].items() if v.get("episode"))
    monkeypatch.setattr(sally_face.reader, "dump", lambda _: {"progress": {"scene_id": int(scene_id), "scene_name": scene["name"],
                        "inventory": []}, "profile": {"linked_variables": {"24": "0"}}})
    card = strict(sally_face.read(path))
    row = facts(card)["episode_left"]
    assert "groups" not in row
    assert shown(row) == [("episode_left", [row["value"]])]
    assert card["fact_sources"]["episode_left"] == "episode_achievements_left_count"
    assert not card["progress"]["episode_achievements_left"]
    assert row["value"] and card["progress"]["episode_achievements_left_count"] > 0


def dawn_props():
    names = table("until_dawn")
    return {"GameSaveVersionData": {"ChapterNameKey": "SMG013_65157"},
            "GlobalStateSaveData": {"StateBools": [(key, {"bValue": False}) for key in names["characters"]]},
            "GameSaveData": {"ClueTracker": [(key, "Locked") for key in names["clues"]],
                             "TotemTracker": [(key, "Locked") for key in names["totems"]], "ButterflyTracker": []}}


def test_p2_02_until_dawn_portraits_have_keyed_proof(tmp_path):
    props = dawn_props()
    props["GlobalStateSaveData"]["StateBools"][0][1]["bValue"] = True
    card = strict(until_dawn._card(props, tmp_path / "synthetic.sav"))
    states = card["progress"]["alive_states"]
    assert set(states) == {"Chris", "Ashley", "Emily", "Matt", "Mike", "Jessica", "Sam", "Josh"}
    assert "alive_states" in card["proven"] and sum(states.values()) == 7
    for person in facts(card)["alive_count"]["people"]:
        assert person["alive"] == states[person["key"]]
        assert card["fact_sources"][person["key"]] == "alive_states"


@pytest.mark.parametrize("tracker,field", [("ClueTracker", "clues"), ("TotemTracker", "totems"), ("ButterflyTracker", "butterflies")])
@pytest.mark.parametrize("conflicting", [False, True])
def test_p2_04_until_dawn_duplicate_trackers_are_omitted(tmp_path, tracker, field, conflicting):
    props = dawn_props()
    key = table("until_dawn")["butterflies"][0] if tracker == "ButterflyTracker" else props["GameSaveData"][tracker][0][0]
    props["GameSaveData"][tracker] = [(key, "Seen"), (key, "Locked" if conflicting else "Seen")] * 40
    card = strict(until_dawn._card(props, tmp_path / "fixture.sav"))
    assert field not in card["progress"] and field not in facts(card)
    assert "alive_states" in card["proven"]


def test_p2_03_gow_local_and_world_proof_and_icons(tmp_path):
    from test_god_of_war import APPLECORE, APPLECORE_LIST, slot
    local_key = APPLECORE_LIST["nornir_chests"][0]
    other_key = next(key for area, rows in table("god_of_war_ragnarok")["regions"].items() if int(area) != APPLECORE
                     for kind, key, _ in rows if kind == "nornir_chests")
    path = tmp_path / "GOWRSAVE0"
    path.write_bytes(slot(found={local_key: 1, other_key: 1}))
    card = strict(gow.read(path))
    counters = cells(card)
    assert counters["here_nornir_chests"]["value"] == "1/2"
    assert counters["nornir_chests"]["value"] == "2/35"
    for key, expected in (("here_nornir_chests", 1), ("nornir_chests", 2)):
        assert card["fact_sources"][key] == key and key in card["proven"]
        assert card["progress"][key] == expected
    manifest = json.loads((ROOT / "plugin/assets/game_icons/manifest.json").read_text("utf-8"))[str(gow.APPID)]
    assert manifest["here_nornir_chests"] == manifest["nornir_chests"]
    assert "here_nornir_chests" in card["nonmonotonic"]


def test_gow_all_local_icons_resolve_with_reader_assets_hidden(tmp_path, monkeypatch):
    from test_god_of_war import slot
    from reader_sandbox import validate_card
    from tools.build_site_cards import _apply_icons, Pictures, site_facts

    # Exercise the actual backend method through the site's existing loader.
    assets = ROOT / "plugin/assets/game_icons"
    icons = tmp_path / "data/icons"
    icons.mkdir(parents=True)
    shutil.copyfile(assets / "manifest.json", icons / "manifest.json")
    shutil.copytree(assets / str(gow.APPID), icons / str(gow.APPID))
    apply_icons = _apply_icons(icons.parent)
    monkeypatch.setattr(Pictures, "_copy", staticmethod(lambda src, dst: (dst.parent.mkdir(parents=True, exist_ok=True), shutil.copyfile(src, dst))))
    pictures = Pictures(tmp_path / "media", icons.parent)
    manifest = json.loads((icons / "manifest.json").read_text("utf-8"))[str(gow.APPID)]
    regions = table("god_of_war_ragnarok")["regions"]
    kinds = {kind for rows in regions.values() for kind, _, _ in rows}
    seen = set()
    open_path = Path.open

    def sandbox_open(path, *args, **kwargs):
        if path == assets / "manifest.json":
            raise FileNotFoundError("plugin/assets is not mounted in the reader sandbox")
        return open_path(path, *args, **kwargs)

    path = tmp_path / "GOWRSAVE0"
    for area in regions:
        # Unlock spoiler-sensitive kinds elsewhere while leaving this area empty.
        found = {key: 1 for other, rows in regions.items() if other != area for _, key, _ in rows}
        path.write_bytes(slot(area=int(area), found=found))
        with monkeypatch.context() as sandbox:
            sandbox.setattr(Path, "open", sandbox_open)
            card = validate_card(gow.read(path))
        assert card is not None and card["place"]
        apply_icons(card, gow.APPID)
        local = [cell for key, cell in cells(card).items() if key.startswith("here_")]
        for cell in local:
            key = cell["key"]
            seen.add(key.removeprefix("here_"))
            assert manifest[key] == manifest[key.removeprefix("here_")]
            assert cell["icon"].startswith("img:icons/" + manifest[key] + "?v=")
        site = site_facts(card["facts"], pictures, str(gow.APPID), {})
        site_local = [cell for fact in site if fact["id"] == "here" for cell in fact.get("cells", [])]
        assert len(site_local) == len(local)
        assert all(cell["icon"] and (pictures.media / cell["icon"]).is_file() for cell in site_local)
    assert seen == kinds  # Includes rifts, even though the 25 real saves do not show here_rifts.


BAD_NUMBERS = [True, -1, 1.5, "2", float("nan"), float("inf"), -float("inf")]


@pytest.mark.parametrize("value", [*BAD_NUMBERS, 0])
def test_p2_05_sm2_positive_integer_level(sm_card, value):
    data, read = sm_card
    data["HeroSystem"]["DisplayLevel"] = value
    card = read()
    assert card["progress"]["level"] is None and "level" not in card["proven"]
    assert "level" not in facts(card)
    assert "game_percent" in facts(card)


@pytest.mark.parametrize("value", [*BAD_NUMBERS, 3])
def test_p2_05_sm2_collectible_bounds(sm_card, value):
    data, read = sm_card
    for row in data["CollectibleSystemGame"]["TypeSaveData"].values():
        row["NumCompleted"] = value
    card = read()
    for field in ("spiderbots_done", "photos_done", "prowler_done"):
        assert card["progress"][field] is None and field not in card["proven"] and field not in facts(card)


@pytest.mark.parametrize("value", [True, "0.5", -1, float("nan"), float("inf")])
def test_p2_05_sm2_invalid_percentage_rejected(sm_card, value):
    data, read = sm_card
    data["SaveFile"]["GamePercent"] = value
    assert read()["facts"] == []


def inscryption_save(tmp_path, run, **extra):
    data = {"$type": "SaveFile, Assembly-CSharp", inscryption.T["ascension_flag"]: True,
            "ascensionData": {"currentRun": {"playerLives": 2, "maxPlayerLives": 3, "currency": 4,
                             "playerDeck": {"cardIds": []}, **run}, "challengeLevel": 2}, **extra}
    path = tmp_path / "SaveFile.gwsave"
    path.write_text(json.dumps(data), encoding="utf-8")
    return strict(inscryption.read(path))


@pytest.mark.parametrize("value", BAD_NUMBERS)
def test_p2_05_inscryption_currency(tmp_path, value):
    card = inscryption_save(tmp_path, {"currency": value})
    assert "teeth" not in facts(card)
    assert "ascension_run.currency" not in card.get("proven", [])


@pytest.mark.parametrize("lives,maximum", [(2, -1), (3, 2), (-1, 2), (0, 0), (True, 2), (2, True), (1.5, 3)])
def test_p2_05_inscryption_lives(tmp_path, lives, maximum):
    card = inscryption_save(tmp_path, {"playerLives": lives, "maxPlayerLives": maximum})
    assert "lives" not in facts(card)
    assert "ascension_run.playerLives" not in card.get("proven", [])


@pytest.mark.parametrize("field", ["seed", "skullTeeth", "regionTier", "gridX", "playTime"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_p2_05_inscryption_nonfinite_nested_values(tmp_path, field, value):
    run = {field: value}
    if field == "gridX":
        run = {"currentNodeId": 1, "map": {"nodeData": [{"id": 1, "gridX": value}]}}
    card = inscryption_save(tmp_path, run, **({"playTime": value} if field == "playTime" else {}))
    assert card["facts"] == []


def test_p2_05_inscryption_valid_resources_survive(tmp_path):
    card = inscryption_save(tmp_path, {"currency": 0, "playerLives": 1, "maxPlayerLives": 1})
    assert facts(card)["teeth"]["value"] == "0"
    assert facts(card)["lives"]["value"] == "1 / 1"


def hogwarts_file(tmp_path, gold, potions):
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("""
            CREATE TABLE MiscDataDynamic (DataOwner, DataName, DataValue);
            CREATE TABLE LocksDynamic (LockID);
            CREATE TABLE MissionDynamic (Type, MissionID, Text1);
            CREATE TABLE CollectionDynamic (ItemID, ItemState);
            CREATE TABLE MapLocationDataDynamic (MapLocationID, State);
            CREATE TABLE InventoryDynamic (CharacterID, ItemID, HolderID, Count);
        """)
        for (item, holder), count in zip(hl.IN_BAG.values(), (gold, potions)):
            db.execute("INSERT INTO InventoryDynamic VALUES ('Player0', ?, ?, ?)", (item, holder, count))
        path = tmp_path / "HL-00-00.sav"
        path.write_bytes(db.serialize())
    finally:
        db.close()
    return path


@pytest.mark.parametrize("value", [-1, 1.5, "5", None, float("inf"), -float("inf")])
@pytest.mark.parametrize("field", ["gold", "healing_potions"])
def test_p2_05_hogwarts_integer_nonnegative_aggregates(tmp_path, field, value):
    path = hogwarts_file(tmp_path, value if field == "gold" else 5, value if field != "gold" else 3)
    assert strict(hl.read(path))["facts"] == []


def test_p2_05_hogwarts_valid_resources(tmp_path):
    card = strict(hl.read(hogwarts_file(tmp_path, 42, 3)))
    assert card["progress"]["gold"] == 42 and card["progress"]["healing_potions"] == 3
    assert {"gold", "healing_potions"} <= facts(card).keys()


@pytest.mark.parametrize("field,values", [("episode_num", [0, -1, 6, True, 1.0]),
                                         ("collectibles_count", [-1, 31, 499, True, float("inf")]),
                                         ("journal_pages", [-1, 99]), ("episodes_completed", [-1, 6]),
                                         ("game_progress", [float("nan"), 101])])
def test_p2_05_lis_card_bounds(tmp_path, monkeypatch, field, values):
    path = tmp_path / "GameSave_Slot0.sav"
    path.write_bytes(b"fixture")
    for value in values:
        result = {"has_save": True, "episode_num": 1, field: value}
        monkeypatch.setattr(lis.reader, "dump", lambda _: result)
        assert strict(lis.read(path))["facts"] == []


def ue4_array(name, inner, count, contents):
    payload = struct.pack("<i", count) + contents
    return fstr(name) + fstr("ArrayProperty") + struct.pack("<Q", len(payload)) + fstr(inner) + b"\0" + payload


@pytest.mark.parametrize("count,payload", [(31, b""), (499, bytes(499)), (-1, b""), (2, b"\0")])
def test_p2_05_lis_array_framing_rejects_bad_counts_and_truncation(count, payload):
    with pytest.raises((ValueError, struct.error)):
        lis.reader._array(ue4_array("Items", "StructProperty", count, payload), "Items", 0, "StructProperty", 30)


def test_p2_05_lis_valid_arrays_and_public_episode(tmp_path):
    # UE4 struct arrays carry a dummy tag before the element payloads.
    dummy = fstr("Items") + fstr("StructProperty") + bytes(8) + fstr("LIS2CollectiblesSaveDataItem") + bytes(17)
    collectible = ue4_array("Items", "StructProperty", 2, dummy + fstr("None") * 2)
    assert len(lis.reader._array(collectible, "Items", 0, "StructProperty", 30)) == 2
    assert lis.reader._array(ue4_array("EpisodeCompletion", "BoolProperty", 5, b"\1\0\1\0\0"),
                             "EpisodeCompletion", 0, "BoolProperty", 5) == [True, False, True, False, False]
    # A real GEVASEND/zlib header with the two scalar property types this parser uses.
    episode = fstr("EpisodeNumber") + fstr("IntProperty") + struct.pack("<QB", 4, 0) + struct.pack("<i", 5)
    body = episode + fstr("None")
    header = bytes(12) + fstr("HeaderSaveData") + fstr("StructProperty") + struct.pack("<Q", len(body)) + fstr("LIS2GameSaveHeaderData") + bytes(17) + body
    path = tmp_path / "GameSave_Slot0.sav"
    path.write_bytes((b"GEVASEND" + bytes(0x4A - 8)) + zlib.compress(header))
    assert strict(lis.read(path))["progress"]["episode"] == 5
    # Exercise the array validation through the public reader too, with exact
    # range endpoints and enough payload bytes for every declared element.
    guid_dummy = fstr("SeenPages") + fstr("StructProperty") + bytes(8) + fstr("Guid") + bytes(17)
    arrays = (fstr("StatsSaveData") + ue4_array("EpisodeCompletion", "BoolProperty", 5, b"\1" * 5)
              + fstr("CurrentSubContextSaveData") + fstr("CollectiblesSaveData")
              + ue4_array("Items", "StructProperty", 30, dummy + fstr("None") * 30)
              + fstr("JournalSaveData") + ue4_array("SeenPages", "StructProperty", 98, guid_dummy + bytes(16 * 98)))
    path.write_bytes(b"GEVASEND" + bytes(0x4A - 8) + zlib.compress(header + arrays))
    progress = strict(lis.read(path))["progress"]
    assert (progress["episodes_completed"], progress["collectibles_count"], progress["journal_pages"], progress["game_progress"]) == (5, 30, 98, 100)


@pytest.mark.parametrize("episode", [-1, 0, 6])
def test_p2_05_lis_helper_rejects_episode(tmp_path, monkeypatch, episode):
    path = tmp_path / "GameSave_Slot0.sav"
    path.write_bytes(b"GEVASEND" + bytes(100))
    monkeypatch.setattr(lis.reader, "_decompress_save", lambda _: bytes(64))
    monkeypatch.setattr(lis.reader, "_parse_header", lambda _: {"EpisodeNumber": episode})
    assert lis.reader.dump(path)["has_save"] is False


@pytest.fixture
def reanimal_card(tmp_path, monkeypatch):
    profile = {"CollectibleRowNames": [], "LastSaveSlot": 0, "SaveSlotToMetadata": []}
    time = {"TotalPlayTime": 120.0}
    (tmp_path / "UserMetaData.sav").write_bytes(b"meta")
    (tmp_path / "Default_0.sav").write_bytes(b"game")
    monkeypatch.setattr(reanimal.gvas, "records", lambda raw: raw)
    monkeypatch.setattr(reanimal.gvas, "unwrap", lambda raw: {"PlayerProfile": profile} if raw == b"meta" else {"AEverholmIngameGameState": time})
    return profile, time, lambda: strict(reanimal.read(tmp_path))


def test_p2_05_reanimal_duplicate_malformed_and_over_total_rows(reanimal_card):
    profile, _, read = reanimal_card
    for rows in (["NotACollectible"] * 42, ["Poster_1"] * 2, [""], ["   "],
                 [1], "BirdHead", [f"Unknown_{n}" for n in range(42)],
                 [f"Poster_{n}" for n in range(21)]):
        profile["CollectibleRowNames"] = rows
        assert read()["facts"] == []


@pytest.mark.parametrize("rows", [["NotACollectible"], ["Mask_1", "Poster_1"],
                                  ["BugCatcherMask", "DefaultRabbitMask", "BirdHead"]])
def test_reanimal_unknown_collectibles_preserve_unaffected_fields(reanimal_card, rows):
    profile, time, read = reanimal_card
    profile["CollectibleRowNames"] = rows
    profile["SaveSlotToMetadata"] = [[0, {"CurrentChapterRowName": "DeadInTheWater"}]]
    time["TotalPlayTime"] = 720.0
    card = read()
    assert card["place"] == card["chapter"] == "Dead in the Water"
    assert facts(card)["chapter_num"]["value"] == "1/9"
    assert card["play_seconds"] == card["progress"]["active_gameplay_seconds"] == 720
    assert "active_gameplay_seconds" in facts(card)
    assert card["progress"]["posters"] == rows.count("Poster_1")
    assert "posters" in facts(card) and "posters" in card["proven"]
    for key in ("masks", "collected"):
        assert card["progress"][key] is None
        assert key not in facts(card) and key not in card["proven"]
        assert key not in card["fact_sources"] and key in card["unproven"]


def test_p2_05_reanimal_masks_only_from_table(reanimal_card):
    profile, _, read = reanimal_card
    mask = next(iter(reanimal.get_data()["masks"]))
    profile["CollectibleRowNames"] = [mask, "Poster_1"]
    card = read()
    assert (card["progress"]["masks"], card["progress"]["posters"], card["progress"]["collected"]) == (1, 1, 2)


@pytest.mark.parametrize("value", [True, "120", -1, float("nan"), float("inf"), -float("inf")])
def test_p2_05_reanimal_playtime(reanimal_card, value):
    _, time, read = reanimal_card
    time["TotalPlayTime"] = value
    card = read()
    assert card["play_seconds"] is None
    assert "active_gameplay_seconds" not in card["proven"]
    assert "active_gameplay_seconds" not in facts(card)


@pytest.mark.parametrize("field", ["CurrentChapterRowName", "BoyEquippedMaskName", "GirlEquippedMaskName"])
@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), -1])
def test_p2_05_reanimal_numeric_row_names_never_leak(reanimal_card, field, value):
    profile, _, read = reanimal_card
    if field == "CurrentChapterRowName":
        profile["SaveSlotToMetadata"] = [(0, {field: value})]
    else:
        profile[field] = value
    assert read()["facts"] == []


@pytest.fixture
def sh2_card(tmp_path, monkeypatch):
    path = tmp_path / "fixture.sav"
    path.write_bytes(b"fixture")
    state = {"items": {"HealthDrink": 1, "Syringe": 2}, "health": 50, "location_tag": "ObservationDeck"}
    monkeypatch.setattr(sh2, "find", lambda _: path)
    monkeypatch.setattr(sh2.reader, "state", lambda _: state)
    return state, lambda: strict(sh2.read(path))


@pytest.mark.parametrize("field", ["health", "damage_received"])
@pytest.mark.parametrize("value", [True, "50", -1, float("nan"), float("inf"), -float("inf")])
def test_p2_05_sh2_numeric_fields(sh2_card, field, value):
    state, read = sh2_card
    state[field] = value
    card = read()
    if field == "health":
        assert "health" not in card["proven"] and "sh2:health" not in cells(card)
    else:
        assert card["progress"]["sh2_dossier"]["stats"][field] is None


@pytest.mark.parametrize("field", ["items", "ammo_loaded", "weapon_kills"])
@pytest.mark.parametrize("value", BAD_NUMBERS)
def test_p2_05_sh2_inventory_and_ammo_counts(sh2_card, field, value):
    state, read = sh2_card
    state[field] = {"HealthDrink" if field == "items" else "Pistol": value}
    assert read()["facts"] == []


@pytest.mark.parametrize("quantity", [-1, 0, 2])
def test_p2_05_sh2_binary_inventory_quantity(tmp_path, quantity):
    row = (sh2_property("ItemRowName", ["NameProperty"], fstr("HealthDrink"))
           + sh2_property("Quantity", ["IntProperty"], struct.pack("<i", quantity)) + fstr("None"))
    dummy = fstr("CollectedItems") + fstr("StructProperty") + bytes(8) + fstr("Item") + bytes(17)
    path = tmp_path / "SaveGameData_0.sav"
    path.write_bytes(sh2_slot([sh2_property("CollectedItems", ["ArrayProperty", ["StructProperty"]], struct.pack("<i", 1) + dummy + row)]))
    card = strict(sh2.read(path))
    if quantity < 0:
        assert card["progress"]["healing_drinks"] is None
        assert "sh2:drinks" not in cells(card)
    else:
        assert card["progress"]["healing_drinks"] == quantity
        assert cells(card)["sh2:drinks"]["done"] == quantity


@pytest.mark.parametrize("property_name", ["WeaponsAmmoCounts", "WeaponToKillsMap"])
def test_p2_05_sh2_binary_negative_ammo_and_kills_rejected(tmp_path, property_name):
    value = struct.pack("<ii", 0, 1) + fstr("Pistol") + struct.pack("<i", -1)
    path = tmp_path / "SaveGameData_0.sav"
    path.write_bytes(sh2_slot([sh2_property(property_name, ["MapProperty", ["NameProperty"], ["IntProperty"]], value)]))
    assert strict(sh2.read(path))["facts"] == []


def test_p2_05_sh2_health_upper_bound(sh2_card):
    state, read = sh2_card
    state["health"] = 101
    card = read()
    assert card["progress"]["health"] is None and "sh2:health" not in cells(card)


@pytest.mark.parametrize("field", ["kills_melee", "kills_ranged", "shots_fired", "dodges", "distance_cm", "playtime_seconds", "map_items_investigated"])
def test_p2_05_sh2_nonnegative_integer_stats(sh2_card, field):
    state, read = sh2_card
    for value in (-1, True, float("nan"), 1.5):
        state[field] = value
        dossier = read()["progress"]["sh2_dossier"]
        key = {"distance_cm": "distance_km", "playtime_seconds": "play_seconds", "map_items_investigated": "investigated"}.get(field, field)
        assert (dossier if field == "playtime_seconds" else dossier["stats"])[key] is None


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("value", [0, 99.5, 99.95, 99.9999, 100])
def test_p2_07_sh2_health_never_rounds_up(sh2_card, monkeypatch, language, value):
    monkeypatch.setenv("CONTINUE_LANG", language)
    state, read = sh2_card
    state["health"] = value
    card = read()
    cell = cells(card)["sh2:health"]
    assert cell["value"] == percent(value) and cell["done"] == int(value)
    assert card["progress"]["health"] == value
    assert card["progress"]["sh2_dossier"]["health"] == value
    assert (cell["done"] == 100) == (value == 100)


@pytest.mark.parametrize("language", LANGUAGES)
def test_p2_08_sh2_localized_photo_titles_and_difficulty_table(sh2_card, monkeypatch, language):
    from ddsaves._common import localize, select
    monkeypatch.setenv("CONTINUE_LANG", language)
    state, read = sh2_card
    state.update(items={"Reflections_Photo_1": 1}, combat_difficulty_id=0, puzzle_difficulty_id=2)
    original = copy.deepcopy(sh2.NAMES)
    # The shipped table has no difficulty section. Verify table preference and
    # fallback independently, without inventing translations absent from assets.
    original["difficulty"] = {"0": {language: "fixture light", "en": "Light"}, "2": {language: "fixture hard", "en": "Hard"}}
    monkeypatch.setattr(sh2, "NAMES", original)
    dossier = read()["progress"]["sh2_dossier"]
    assert dossier["photos"]["list"][0]["title"] == localize(original)["items"]["Reflections_Photo_1"]
    assert dossier["combat_difficulty"] == select(original["difficulty"]["0"])
    assert dossier["puzzle_difficulty"] == select(original["difficulty"]["2"])
    original.pop("difficulty")
    dossier = read()["progress"]["sh2_dossier"]
    assert dossier["combat_difficulty"] == select({code: rows[0] for code, rows in sh2.DIFF_LABELS.items()})


def horizon_file(tmp_path, level="Level 12", time="00:01:00"):
    raw = bytearray(hfw.HEADER_SIZE)
    struct.pack_into("<4sIIII", raw, 0, b"GGDS", 1, hfw.SAVE_TYPE_ID, 0, 0)
    caption = f"Fixture quest - {level} - {time}".encode()
    raw[0x14:0x14 + len(caption)] = caption
    path = tmp_path / "manualsave0.dat"
    path.write_bytes(raw)
    return path


@pytest.mark.parametrize("level", ["Level -12", "Stufe -12", "-12级"])
def test_p2_06_horizon_preserves_negative_sign(tmp_path, level):
    card = strict(hfw.read(horizon_file(tmp_path, level)))
    assert "aloy_level" not in card["progress"] and "aloy_level" not in card["proven"]
    assert card["progress"]["play_time_seconds"] == 60


@pytest.mark.parametrize("completion,treasure", [("-1% Complete (2 hr 1 min)", "Collected 2 Treasures"),
                                                   ("%-1 Complete (2 hr 1 min)", "Collected 2 Treasures"),
                                                   ("18% Complete (2 hr 1 min)", "Collected -2 Treasures"),
                                                   ("1000% Complete (2 hr 1 min)", "Collected 2 Treasures")])
def test_p2_06_uncharted_signed_bounds(tmp_path, completion, treasure):
    from ddsaves import uncharted_lot
    assert strict(uncharted_lot.read(uncharted_file(tmp_path, completion, treasure)))["facts"] == []


@pytest.mark.parametrize("seconds,expected", [(60, True), (0x7fffffff, True), (0x80000000, False), (1e299, False)])
def test_p2_09_undertale_duration_ceiling_preserves_other_fields(tmp_path, seconds, expected):
    lines = ["Fixture"] + ["0"] * (len(undertale.LINES) - 1)
    for key, value in {"lv": 1, "max_hp": 20, "frames": seconds * 30}.items():
        lines[undertale.LINES.index(key)] = str(value)
    path = tmp_path / "file0"
    path.write_text("\n".join(lines), encoding="utf-8")
    card = strict(undertale.read(path))
    assert ("save_time" in facts(card)) == expected
    assert ("play_seconds" in card["progress"]) == expected
    assert card["progress"]["lv"] == 1


@pytest.mark.parametrize("time,expected", [("00:01:00", True), ("596523:14:07", True),
                                            ("596523:14:08", False), ("999999:00:00", False)])
def test_p2_09_horizon_duration_ceiling(tmp_path, time, expected):
    card = strict(hfw.read(horizon_file(tmp_path, time=time)))
    assert ("play_time_seconds" in card["progress"]) == expected
    assert ("play_time_seconds" in card["proven"]) == expected
    assert card["progress"]["aloy_level"] == 12
