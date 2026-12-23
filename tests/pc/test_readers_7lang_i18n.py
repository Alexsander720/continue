"""Source-backed table coverage and live locale switching in public readers."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves import _common, alan_wake, inscryption, sally_face, silent_hill_2, spider_man_2

LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
NON_CYRILLIC = ("en", "de", "es", "pt-br", "zh-cn")
CYRILLIC = re.compile(r"[\u0400-\u052f\u2de0-\u2dff\ua640-\ua69f]")
TABLES = ("inscryption", "sally_face", "silent_hill_2/card_names",
          "spider_man_2/card_meta", "spider_man_2/card_missions", "spider_man_2/card_districts",
          "nine_sols", "life_is_strange_double_exposure",
          "life_is_strange_2/episodes", "life_is_strange_2/chapters")
NEW_LANGUAGES = ("de", "es", "pt-br", "zh-cn")


def load(name):
    return json.loads((_common.DATA / (name + ".json")).read_text(encoding="utf-8"))


def leaves(value, path=""):
    if isinstance(value, dict):
        if value.get("_i18n") == 1:
            yield path, value
        else:
            for key, item in value.items():
                if not key.startswith("_source"):
                    yield from leaves(item, path + "/" + key.replace("~", "~0").replace("/", "~1"))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from leaves(item, path + "/" + str(i))


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            if key not in ("source_path", "reason"):
                yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


class ReaderLocalizationTests(unittest.TestCase):
    def assert_no_cyrillic(self, value, locale):
        if locale in NON_CYRILLIC:
            for text in strings(value):
                self.assertIsNone(CYRILLIC.search(text), (locale, text))

    def test_all_upgraded_leaves_and_provenance(self):
        for name in TABLES:
            doc = load(name)
            original = copy.deepcopy(doc)
            source = doc["_source"]
            counts = dict.fromkeys(NEW_LANGUAGES, 0)
            for path, leaf in leaves(doc):
                self.assertTrue(leaf.get("en", "").strip(), (name, path))
                for code in LANGUAGES:
                    with self.subTest(table=name, path=path, language=code), patch.dict(os.environ, CONTINUE_LANG=code):
                        text = _common.select(leaf)
                        self.assertEqual(text, leaf.get(code) or leaf["en"])
                        self.assertTrue(text.strip())
                        self.assert_no_cyrillic(text, code)

                for code in NEW_LANGUAGES:
                    if code not in leaf:
                        continue
                    counts[code] += 1
                    provenance = source["i18n"][path + "/" + code]
                    self.assertTrue(provenance["key"])
                    resource = source["resources"][provenance["resource"]]
                    for key in ("file", "member", "toc_file"):
                        if key in resource:
                            self.assertFalse(PureWindowsPath(resource[key]).is_absolute())
                            self.assertNotIn("..", Path(resource[key]).parts)
                    for key in ("sha256", "resource_sha256"):
                        self.assertRegex(resource[key], r"^[0-9a-f]{64}$")
            self.assertTrue(all(counts.values()), (name, counts))
            self.assertEqual(doc, original, "Locale selection mutated the cached source table")

    def test_readers_switch_locales_without_reimport(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.save"
            path.write_bytes(b"fixture")
            sf_state = {"progress": {"scene_id": 14, "scene_name": "F2", "goal_speech_id": 4289,
                                      "inventory": [{"id": 0, "quantity": 1}]},
                        "profile": {"linked_variables": {"24": "0"}}}
            sh_state = {"items": {"Pistol": 1, "HealthDrink": 2, "BcaOW_AngelasKnife": 1},
                        "location_tag": "A_BlueCreek_AngelaRoom", "health": 85,
                        "map_items_investigated": 1, "distance_cm": 100, "memo_ids": []}
            sm_tables = load("spider_man_2/card_missions")["data"]
            mission_id, mission = next((k, v) for k, v in sm_tables.items()
                                      if v["mission"].startswith("GP_") and v.get("title") and v.get("description")
                                      and v.get("override_district") and (v.get("completion_weight") or 0) > 0)
            sm_meta = load("spider_man_2/card_meta")["data"]
            sm_state = {
                "ObjectiveSystem": {"SystemData": {"Obj": {"PlayerSelectedMission": int(mission_id)}},
                                    "GraphDataTable": {"0": {"GraphAsset": int(sm_meta["mission_graph_asset"], 16),
                                         "NodeDataTable": {mission_id: {"NodeData": {"Obj": {"MissionState": "kActive"}}}}}}},
                "CollectibleSystemGame": {"TypeSaveData": {}}, "HeroSystem": {"DisplayLevel": 3},
                "SaveFile": {"GamePercent": 0.1}, "DifficultySystem": {"Difficulty": "kNormal"}}
            ins_state = {"ascensionActive": True, "ascensionData": {
                "currentRun": {"currency": 3, "playerLives": 2, "maxPlayerLives": 2, "regionTier": 0,
                               "regionOrder": [0, 1, 2], "playerDeck": {"cardIds": ["Wolf", "Stoat"]}}}}
            self._check_reader_locales(path, sf_state, sh_state, sm_state, ins_state, mission)

    def _check_reader_locales(self, path, sf_state, sh_state, sm_state, ins_state, mission):
        # Exercise real display paths; only binary decoding is stubbed.
        with patch.object(sally_face, "find", return_value=path), patch.object(sally_face.reader, "dump", return_value=sf_state), \
             patch.object(silent_hill_2, "find", return_value=path), patch.object(silent_hill_2.reader, "state", return_value=sh_state), \
             patch.object(spider_man_2, "find", return_value=path), patch.object(spider_man_2, "save_systems", return_value=sm_state):
            for code in (*LANGUAGES, "unknown", "en", "ru"):
                with self.subTest(language=code), patch.dict(os.environ, CONTINUE_LANG=code):
                    sf = sally_face.read(path)
                    sh = silent_hill_2.read(path)
                    sm = spider_man_2.read(path)
                    ins = inscryption._read_data(ins_state, {}, path)
                    self.assertIn(sally_face._t(load("sally_face")["episodes"]["1"], code), sf["place"])
                    self.assertEqual(sf["objective"], _common.select(load("sally_face")["goals"]["4289"]))
                    sh_doc = _common.localize(load("silent_hill_2/card_names"))
                    expected = (" — ".join(sh_doc["place_parts"]["A_BlueCreek_AngelaRoom"]) if code in NEW_LANGUAGES
                                else sh_doc["places"]["A_BlueCreek_AngelaRoom"])
                    self.assertEqual(sh["place"], expected.replace(". — ", " — "))
                    self.assertEqual(sm["chapter"], _common.select(mission["title"]["ru"]))
                    self.assertEqual(sm["objective"], _common.select(mission["description"]["ru"]))
                    self.assertEqual(ins["place"], _common.select(load("inscryption")["regions"]["0"]["name"]))
                    for card in (sf, sh, sm, ins):
                        self.assertTrue(card["place"] or card["chapter"])
                        self.assertTrue(card["facts"])
                        self.assert_no_cyrillic(card, code)
                    # Interface labels follow the UI language too, not just ru/en (uk once showed "Condition").
                    sh_labels = [g["label"] for g in sh["facts"][0]["groups"]]
                    sf_labels = [f.get("label") for f in sf["facts"] if f.get("label")]
                    self.assertIn(_common.ui("condition"), sh_labels)
                    self.assertIn(_common.select(_common.labels()["labels"]["episode"]), sf_labels)
                    if code == "uk":
                        self.assertEqual(sh_labels[0], "Стан")
                        self.assertIn("Епізод", sf_labels)

    def test_unknown_and_missing_locales_use_english(self):
        for code in ("unrecognized-locale", "fr", "uk"):
            with patch.dict(os.environ, CONTINUE_LANG=code):
                self.assertEqual(_common.select({"en": "English source", "ru": "Русский источник"}), "English source")
        for name in TABLES:
            with patch.dict(os.environ, CONTINUE_LANG="unrecognized-locale"):
                for path, leaf in leaves(load(name)):
                    self.assertEqual(_common.select(leaf), leaf["en"], (name, path))
        with patch.dict(os.environ):
            os.environ.pop("CONTINUE_LANG", None)
            self.assertEqual(_common.select({"en": "EN", "ru": "RU"}), "EN")

    def test_sally_legacy_achievement_fallback(self):
        for code in (*LANGUAGES, "unknown"):
            with patch.dict(os.environ, CONTINUE_LANG=code):
                for row in load("sally_face")["achievements"]:
                    for description in (False, True):
                        text = sally_face._achievement_text(row, description)
                        self.assertTrue(text)
                        self.assert_no_cyrillic(text, code)

    def test_alan_wake_official_de_es_and_fallback(self):
        import struct as _st
        lvl = b"main:level_01"
        aws = b"\x00" * 8 + _st.pack("<I", len(lvl)) + lvl + b"\x00" * 64
        cfg = b"\x00\x00" + _st.pack("<I", 7) + b"THERMOS" + bytes([2, 1, 2]) + b"\x00\x00"
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            (d / "savegame.aws").write_bytes(aws)
            (d / "config").write_bytes(cfg)
            alan_wake._DATA = None
            expected_ch = {
                "en": "Episode 1: Nightmare",
                "ru": "Эпизод 1. Кошмар",
                "de": "Folge 1: Albtraum",
                "es": "Episodio 1: Pesadilla",
                "uk": "Episode 1: Nightmare",
                "pt-br": "Episode 1: Nightmare",
                "zh-cn": "Episode 1: Nightmare",
                "unknown": "Episode 1: Nightmare",
            }
            for code, ch in expected_ch.items():
                with self.subTest(language=code), patch.dict(os.environ, CONTINUE_LANG=code):
                    card = alan_wake.read(d)
                    self.assertEqual(card["chapter"], ch)
                    self.assertTrue(card["place"])
                    self.assertTrue(card["facts"])
                    self.assert_no_cyrillic(card, code)
