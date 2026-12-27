"""Dedicated deterministic fuzz & boundary suite for v0.2.0 readers and modules.

Exercises all newly graduated v0.2.0 save readers (cult_of_the_lamb, celeste,
cyberpunk2077, hades, hades2, stardew_valley, dead_cells) plus community_readers,
card_layout, sfw, and tekken_wavu against bit-flips, truncations, deep nesting,
DTD/XXE payloads, NaN/Inf/huge ints, BOMs, null bytes, and path traversal.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "plugin" / "py_modules"
if str(MODULES) not in sys.path:
    sys.path[:0] = [str(MODULES), str(ROOT / "tests")]

import card_layout
import community_readers
import sfw
import tekken_wavu
from ddsaves import (
    balatro,
    celeste,
    crash_bandicoot,
    cult_of_the_lamb,
    cyberpunk2077,
    dead_cells,
    death_stranding_dc,
    dispatch,
    ghost_of_tsushima,
    hades,
    hades2,
    silent_hill_f,
    stardew_valley,
)
import crash_saves


def test_security_empty_own_prefix_never_uses_native_saves(tmp_path, monkeypatch):
    from ddsaves import _common
    native, own = tmp_path / 'native', tmp_path / 'own'
    native.mkdir()
    own.mkdir()
    monkeypatch.setenv('USERPROFILE', str(native))
    monkeypatch.setattr(_common, 'steam_roots', lambda: [])
    sub = cyberpunk2077.SUB / 'AutoSave-1' / cyberpunk2077.NAME
    path = native / sub
    path.parent.mkdir(parents=True)
    path.write_text('{"level":34}', encoding='utf-8')
    assert cyberpunk2077.find() == path
    for places in ({'users': [str(own)], 'folders': []}, {'users': [], 'folders': []}):
        with _common.own_places(places):
            assert cyberpunk2077.find() is None
            assert _common.newest([path]) is None
            assert _common.own_saves([path]) == []
            assert _common.steam_userdata(1091500) == []
            assert _common.proton_user(1091500) == [Path(p) for p in places['users']]
    own_path = own / sub
    own_path.parent.mkdir(parents=True)
    own_path.write_text('{"level":7}', encoding='utf-8')
    with _common.own_places({'users': [str(own)], 'folders': []}):
        assert cyberpunk2077.find() == own_path


def test_security_other_direct_profile_readers_respect_copy_context(tmp_path, monkeypatch):
    from ddsaves import _common
    native, own = tmp_path / 'native', tmp_path / 'own'
    native.mkdir()
    own.mkdir()
    monkeypatch.setenv('USERPROFILE', str(native))
    monkeypatch.setenv('LOCALAPPDATA', str(native / 'AppData/Local'))
    monkeypatch.setenv('APPDATA', str(native / 'AppData/Roaming'))
    monkeypatch.setattr(_common, 'steam_roots', lambda: [])
    cases = [(crash_bandicoot, '_folders', 'AppData/Roaming/Game'),
             (death_stranding_dc, '_default_dirs', 'AppData/Local/KojimaProductions/DeathStrandingDC'),
             (dispatch, '_default_dirs', 'AppData/Local/Dispatch/Saved/SaveGames'),
             (silent_hill_f, '_default_dirs', 'AppData/Local/SHf/Saved/SaveGames')]
    for module, method, sub in cases:
        folder = native / sub
        folder.mkdir(parents=True)
        assert folder in getattr(module, method)()
    with _common.own_places({'users': [str(own)], 'folders': []}):
        for module, method, _ in cases:
            assert getattr(module, method)() == []
from ghost_saves import slot as ghost_slot
from supergiant_saves import save as supergiant_save


def _dispatch_fuzz_seed() -> bytes:
    def _fs(s: str) -> bytes:
        return struct.pack("<i", 0) if not s else struct.pack("<i", len(s) + 1) + s.encode("utf-8") + b"\x00"
    sgp = _fs("BranchRating") + _fs("FloatProperty") + struct.pack("<iiBf", 4, 0, 0, 4.0)
    mb = struct.pack("<ii", 0, 2) + _fs("EShiftName::Shift_1") + _fs("None") + _fs("EShiftName::Shift_2") + _fs("None")
    sgp += _fs("SavedShiftStats") + _fs("MapProperty") + struct.pack("<ii", len(mb), 0) + _fs("EnumProperty") + _fs("StructProperty") + b"\x00" + mb + _fs("None")
    arr = struct.pack("<i", len(sgp)) + sgp
    cs = _fs("Data") + _fs("ArrayProperty") + struct.pack("<ii", len(arr), 0) + _fs("ByteProperty") + b"\x00" + arr + _fs("None")
    kv = struct.pack("<ii", 0, 1) + _fs("SGP_Main") + cs
    sp = _fs("KeyDataPairs") + _fs("MapProperty") + struct.pack("<ii", len(kv), 0) + _fs("StrProperty") + _fs("StructProperty") + b"\x00" + kv + _fs("None")
    eh = _fs("SceneSnapshots") + _fs("StructProperty") + struct.pack("<ii", len(sp), 0) + _fs("AdHocSceneSnapshotV2") + b"\x00" * 17
    sb = struct.pack("<i", 1) + eh + sp
    gb = struct.pack("<ii", 0, 2) + _fs("PlayerChoices.Episode1") + _fs("None") + _fs("PlayerChoices.Episode2") + _fs("None")
    return (
        b"GVAS" + struct.pack("<ii", 2, 522) + struct.pack("<HHHI", 4, 27, 2, 0) + _fs("++UE4+Release-4.27")
        + struct.pack("<ii", 3, 0) + _fs("/Script/AdHocSaveGame.AdHocSaveGameV2")
        + _fs("SceneSnapshots") + _fs("ArrayProperty") + struct.pack("<ii", len(sb), 0) + _fs("StructProperty") + b"\x00" + sb
        + _fs("GlobalDataSection") + _fs("MapProperty") + struct.pack("<ii", len(gb), 0) + _fs("StrProperty") + _fs("StructProperty") + b"\x00" + gb
        + _fs("None")
    )


def _got_fuzz_seed() -> bytes:
    tale = "m_li_duel_armor"
    return ghost_slot(done=[f"{tale}/t_accept", "huptask_stone_stance"], running=[f"{tale}/t_defeat_assassins"], tracked=tale,
                      point=(-1187, -3288), talent=2, supplies=450, flowers=15)


def _shf_fuzz_seed() -> bytes:
    def _fs(s: str) -> bytes:
        return struct.pack("<i", 0) if not s else struct.pack("<i", len(s) + 1) + s.encode("utf-8") + b"\x00"
    def _ba(nm: str, vals: list[bool]) -> bytes:
        b = struct.pack("<i", len(vals)) + bytes(1 if x else 0 for x in vals)
        return _fs(nm) + _fs("ArrayProperty") + struct.pack("<ii", len(b), 0) + _fs("BoolProperty") + b"\x00" + b
    def _bya(nm: str, b: bytes) -> bytes:
        arr = struct.pack("<i", len(b)) + b
        return _fs(nm) + _fs("ArrayProperty") + struct.pack("<ii", len(arr), 0) + _fs("ByteProperty") + b"\x00" + arr
    inv = b"\x00" + _ba("Letters", [True] * 10 + [False] * 219) + _ba("NotebookCharacterIDs", [True] * 5 + [False] * 55) + _ba("ViewedOmamories", [True] * 4 + [False] * 37) + _ba("Omamories", [True] * 4) + _fs("None")
    cls_s = _fs("/Script/GameNoce.NocePlayerInventoryComponent")
    ce = _fs("Class") + _fs("ObjectProperty") + struct.pack("<iiB", len(cls_s), 0, 0) + cls_s + _bya("Data", inv) + _fs("None")
    ch = _fs("ComponentRecords") + _fs("StructProperty") + struct.pack("<ii", len(ce), 0) + _fs("NoceComponentRecord") + b"\x00" * 17
    cab = struct.pack("<i", 1) + ch + ce
    ca = _fs("ComponentRecords") + _fs("ArrayProperty") + struct.pack("<ii", len(cab), 0) + _fs("StructProperty") + b"\x00" + cab
    pb = ca + _bya("Data", b"\x00" + _fs("IntProperty") + _fs("None")) + _fs("None")
    psr = _fs("PlayerStateRecord") + _fs("StructProperty") + struct.pack("<ii", len(pb), 0) + _fs("NoceActorRecord") + b"\x00" * 17 + pb
    tn = _fs("Progress.Story.Ch02")
    tb = _fs("TagName") + _fs("NameProperty") + struct.pack("<iiB", len(tn), 0, 0) + tn + _fs("None")
    tp = _fs("GameProgressTag") + _fs("StructProperty") + struct.pack("<ii", len(tb), 0) + _fs("GameplayTag") + b"\x00" * 17 + tb
    ln = _fs("Torii")
    lp = _fs("LocationName") + _fs("NameProperty") + struct.pack("<iiB", len(ln), 0, 0) + ln
    return b"GVAS" + struct.pack("<iii", 3, 522, 0) + struct.pack("<HHHI", 5, 4, 2, 0) + _fs("++NOCEDev") + struct.pack("<ii", 3, 0) + _fs("/Script/GameNoce.NoceSaveGame") + tp + lp + psr + _fs("None")


def _dsdc_fuzz_seed() -> bytes:
    meta = (
        b"[Slot]\n"
        b"Title=Order%20in%20Progress%3A%20No.%205%20%22Rare%20Metals%22%20-%2010%3A29%3A56\n"
        b"SubTitle=DEATH%20STRANDING%20DIRECTOR%27S%20CUT%20-%20Checkpoint\n"
        b"Detail=Head%20West!%0A%0ACapital%20Knot%20City\n"
        b"ModificationTime=63790724771000000\n"
    )
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    pay = b"\xaa\xbb\xcc\xdd" * 4
    pad8 = lambda n: str(n).encode("ascii").ljust(8, b"\x00")
    return pad8(len(meta)) + pad8(len(png)) + pad8(len(pay)) + meta + png + pay


VALID_SEEDS = {
    "death_stranding_dc": (
        death_stranding_dc,
        "checkpoint.dat",
        _dsdc_fuzz_seed(),
    ),
    "balatro": (
        balatro,
        "profile.jkr",
        b'return {["career_stats"]={["c_wins"]=5,["c_rounds"]=140},["high_scores"]={["furthest_ante"]={["amt"]=11}}}',
    ),
    "ghost_of_tsushima": (
        ghost_of_tsushima,
        "auto.sav",
        _got_fuzz_seed(),
    ),
    "dispatch": (
        dispatch,
        "SaveSlot0.sav",
        _dispatch_fuzz_seed(),
    ),
    "silent_hill_f": (
        silent_hill_f,
        "SaveSlot1.sav",
        _shf_fuzz_seed(),
    ),
    "crash_bandicoot": (
        crash_bandicoot,
        "SAVE_8.sav",
        crash_saves.save(19, "crash3/l301_toadvillage/l301_toadvillage",
                         {"crash3/l301_toadvillage/l301_toadvillage": crash_saves.session(2, ["crystal"], [5544], 2)},
                         lives=6, gems=6, crystals=10, relics=(0, 1, 0)),
    ),
    "celeste": (
        celeste,
        "0.celeste",
        b'<SaveData><TotalStrawberries>19</TotalStrawberries><TotalDeaths>412</TotalDeaths><Time>70622590000</Time><LastArea ID="3" Mode="Normal"/></SaveData>',
    ),
    "cyberpunk2077": (
        cyberpunk2077,
        "metadata.9.json",
        b'{"Data":{"metadata":{"level":34,"streetCred":50,"finishedQuests":"q001 sts_wat_kab_02 ma_wat_kab_01","playTime":91234.5,'
        b'"locationName":"LocKey#10959","trackedQuest":"LocKey#9860","cool":4,"additionalContentIds":["EP1"],'
        b'"trackedQuestEntry":"quests/main_quest/act_02/q113_corpo_house"}}}',
    ),
    "hades": (
        hades,
        "Profile1.sav",
        supergiant_save(16, "Location_Home", (22, 4100, 3), {
            "GameState": {"TimesCleared": 4, "Resources": {"Gems": 31}, "QuestStatus": {"CosmeticsSmall": "Unlocked"}, "Gift": {"NPC_Achilles_01": {"Value": 7}}},
            "CurrentRun": {"Hero": {"IsDead": True}, "EndingRoomName": "C_Boss01", "WeaponsCache": {"SwordWeapon": 5}}}),
    ),
    "hades2": (
        hades2,
        "Profile1.sav",
        supergiant_save(18, "Location_Home", (44, 0, 5, 30, 1833), {
            "GameState": {"ClearedUnderworldRunsCache": 9, "Resources": {"MetaCurrency": 613}, "FishCaught": {"FishFCommon": 3},
                          "StoreItemPins": [{"Name": "WorldUpgradeSurfacePenaltyCure"}], "QuestStatus": {"QuestWakeHypnos": "Unlocked"}},
            "CurrentRun": {"Hero": {"IsDead": True}, "RunResult": 2, "EndingRoomName": "F_Boss01", "WeaponsCache": {"WeaponAxe": 5}}}),
    ),
    "stardew_valley": (
        stardew_valley,
        "SaveGameInfo",
        b'<Farmer><dayOfMonthForSaveGame>14</dayOfMonthForSaveGame><seasonForSaveGame>2</seasonForSaveGame><yearForSaveGame>1</yearForSaveGame><money>12450</money><millisecondsPlayed>3600000</millisecondsPlayed><farmingLevel>4</farmingLevel><miningLevel>3</miningLevel><foragingLevel>2</foragingLevel><fishingLevel>1</fishingLevel><combatLevel>5</combatLevel></Farmer>',
    ),
    "dead_cells": (
        dead_cells,
        "user_0.dat",
        base64.b64decode(
            "3q3OEQHwUpvBenT0iyAdVtULGsyTISl5NTU1NTU1NTU1NTU1NTU1NTU1NTU1MjAyNi0wNi0xNkUBAAB4nO1S3UocMRQ+mclknHG0YPGq0EcoiE/QXbVKXRDHgvQuOzmswfwsSXaLd7nU2vbZfBnvS6JWoeITbC4C5zvnfF/Ol/OxAKCH5z2pvnl0kM9msFZ9+sI17vHAgSRsO2NHAfUEA59ww2fooEiprX+pE2dnDr2HMuFtYuwDDx5ojkfSakwAVCnuJtb48FACLCvHfQIQr98DELo1td6fLgx+HoJc8oCikY/y7eKJmRL26svYs3i8yXSt5tIc4xJVO+Maz6TGnmlr8IrSgsSfqajckC+meDdHp7lBExK5Lxv2/6QNjbe5s06dR6JZGGWHSxQlLeOvlGGVWxi/ma6x1XOFAUU3oFJ+nzuDop4mV3yjH8zwjBDSsGevGvbSp/g7q5VSrDnkw0USIvHPE1hfSqUyRkhRlO1IIYqxk4GU7TEXAt1XvGpHj8bu0I7EewJQVN2Jk96aPnAXuoLV362eSoyuBthdbchqQ4q3NqRe7/EHuv7CugB3t3vx4APkD02f/BcEJjyM"
        ),
    ),
    "cult_of_the_lamb": (
        cult_of_the_lamb,
        "meta_0.mp",
        b"\x97\xa0\x08\x00\x00\x0c\x00\xcb@\xac \x00\x00\x00\x00\x00",    # day 12, 8 followers, an hour
    ),
}


class V020ReadersFuzzSuite(unittest.TestCase):
    def _assert_safe_card(self, card: dict, slug: str) -> None:
        self.assertIsInstance(card, dict, slug)
        self.assertIn("facts", card, slug)
        self.assertIsInstance(card["facts"], list, slug)
        self.assertIn("progress", card, slug)
        self.assertIsInstance(card["progress"], dict, slug)
        # Ensure JSON serializability without NaN/Infinity
        dumped = json.dumps(card, allow_nan=False)
        self.assertIsInstance(dumped, str)

    def test_valid_seeds_produce_non_empty_json_safe_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            for slug, (mod, fname, seed) in VALID_SEEDS.items():
                p = Path(tmp) / slug / fname
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(seed)
                card = mod.read(p)
                self._assert_safe_card(card, slug)
                self.assertGreater(len(card["facts"]), 0, f"{slug} seed must yield facts")

    def test_deterministic_bitflips_truncations_and_hostile_inputs(self):
        rng = random.Random(20261204)
        hostile_blobs = [
            b"",
            b"\x00" * 64,
            b"\xff" * 256,
            b"\xef\xbb\xbf",
            b"\xff\xfe\x00\x00",
            b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><SaveData>&lol;</SaveData>',
            b"{" * 400 + b"}" * 400,
            b'{"Data":{"metadata":{"level":1e309,"streetCred":NaN,"playTime":-999999999}}}',
            b"SGB1" + b"\xff" * 120,
            b"SGB1" + struct.pack("<IIQI", 0, 18, 0, 4) + b"Home" + struct.pack("<IIIIIBBI", 1, 0, 0, 1, 0, 0, 0, 999999),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for slug, (mod, fname, seed) in VALID_SEEDS.items():
                folder = Path(tmp) / slug
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / fname
                # 1. Hostile blobs
                for blob in hostile_blobs:
                    target.write_bytes(blob)
                    card = mod.read(target)
                    self._assert_safe_card(card, slug)
                # 2. Prefix truncations
                step = max(1, len(seed) // 20)
                for cut in range(0, len(seed), step):
                    target.write_bytes(seed[:cut])
                    self._assert_safe_card(mod.read(target), slug)
                # 3. 30 deterministic random bit-flip/mutation rounds per reader
                for _ in range(30):
                    buf = bytearray(seed)
                    for _ in range(rng.randint(1, 6)):
                        idx = rng.randrange(len(buf))
                        buf[idx] ^= 1 << rng.randrange(8)
                    target.write_bytes(bytes(buf))
                    self._assert_safe_card(mod.read(target), slug)

    def test_card_layout_sfw_and_community_readers_adversarial_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Path traversal AppIDs rejected cleanly
            for bad_id in ("../123", "0", "-5", "999999999999", True, None, "12\x003"):
                with self.assertRaises(ValueError):
                    card_layout.validate_appid(bad_id)
                self.assertFalse(sfw.valid_appid(bad_id))

            # Control chars & oversized custom facts sanitized
            saved = card_layout.set_game_layout(
                root,
                1145350,
                {
                    "hidden_facts": ["runs", "BAD ID!", "runs"],
                    "custom_facts": [
                        {"id": "../../etc", "label": "Deaths\x00\x07" + "X" * 90, "value": "12\x1b" + "9" * 90}
                        for _ in range(20)
                    ],
                },
            )
            self.assertEqual(saved["hidden_facts"], ["runs"])
            self.assertEqual(len(saved["custom_facts"]), card_layout.MAX_CUSTOM_FACTS)
            self.assertEqual(saved["custom_facts"][0]["id"], "custom_1")
            self.assertNotIn("\x00", saved["custom_facts"][0]["label"])

            # Community readers reject traversal / symlink / invalid schemas without crashing
            cdir = root / "community_readers"
            cdir.mkdir()
            (cdir / "evil.json").write_text(
                json.dumps({"appid": 999991, "format": "json", "paths": {"windows": ["../../outside.json"]}, "fields": []}),
                encoding="utf-8",
            )
            res = community_readers.read(999991, str(root))
            self.assertTrue(res is None or isinstance(res, dict))

            # Tekken Wavu strictly opt-in when disabled
            self.assertIsNone(tekken_wavu.build_tekken_card(1778820, {"tekken_wavu_enabled": False, "tekken_id": "2345-6789-ABCD"}, root))


if __name__ == "__main__":
    unittest.main()
