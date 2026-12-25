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


def _make_hl_save(path: Path, focus_mission: str | None = "COM_05", step: str = "Get_Items", points=(), items=()) -> None:
    db_path = path.with_suffix(".sqlite.tmp")
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE MiscDataDynamic (DataOwner TEXT, DataName TEXT, DataValue TEXT);
        CREATE TABLE InventoryDynamic (CharacterID TEXT, ItemID TEXT, HolderID TEXT, Count INTEGER);
        CREATE TABLE LocksDynamic (LockID TEXT);
        CREATE TABLE MissionDynamic (Type TEXT, MissionID TEXT, Text1 TEXT);
        CREATE TABLE CollectionDynamic (CategoryID TEXT, SubcategoryID TEXT, ItemID TEXT, ItemState TEXT);
        CREATE TABLE MapLocationDataDynamic (MapLocationID TEXT, State INTEGER);
        """
    )
    con.execute("INSERT INTO MiscDataDynamic VALUES ('Player', 'HouseID', 'Gryffindor')")
    con.execute("INSERT INTO MiscDataDynamic VALUES ('Player', 'World', 'Overland')")
    con.execute("INSERT INTO LocksDynamic VALUES ('Progression_PlayerLevel12')")
    con.execute("INSERT INTO InventoryDynamic VALUES ('Player0', 'Knuts', 'ResourceInventory', 450)")
    con.execute("INSERT INTO InventoryDynamic VALUES ('Player0', 'WoundCleaning', 'HealthPotionStorage', 6)")
    con.executemany("INSERT INTO MapLocationDataDynamic VALUES (?, ?)", points)
    con.executemany("INSERT INTO CollectionDynamic VALUES ('', '', ?, ?)", items)
    if focus_mission:
        con.execute("INSERT INTO MissionDynamic VALUES ('FocusMission', '', ?)", (focus_mission,))
        con.execute("INSERT INTO MissionDynamic VALUES ('Main', ?, ?)", (focus_mission, step))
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
    level: int = 1,
    challenges: tuple = (),
    decks: tuple = (),
    wins: int = 0,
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
            "challengeLevel": level,
            "activeChallenges": {"$rlength": 0, "$rcontent": []},
            "conqueredChallenges": {"$rlength": len(challenges), "$rcontent": list(challenges)},
            "conqueredStarterDecks": {"$rlength": len(decks), "$rcontent": list(decks)},
            "stats": {
                "allTimeStats": {"$rlength": 2, "$rcontent": [{"type": 4, "value": 12}, {"type": 0, "value": wins}]},
                "currentRunStats": {"$rlength": 0, "$rcontent": []},
            },
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize(
    ("lang_code", "expected_map", "expected_quest", "expected_obj"),
    [
        ("en", "Transfiguration Courtyard", "Gobs of Gobstones", "Find Zenobia's Gobstones"),
        ("ru", "Двор трансфигурации", "Целая куча плюй-камней", "Найдите плюй-камни Зенобии"),
        ("de", "Verwandlungshof", "Jede Menge Koboldsteine", "Finde Zenobias Koboldsteine"),
    ],
)
def test_hogwarts_legacy_reads_place_quest_and_task(tmp_path, monkeypatch, lang_code, expected_map, expected_quest, expected_obj):
    monkeypatch.setenv("CONTINUE_LANG", lang_code)
    sav = tmp_path / "HL-00-12.sav"
    _make_hl_save(sav)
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
    assert (card["chapter"], card["objective"]) == (expected_quest, expected_obj)
    assert {"place", "chapter", "objective"} <= set(card["proven"])

    prog = dict(card["progress"])
    prog["objective_desc"] = card["objective"]
    block = hubcard.block_from_save(
        {"place": card["place"], "observed_at": card["observed_at"], "progress": prog, "chapter": card["chapter"], "unproven": card["unproven"]}
    )
    assert (block["title"], block["sub"], block["detail"]) == (expected_map, expected_quest, expected_obj)


def test_hogwarts_legacy_counts_only_what_is_done(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sav = tmp_path / "HL-00-12.sav"
    _make_hl_save(sav, step="Somewhere else", points=[("SphinxPuzzle_A", 11), ("SphinxPuzzle_B", 3), ("FlyingBroom_Balloon_A", 11), ("Vault_A", 11)],
                  items=[("BeechWood", "Obtained"), ("ailsatravers", "Obtained"), ("Ashwinder_Scout", "Known")])
    card = hogwarts_legacy.read(sav)
    assert (card["chapter"], card["objective"]) == ("Gobs of Gobstones", None)       # a step the tables do not name
    facts = {fact["id"]: fact for fact in card["facts"]}
    cells = {row: [(cell["name"], cell["value"]) for cell in facts[row]["groups"][0]["people"]] for row in ("exploration", "collections")}
    assert cells == {"exploration": [("Merlin Trials", "1/95"), ("Balloons", "1/32")], "collections": [("Enemies", "1/69")]}
    assert [name for name in facts if facts[name].get("extra")] == ["collections", "gold", "healing_potions"]
    assert (facts["level"]["value"], facts["gold"]["value"], facts["healing_potions"]["value"]) == ("12", "450", "6")


def test_hogwarts_legacy_hides_place_without_sgl_or_with_unknown_or_corrupt_sgl(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sav = tmp_path / "HL-00-10.sav"
    _make_hl_save(sav, focus_mission=None)

    # No SaveGameList.sav and no FocusMission: nothing is claimed
    card = hogwarts_legacy.read(sav)
    assert (card["place"], card["chapter"], card["objective"]) == (None, None, None)
    assert not {"place", "chapter", "objective"} & set(card["proven"])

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


def test_inscryption_names_the_mode_between_runs_and_nothing_in_the_story(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sav = tmp_path / "SaveFile.gwsave"

    # A dead run (lives=0), no run at all, and the last fight (a tier without a proven region name)
    for state in ({"lives": 0}, {"has_run": False}, {"region_tier": 3, "region_order": [1, 2, 0]}):
        _make_inscryption_save(sav, ascension=True, **state)
        card = inscryption.read(sav)
        assert card["place"] == "Kaycee's Mod", state
        assert "place" in card["proven"] and "place" not in card["unproven"]
        assert ("deck" in [f["id"] for f in card["facts"]]) is ("region_tier" in state), state   # a dead run shows no resources

    # Story mode (non-Ascension): the scene is not proven on several stages, so the card names no place
    _make_inscryption_save(sav, ascension=False, has_run=False, level=8, challenges=(2, 5), decks=("Ants",), wins=2)
    story = inscryption.read(sav)
    assert story["place"] is None and story["chapter"] is None and story["facts"] == []
    assert {"place", "chapter", "ascension_conquered_challenges"} <= set(story["unproven"])


def test_inscryption_counts_what_a_won_run_leaves_for_good(tmp_path, monkeypatch):
    """The three ordered stages of one playthrough: every won run adds its challenges, its starter deck and a level."""
    monkeypatch.setenv("CONTINUE_LANG", "ru")
    sav = tmp_path / "SaveFile.gwsave"
    every = (14, 2, 10, 5, 1, 8, 7, 4, 3, 6, 9, 12, 13, 15)
    decks = ("Vanilla", "MooseBlood", "Ants", "MantisGod", "SubmergeBirds", "Bones", "FreeReptiles", "HydraEggs")
    seen = []
    for level, n, d, wins in ((1, 0, 0, 0), (7, 9, 4, 6), (8, 10, 5, 7), (13, 14, 8, 20)):
        _make_inscryption_save(sav, has_run=False, level=level, challenges=every[:n], decks=decks[:d], wins=wins)
        card = inscryption.read(sav)
        block = hubcard.block_from_save(card)
        facts = {f["id"]: f["value"] for f in card["facts"]}
        seen.append((block["title"], block["sub"], facts.get("challenges"), facts.get("starter_decks"), facts.get("wins")))
        assert {"chapter", "ascension_challenge_level", "ascension_conquered_challenges"} <= set(card["proven"])
        assert not set(card["proven"]) & set(card["unproven"])
    assert seen == [
        ("Мод Кейси", "Уровень препятствия: 1 / 12", None, None, None),   # "0 / 14" would tell nothing
        ("Мод Кейси", "Уровень препятствия: 7 / 12", "9 / 14", "4 / 8", "6"),
        ("Мод Кейси", "Уровень препятствия: 8 / 12", "10 / 14", "5 / 8", "7"),
        ("Мод Кейси", "Уровень препятствия: 12 / 12", "14 / 14", "8 / 8", "20"),   # the game keeps level 13 once all are cleared
    ]


@pytest.mark.parametrize("state", [{"challenges": (99,)}, {"challenges": (2, 2)}, {"decks": ("MyOwnDeck",)},
                                   {"level": 40}, {"level": 0}])
def test_inscryption_drops_a_total_it_does_not_know(tmp_path, monkeypatch, state):
    """A modded game may hold more challenges or decks than the game's own list: then "x of y" would be a lie."""
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sav = tmp_path / "SaveFile.gwsave"
    _make_inscryption_save(sav, has_run=False, **state)
    card = inscryption.read(sav)
    assert not {"challenges", "starter_decks"} & {f["id"] for f in card["facts"]}
    assert (card["chapter"] is None) is ("level" in state)
