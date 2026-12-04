"""Dedicated deterministic fuzz & boundary suite for v0.2.0 readers and modules.

Exercises all newly graduated v0.2.0 save readers (cult_of_the_lamb, celeste,
cyberpunk2077, hades, hades2, stardew_valley, dead_cells) plus community_readers,
card_layout, sfw, and tekken_wavu against bit-flips, truncations, deep nesting,
DTD/XXE payloads, NaN/Inf/huge ints, BOMs, null bytes, and path traversal.
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "plugin" / "py_modules"
if str(MODULES) not in sys.path:
    sys.path.insert(0, str(MODULES))

import card_layout
import community_readers
import sfw
import tekken_wavu
from ddsaves import (
    balatro,
    celeste,
    cult_of_the_lamb,
    cyberpunk2077,
    dead_cells,
    ghost_of_tsushima,
    hades,
    hades2,
    stardew_valley,
)


def _got_fuzz_seed() -> bytes:
    body = bytearray(512)
    body.extend(b"\x04\x00\x00\x00\x07\x00\x00\x00Izuhara\x00\x08\x00\x00\x00Toyotama\x00\x09\x00\x00\x00Kamiagata\x00\x03\x00\x00\x00Iki\x00")
    body.extend(b"\x00" * 256)
    for i in range(1, 7):
        key = f"ArmorAcc{i}".encode("ascii")
        body.extend(struct.pack("<I", len(key)) + key + b"\x03\x00\x00\x00Nil\x01")
    body.extend(b"\x0b\x00\x00\x00SwordKatana" + b"\xff" * 8 + struct.pack("<I", 4) + b"\x03\x00\x00\x00Nil\x00\x00")
    for name, qty in (("Supplies", 450), ("Flowers", 15)):
        nb = name.encode("ascii")
        body.extend(struct.pack("<I", len(nb)) + nb + struct.pack("<5I", 1, qty, 0, 0, 0xFFFFFFFF))
    return struct.pack("<II", 334, 8 + len(body)) + bytes(body)


VALID_SEEDS = {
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
    "celeste": (
        celeste,
        "0.celeste",
        b'<SaveData><TotalStrawberries>19</TotalStrawberries><TotalDeaths>412</TotalDeaths><Time>70622590000</Time><LastArea ID="3" Mode="Normal"/></SaveData>',
    ),
    "cyberpunk2077": (
        cyberpunk2077,
        "metadata.9.json",
        b'{"Data":{"metadata":{"level":34,"streetCred":50,"finishedQuests":"q001 q003","playTime":91234.5,"trackedQuestEntry":"quests/main_quest/act_02"}}}',
    ),
    "hades": (
        hades,
        "Profile1.sav",
        b"SGB1" + struct.pack("<IIQI", 0, 16, 1700000000, len(b"Location_Home")) + b"Location_Home" + struct.pack("<IIIBB", 22, 4100, 3, 0, 0),
    ),
    "hades2": (
        hades2,
        "Profile1.sav",
        b"SGB1"
        + struct.pack("<IIQI", 0, 18, 1775000000, len(b"Location_Home"))
        + b"Location_Home"
        + struct.pack("<IIIIIBBI", 44, 0, 5, 30, 1833, 0, 0, 1)
        + struct.pack("<I", len(b"WeaponAxe"))
        + b"WeaponAxe",
    ),
    "stardew_valley": (
        stardew_valley,
        "SaveGameInfo",
        b'<Farmer><dayOfMonthForSaveGame>14</dayOfMonthForSaveGame><seasonForSaveGame>2</seasonForSaveGame><yearForSaveGame>1</yearForSaveGame><money>12450</money><millisecondsPlayed>3600000</millisecondsPlayed></Farmer>',
    ),
    "dead_cells": (
        dead_cells,
        "user_0.dat",
        base64.b64decode(
            "3q3OEQEwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMjAxOC0wOC0wNk8AAAB4nFvCwMDA4hERzMgaWpxaxMDQ+PXaFi4QM7gksaSYgTEseWoZQ17DC2YGBkYW9tLi1CLPFKGk/OLioNK8VMfkksyyxJLUFC6QBFgHCyMjG0J/w0uQPlbWotK8Yp7k1JycYtfEorzUFO70/JwUCJMPJOecn1uQk1qSmsLKCAIN7deEGBiY2Bv2MzAwNBheYUAADiQ2AOtWNJE="
        ),
    ),
    "cult_of_the_lamb": (
        cult_of_the_lamb,
        "meta_0.mp",
        b"\x83\xa9DayNumber\x0c\xa9Followers\x08\xa8PlayTime\xcb@\xac \x00\x00\x00\x00\x00",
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
                if slug != "cult_of_the_lamb":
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
