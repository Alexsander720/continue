"""Tests for Smart Return Memory: Session Delta, Steam Input controls cheat sheet, and Next Achievement progress."""
from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))


def _encode_bvdf(obj: dict) -> bytes:
    out = bytearray()

    def write_map(d: dict):
        for k, v in d.items():
            kb = str(k).encode("utf-8") + b"\x00"
            if isinstance(v, dict):
                out.append(0x00)
                out.extend(kb)
                write_map(v)
                out.append(0x08)
            elif isinstance(v, str):
                out.append(0x01)
                out.extend(kb)
                out.extend(v.encode("utf-8") + b"\x00")
            elif isinstance(v, int):
                out.append(0x02)
                out.extend(kb)
                out.extend(struct.pack("<I", v & 0xFFFFFFFF))

    write_map(obj)
    out.append(0x08)
    return bytes(out)


class SmartReturnMemoryTests(unittest.TestCase):
    def test_session_delta_recap_seven_languages_and_persistence(self):
        import session_delta

        with tempfile.TemporaryDirectory(prefix="sd_test_") as td:
            root = Path(td)
            t0 = 1733000000.0
            # Baseline observation -> empty recap
            r1 = session_delta.observe_and_recap(
                root, 367520, place="Greenpath", playtime_min=120, ach_unlocked=5, observed_at=t0, now=t0
            )
            self.assertEqual(r1, "")

            # Tiny <5m jitter without achievement or place change -> still empty
            r2 = session_delta.observe_and_recap(
                root, 367520, place="Greenpath", playtime_min=122, ach_unlocked=5, observed_at=t0, now=t0 + 60
            )
            self.assertEqual(r2, "")

            # Real session progress -> localized recap recorded and reused across views
            old_lang = os.environ.get("CONTINUE_LANG")
            try:
                os.environ["CONTINUE_LANG"] = "en"
                r3 = session_delta.observe_and_recap(
                    root, 367520, place="City of Tears", playtime_min=205, ach_unlocked=7, observed_at=t0 + 5000, now=t0 + 5100
                )
                self.assertIn("Last session:", r3)
                self.assertIn("+1 h 25 min", r3)
                self.assertIn("+2 ach.", r3)
                self.assertIn("Greenpath → City of Tears", r3)

                # Subsequent view reuses same recap in all 7 languages
                for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
                    os.environ["CONTINUE_LANG"] = lang
                    recap = session_delta.observe_and_recap(
                        root, 367520, place="City of Tears", playtime_min=205, ach_unlocked=7, observed_at=t0 + 5000, now=t0 + 5200
                    )
                    self.assertTrue(recap.strip(), f"Empty recap for {lang}")
                    self.assertIn("Greenpath → City of Tears", recap)
            finally:
                if old_lang is None:
                    os.environ.pop("CONTINUE_LANG", None)
                else:
                    os.environ["CONTINUE_LANG"] = old_lang

    def test_steam_input_controls_parser_and_offline_discovery(self):
        import steam_local_facts as slf

        vdf_text = '''
"controller_mappings"
{
    "localization"
    {
        "english"
        {
            "Action_Jump"   "Jump"
            "Action_Attack" "Attack"
            "Action_Parry"  "Parry"
            "Action_Dodge"  "Dodge"
        }
        "russian"
        {
            "Action_Jump"   "Прыжок"
            "Action_Attack" "Атака"
            "Action_Parry"  "Парирование"
            "Action_Dodge"  "Уклонение"
        }
    }
    "group"
    {
        "0"
        {
            "inputs"
            {
                "button_a" { "activators" { "full_press" { "bindings" { "binding" "game_action Default Jump, #Action_Jump" } } } }
                "button_x" { "activators" { "full_press" { "bindings" { "binding" "game_action Default Attack, #Action_Attack" } } } }
                "left_bumper" { "activators" { "full_press" { "bindings" { "binding" "game_action Default Parry, #Action_Parry" } } } }
                "right_bumper" { "activators" { "full_press" { "bindings" { "binding" "game_action Default Dodge, #Action_Dodge" } } } }
                "button_b" { "activators" { "full_press" { "bindings" { "binding" "key_press KEY_ESCAPE" } } } }
            }
        }
    }
}
'''
        en_out = slf.parse_steam_input_controls(vdf_text, language="en")
        self.assertIn("A: Jump", en_out)
        self.assertIn("X: Attack", en_out)
        self.assertIn("LB: Parry", en_out)
        self.assertIn("RB: Dodge", en_out)
        self.assertNotIn("KEY_ESCAPE", en_out)

        ru_out = slf.parse_steam_input_controls(vdf_text, language="ru")
        self.assertIn("A: Прыжок", ru_out)
        self.assertIn("LB: Парирование", ru_out)

        # Malformed/empty VDFs fail closed
        for bad in ("", "{{{", '"controller_mappings" {}'):
            self.assertEqual(slf.parse_steam_input_controls(bad), "")

        # End-to-end discovery under userdata/<uid>/config/controller_configs/apps/<appid>/
        with tempfile.TemporaryDirectory(prefix="si_vdf_") as td:
            ud = Path(td) / "userdata"
            cdir = ud / "7777777" / "config" / "controller_configs" / "apps" / "367520"
            cdir.mkdir(parents=True)
            (cdir / "controller_xboxone.vdf").write_text(vdf_text, encoding="utf-8")
            with mock.patch.object(slf, "_steam_userdata_dirs", return_value=[ud]):
                facts = slf.get_facts(367520, language="en")
            self.assertEqual(facts.get("auto_controls"), en_out)
            self.assertNotIn("7777777", json.dumps(facts))
            self.assertNotIn(td, json.dumps(facts))

    def test_next_unhidden_achievement_prefers_active_stat_progress(self):
        import steam_local_facts as slf
        import card_layout

        with tempfile.TemporaryDirectory(prefix="next_ach_") as td:
            steam_root = Path(td)
            ud = steam_root / "userdata"
            stats_dir = steam_root / "appcache" / "stats"
            ud.mkdir(parents=True)
            stats_dir.mkdir(parents=True)

            schema = {
                "367520": {
                    "stats": {
                        "1": {
                            "type": 4,
                            "bits": {
                                "0": {"display": {"name": {"english": "First Step"}, "hidden": 0}},
                                "1": {"display": {"name": {"english": "Hidden Ending"}, "hidden": 1}},
                                "2": {"display": {"name": {"english": "Zero Progress"}, "hidden": 0}},
                                "3": {
                                    "display": {"name": {"english": "Grubfriend", "russian": "Друг гусеничек"}, "hidden": 0},
                                    "progress": {"value": {"operation": "statvalue", "operand1": "grubs_saved"}, "min_val": "0", "max_val": "20"},
                                },
                            },
                        },
                        "2": {"name": "grubs_saved", "type": 1},
                    }
                }
            }
            user_stats = {
                "cache": {
                    "1": {"data": 0b0001, "AchievementTimes": {"0": 1730000000}},
                    "2": {"data": 14},
                }
            }
            (stats_dir / "UserGameStatsSchema_367520.bin").write_bytes(_encode_bvdf(schema))
            (stats_dir / "UserGameStats_123456_367520.bin").write_bytes(_encode_bvdf(user_stats))

            with mock.patch.object(slf, "_steam_userdata_dirs", return_value=[ud]):
                facts_en = slf.get_facts(367520, language="en")
                facts_ru = slf.get_facts(367520, language="ru")

            self.assertEqual(facts_en["achievements_unlocked"], 1)
            self.assertEqual(facts_en["achievements_total"], 4)
            self.assertEqual(facts_en["next_achievement_name"], "Grubfriend")
            self.assertEqual(facts_en["next_achievement_progress"], "14/20")
            self.assertEqual(facts_ru["next_achievement_name"], "Друг гусеничек")
            self.assertNotIn("Hidden Ending", json.dumps(facts_en))

            # Card layout respects hiding achievements & note sections
            data_dir = steam_root / "data"
            card_layout.set_game_layout(data_dir, 367520, {"sections": {"achievements": False, "note": False}})
            filtered = card_layout.apply_card_layout(
                {"universal": {**facts_en, "auto_controls": "A: Jump"}}, 367520, data_dir, {}
            )
            self.assertIsNone(filtered["universal"]["next_achievement_name"])
            self.assertIsNone(filtered["universal"]["auto_controls"])


if __name__ == "__main__":
    unittest.main()
