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


def test_zero_playtime_records_first_session_baseline(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    for achievement in (None, 0):
        root = tmp_path / str(achievement)
        assert sd.observe_and_recap(root, 42, playtime_min=0, ach_unlocked=achievement, now=100) == ''
        assert sd._load_store(root)['42']['playtime_min'] == 0
        assert sd.observe_and_recap(root, 42, playtime_min=10, ach_unlocked=achievement, now=700) == 'Last session: +10 min'
    for invalid in (-12, True, '0', 0.0, None):
        root = tmp_path / ('invalid_' + str(invalid))
        assert sd.observe_and_recap(root, 42, playtime_min=invalid, now=100) == ''
        assert sd._load_store(root) == {}


def test_recap_clock_correction_discards_future_delta_and_keeps_baseline(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    sd.observe_and_recap(tmp_path, 42, playtime_min=10, now=100000000)
    assert sd.observe_and_recap(tmp_path, 42, playtime_min=20, now=100000100) == 'Last session: +10 min'
    assert sd.observe_and_recap(tmp_path, 42, playtime_min=20, now=1) == ''
    row = sd._load_store(tmp_path)['42']
    assert row['playtime_min'] == 20 and 'delta_ts' not in row
    # Returning to the old clock cannot resurrect the discarded recap.
    assert sd.observe_and_recap(tmp_path, 42, playtime_min=20, now=100000101) == ''
    assert sd.observe_and_recap(tmp_path, 42, playtime_min=30, now=100000102) == 'Last session: +10 min'
    assert sd.observe_and_recap(tmp_path, 42, playtime_min=30, now=100000102 + 30 * 86400) == 'Last session: +10 min'
    assert sd.observe_and_recap(tmp_path, 42, playtime_min=30, now=100000103 + 30 * 86400) == ''


def test_security_run_identity_checked_with_close_clocks_and_baseline_reset(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    assert not sd._same_playthrough({'slot': 'run_a', 'save_seconds': 1000}, {'slot': 'run_b', 'save_seconds': 1010}, 10)
    assert not sd._same_playthrough({}, {}, 10)
    sd.observe_and_recap(tmp_path, 42, place='A', slot='run_a', save_seconds=1000, playtime_min=60, observed_at=1000)
    assert not sd.observe_and_recap(tmp_path, 42, place='B', slot='run_b', save_seconds=1010, playtime_min=60, observed_at=1010)
    recap = sd.observe_and_recap(tmp_path, 42, place='C', slot='run_b', save_seconds=1020, playtime_min=60, observed_at=1020)
    assert 'B → C' in recap and 'A →' not in recap


def test_security_rotating_autosaves_require_stable_run_identity(tmp_path):
    import session_delta as sd
    sd.observe_and_recap(tmp_path, 42, place='A', slot='auto1', run_id='profile_a', save_seconds=1000, observed_at=1000)
    recap = sd.observe_and_recap(tmp_path, 42, place='B', slot='auto2', run_id='profile_a', save_seconds=1010, observed_at=1010)
    assert 'A → B' in recap


def test_security_unknown_or_changed_identity_cannot_reuse_place_recap(tmp_path):
    import session_delta as sd
    cases = [({'slot': 'a'}, {'slot': 'b'}), ({'slot': 'a'}, {}), ({}, {}),
             ({'slot': 'a', 'run_id': 'run_a'}, {'slot': 'a', 'run_id': 'run_b'}),
             ({'slot': 'a', 'run_id': 'run_a'}, {'slot': 'a'})]
    for index, (old, new) in enumerate(cases):
        root = tmp_path / str(index)
        sd.observe_and_recap(root, 42, place='A', save_seconds=1000, observed_at=1000, **old)
        recap = sd.observe_and_recap(root, 42, place='B', save_seconds=1010, observed_at=1000, **new)
        assert '→' not in recap
        recap = sd.observe_and_recap(root, 42, place='C', save_seconds=1020, observed_at=1010, **new)
        if new.get('slot') or new.get('run_id'):
            assert 'B → C' in recap
        else:
            assert '→' not in recap


def test_security_unknown_run_keeps_player_metrics_but_never_place_transition(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    sd.observe_and_recap(tmp_path, 42, place='A', playtime_min=60, ach_unlocked=1, observed_at=1000, now=1000)
    recap = sd.observe_and_recap(tmp_path, 42, place='B', playtime_min=70, ach_unlocked=2, observed_at=1010, now=1010)
    assert '+10 min' in recap and '+1 achievement' in recap and '→' not in recap
    again = sd.observe_and_recap(tmp_path, 42, place='C', playtime_min=70, ach_unlocked=2, observed_at=1020, now=1020)
    assert again == recap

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
            old_lang = os.environ.get("CONTINUE_LANG")
            try:
                os.environ["CONTINUE_LANG"] = "en"
                # Baseline observation -> empty recap
                r1 = session_delta.observe_and_recap(
                    root, 367520, place="Greenpath", slot="profile_a", playtime_min=120, ach_unlocked=5, observed_at=t0, now=t0
                )
                self.assertEqual(r1, "")

                # Tiny <5m jitter without achievement or place change -> still empty
                r2 = session_delta.observe_and_recap(
                    root, 367520, place="Greenpath", slot="profile_a", playtime_min=122, ach_unlocked=5, observed_at=t0, now=t0 + 60
                )
                self.assertEqual(r2, "")

                # Real session progress -> localized recap recorded and reused across views
                r3 = session_delta.observe_and_recap(
                    root, 367520, place="City of Tears", slot="profile_a", playtime_min=205, ach_unlocked=7, observed_at=t0 + 5000, now=t0 + 5100
                )
                self.assertIn("Last session:", r3)
                self.assertIn("+1 h 25 min", r3)
                self.assertIn("+2 achievements", r3)
                self.assertIn("Greenpath → City of Tears", r3)

                # Subsequent view reuses same recap in all 7 languages
                for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
                    os.environ["CONTINUE_LANG"] = lang
                    recap = session_delta.observe_and_recap(
                        root, 367520, place="City of Tears", slot="profile_a", playtime_min=205, ach_unlocked=7, observed_at=t0 + 5000, now=t0 + 5200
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

            # Regression (VERIFY #3): AppID 400 (Portal) must NOT match 4000_workshop.vdf (Garry's Mod)
            cc_dir = ud / "7777777" / "241100" / "remote" / "controller_config"
            cc_dir.mkdir(parents=True)
            gmod_vdf = vdf_text.replace("Attack", "Garrys Mod Noclip")
            (cc_dir / "4000_workshop.vdf").write_text(gmod_vdf, encoding="utf-8")
            with mock.patch.object(slf, "_steam_userdata_dirs", return_value=[ud]):
                self.assertEqual(slf._read_steam_input_controls(400, language="en"), "")
                self.assertIn("Garrys Mod Noclip", slf._read_steam_input_controls(4000, language="en"))
            (cc_dir / "400_workshop.vdf").write_text(vdf_text, encoding="utf-8")
            with mock.patch.object(slf, "_steam_userdata_dirs", return_value=[ud]):
                self.assertEqual(slf._read_steam_input_controls(400, language="en"), en_out)

    def test_next_unhidden_achievement_prefers_active_stat_progress(self):
        import steam_local_facts as slf
        import card_layout

        with tempfile.TemporaryDirectory(prefix="next_ach_") as td:
            steam_root = Path(td)
            ud = steam_root / "userdata"
            stats_dir = steam_root / "appcache" / "stats"
            (ud / '123456').mkdir(parents=True)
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

    def test_counted_achievements_read_right_and_can_be_hidden_in_every_language(self):
        import session_delta as sd
        pc_dir = str(ROOT / "pc")
        if pc_dir not in sys.path:
            sys.path.insert(0, pc_dir)
        import public_preferences as pp

        words = {"ru": ("достижение", "достижения", "достижений"), "uk": ("досягнення", "досягнення", "досягнень"),
                 "en": ("achievement", "achievements", "achievements"), "de": ("Errungenschaft", "Errungenschaften", "Errungenschaften"),
                 "es": ("logro", "logros", "logros"), "pt-br": ("conquista", "conquistas", "conquistas"),
                 "zh-cn": ("成就", "成就", "成就")}
        slavic = {1: 0, 2: 1, 4: 1, 5: 2, 11: 2, 12: 2, 21: 0, 22: 1, 25: 2, 111: 2}
        for code, forms in words.items():
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": code}):
                for n, form in slavic.items():
                    word = forms[form if code in ("ru", "uk") else int(n != 1)]
                    recap = sd.format_recap({"delta_ach": n, "place": "B", "prev_place": "A"})
                    self.assertIn(f"+{n} {word} · A → B", recap)
                    hidden = pp.filter_card({"session_recap": recap}, {"achievements": False})["session_recap"]
                    self.assertNotIn(word, hidden)
                    self.assertTrue(hidden.endswith("A → B"))

    def test_visibility_filters_for_session_recap_trophies_and_pc_prefs(self):
        """Regression (VERIFY #5): hidden layout sections and PC PublicPreferences strip recap, trophies, and next_ach."""
        import session_delta as sd
        import card_layout

        pc_dir = ROOT / "pc"
        if str(pc_dir) not in sys.path:
            sys.path.insert(0, str(pc_dir))
        import public_preferences as pp

        with tempfile.TemporaryDirectory(prefix="vis_leak_") as td, \
             mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
            data = Path(td)
            # Build a 30-day cached delta with playtime, achievements, and place transition
            sd.observe_and_recap(data, 367520, place="Greenpath", slot="profile_a", playtime_min=100, ach_unlocked=5, now=1_733_000_000.0)
            full_recap = sd.observe_and_recap(data, 367520, place="City of Tears", slot="profile_a", playtime_min=180, ach_unlocked=8, now=1_733_003_600.0)
            self.assertIn("Greenpath → City of Tears", full_recap)
            self.assertIn("+3 достижения", full_recap)

            # Subsequent view with place & achievements hidden must NEVER leak cached place or ach delta
            only_pt = sd.observe_and_recap(
                data, 367520, place="", playtime_min=180, ach_unlocked=None,
                now=1_733_003_700.0, show_place=False, show_ach=False,
            )
            self.assertNotIn("Greenpath", only_pt)
            self.assertNotIn("City of Tears", only_pt)
            self.assertNotIn("достиж", only_pt)
            self.assertIn("1 ч 20 мин", only_pt)

            # PC PublicPreferences.filter_card strips trophies_summary, next_achievement_name, and disabled recap segments
            sample_card = {
                "appid": 367520,
                "block": {"title": "City of Tears", "detail": "Saved"},
                "facts": [],
                "trophies_summary": {"unlocked": 3, "total": 10},
                "session_recap": full_recap,
                "universal": {
                    "playtime_text": "3 ч",
                    "playtime_minutes": 180,
                    "next_achievement_name": "Secret Boss",
                    "next_achievement_progress": "2/5",
                },
            }
            all_off = pp.filter_card(sample_card, {"story": False, "achievements": False, "playtime": False})
            self.assertNotIn("trophies_summary", all_off)
            self.assertNotIn("session_recap", all_off)
            self.assertNotIn("next_achievement_name", all_off["universal"])
            self.assertNotIn("playtime_text", all_off["universal"])

            story_off = pp.filter_card(sample_card, {"story": False})
            self.assertNotIn("Greenpath", story_off["session_recap"])
            self.assertIn("+3 достижения", story_off["session_recap"])
            self.assertIn("1 ч 20 мин", story_off["session_recap"])

            ach_off = pp.filter_card(sample_card, {"achievements": False})
            self.assertNotIn("trophies_summary", ach_off)
            self.assertNotIn("next_achievement_name", ach_off["universal"])
            self.assertNotIn("достиж", ach_off["session_recap"])
            self.assertIn("Greenpath → City of Tears", ach_off["session_recap"])

            # German and Simplified Chinese recap segments filter cleanly too (incl. singular +1 Errungenschaft / logro / conquista)
            de_card = {"session_recap": "Letzte Sitzung: +1 Std. 20 Min. · +3 Errungenschaften · A → B"}
            self.assertEqual(pp.filter_card(de_card, {"playtime": False, "achievements": False})["session_recap"], "Letzte Sitzung: A → B")
            de_one = {"session_recap": "Letzte Sitzung: +1 Errungenschaft · A → B"}
            self.assertEqual(pp.filter_card(de_one, {"achievements": False})["session_recap"], "Letzte Sitzung: A → B")
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "de"}):
                self.assertIn("+1 Errungenschaft", sd.format_recap({"delta_ach": 1}))
                self.assertNotIn("+1 Errungenschaften", sd.format_recap({"delta_ach": 1}))
                self.assertIn("+2 Errungenschaften", sd.format_recap({"delta_ach": 2}))
            zh_card = {"session_recap": "上次游玩：+1 小时 20 分钟 · +3 成就 · A → B"}
            self.assertEqual(pp.filter_card(zh_card, {"story": False, "playtime": False})["session_recap"], "上次游玩：+3 成就")

            # Deck Plugin.get_card skips local_trophies entirely when the achievements line is off
            import asyncio
            import importlib.util
            import logging
            import types
            import local_trophies as lt

            card_layout.set_game_layout(data, 367520, {"sections": {"achievements": False}})
            fake_decky = types.SimpleNamespace(
                DECKY_PLUGIN_RUNTIME_DIR=str(data),
                DECKY_PLUGIN_SETTINGS_DIR=str(data),
                DECKY_PLUGIN_DIR=str(ROOT / "plugin"),
                logger=logging.getLogger("test_vis_plugin"),
            )
            fake_hltb = types.SimpleNamespace(HLTB=lambda *a, **k: None)
            old_decky = sys.modules.get("decky")
            old_hltb = sys.modules.get("hltb")
            sys.modules["decky"] = fake_decky
            sys.modules["hltb"] = fake_hltb
            try:
                spec = importlib.util.spec_from_file_location("test_vis_main", ROOT / "plugin" / "main.py")
                main_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(main_mod)
                main_mod.DATA = str(data)
                plugin = main_mod.Plugin()
                with mock.patch.object(lt, "get_trophies", side_effect=AssertionError("must not query trophies when hidden")):
                    async def _run():
                        await plugin._main()
                        try:
                            c = await plugin.get_card(367520, "Hollow Knight")
                            self.assertNotIn("trophies_summary", c)
                            self.assertNotIn("достиж", c.get("session_recap") or "")
                        finally:
                            await plugin._unload()
                    asyncio.run(_run())
            finally:
                if old_decky is None:
                    sys.modules.pop("decky", None)
                else:
                    sys.modules["decky"] = old_decky
                if old_hltb is None:
                    sys.modules.pop("hltb", None)
                else:
                    sys.modules["hltb"] = old_hltb


def test_save_clock_retains_its_observation_time_without_steam_hours(tmp_path):
    import session_delta as sd
    for place, seconds, observed in [('A', 1000, 1000), ('A', 1600, 1600), ('A', 2200, 2200)]:
        assert sd.observe_and_recap(tmp_path, 400, place=place, slot='one', save_seconds=seconds,
                                    observed_at=observed, now=observed, playtime_min=None) == ''
    baseline = sd._load_store(tmp_path)['400']
    assert (baseline['save_seconds'], baseline['save_observed_at'], baseline['observed_at']) == (1000, 1000, 2200)
    assert baseline['last_save'] == {'slot': 'one', 'save_seconds': 2200}
    recap = sd.observe_and_recap(tmp_path, 400, place='B', slot='one', save_seconds=2500,
                                 observed_at=2500, now=2500, playtime_min=None)
    assert 'A → B' in recap
    assert '→' not in sd.observe_and_recap(tmp_path, 400, place='Earlier', slot='one', save_seconds=100,
                                         observed_at=2600, now=2600)
    assert '→' not in sd.observe_and_recap(tmp_path, 400, place='Other', slot='two', save_seconds=300,
                                         observed_at=2700, now=2700)


def test_intermediate_clock_rollback_above_recap_baseline_is_not_progress(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    for run_id in ('', 'stable_run'):
        root = tmp_path / (run_id or 'fixed_slot')
        for index, (place, seconds, observed) in enumerate([
                ('A', 1000, 1000), ('A', 1600, 1600), ('A', 2200, 2200), ('Earlier', 2100, 2300)]):
            # Also cover stable identities across rotating autosave file names.
            slot = str(index) if run_id else 'one'
            assert sd.observe_and_recap(root, 400, place=place, slot=slot, run_id=run_id,
                                        save_seconds=seconds, observed_at=observed, now=observed) == ''
        assert sd._load_store(root)['400']['last_save']['save_seconds'] == 2100


def test_confirmed_rollback_rebases_with_steam_playtime(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    for run_id in ('', 'stable_run'):
        root = tmp_path / (run_id or 'fixed_slot')
        for index, (place, seconds, observed, minutes) in enumerate([
                ('A', 1000, 1000, 100), ('A', 1600, 1600, 102),
                ('A', 2200, 2200, 104), ('Earlier', 2100, 2300, 104)]):
            slot = str(index) if run_id else 'one'
            assert sd.observe_and_recap(root, 400, place=place, slot=slot, run_id=run_id,
                                        save_seconds=seconds, observed_at=observed, now=observed,
                                        playtime_min=minutes, ach_unlocked=2) == ''
        baseline = sd._load_store(root)['400']
        assert (baseline['place'], baseline['save_seconds'], baseline['save_min'],
                baseline['save_observed_at']) == ('Earlier', 2100, 104, 2300)
        assert baseline['slot'] == slot
        assert baseline['last_save']['save_seconds'] == 2100
        assert baseline['ach_unlocked'] == 2
        recap = sd.observe_and_recap(root, 400, place='Next', slot='4' if run_id else 'one',
                                    run_id=run_id, save_seconds=2110, observed_at=2400, now=2400,
                                    playtime_min=104, ach_unlocked=2)
        assert recap == 'Last session: Earlier → Next'


def test_fast_save_clock_waits_for_delayed_steam_playtime(tmp_path, monkeypatch):
    import session_delta as sd
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    sd.observe_and_recap(tmp_path, 400, place='A', slot='one', save_seconds=1000,
                         observed_at=1000, now=1000, playtime_min=100)
    assert sd.observe_and_recap(tmp_path, 400, place='B', slot='one', save_seconds=2200,
                                observed_at=2200, now=2200, playtime_min=100) == ''
    assert sd._load_store(tmp_path)['400']['place'] == 'A'
    recap = sd.observe_and_recap(tmp_path, 400, place='B', slot='one', save_seconds=2200,
                                 observed_at=2300, now=2300, playtime_min=120)
    assert 'A → B' in recap
    assert '+20 min' in recap


if __name__ == "__main__":
    unittest.main()
