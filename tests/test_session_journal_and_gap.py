"""Tests for Universal Playthrough Journal, Return-Gap context & 7-language formatting."""
from __future__ import annotations

import asyncio
import importlib.util
import logging
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "plugin"
PY_MODULES = PLUGIN_DIR / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import session_delta  # noqa: E402


def _load_plugin_main(data_dir: Path):
    fake_decky = types.SimpleNamespace(
        DECKY_PLUGIN_RUNTIME_DIR=str(data_dir),
        DECKY_PLUGIN_SETTINGS_DIR=str(data_dir),
        DECKY_PLUGIN_DIR=str(PLUGIN_DIR),
        logger=logging.getLogger("test_journal_main"),
    )
    old_decky = sys.modules.get("decky")
    old_hltb = sys.modules.get("hltb")
    sys.modules["decky"] = fake_decky
    sys.modules["hltb"] = types.SimpleNamespace(HLTB=lambda *a, **k: None)
    try:
        spec = importlib.util.spec_from_file_location("test_sj_main", PLUGIN_DIR / "main.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.DATA = str(data_dir)
        return mod
    finally:
        if old_decky is None:
            sys.modules.pop("decky", None)
        else:
            sys.modules["decky"] = old_decky
        if old_hltb is None:
            sys.modules.pop("hltb", None)
        else:
            sys.modules["hltb"] = old_hltb


class SessionJournalAndGapTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_patch = mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"})
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()

    def test_return_gap_thresholds_and_seven_languages(self) -> None:
        now = 1_765_000_000.0
        # Less than 14 days -> empty
        self.assertEqual(session_delta.format_return_gap(now - 6 * 86400, now=now), "")
        self.assertEqual(session_delta.format_return_gap(now - 13 * 86400, now=now), "")
        # Invalid / future / >10 years -> empty
        self.assertEqual(session_delta.format_return_gap(True, now=now), "")
        self.assertEqual(session_delta.format_return_gap(0, now=now), "")
        self.assertEqual(session_delta.format_return_gap(now + 1000, now=now), "")
        self.assertEqual(session_delta.format_return_gap(now - 11 * 365 * 86400, now=now), "")

        for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": lang}):
                d14 = session_delta.format_return_gap(now - 14 * 86400, now=now)
                m3 = session_delta.format_return_gap(now - 95 * 86400, now=now)
            self.assertIn("14", d14, f"Missing 14 in return_gap_days for {lang}: {d14!r}")
            self.assertIn("3", m3, f"Missing 3 in return_gap_months for {lang}: {m3!r}")
            self.assertNotIn("{", d14)
            self.assertNotIn("{", m3)

    def test_playthrough_journal_accumulates_and_caps_at_12_newest_first(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            appid = 420100
            t0 = 1_760_000_000.0

            # Baseline observation (no delta yet)
            rec0 = session_delta.observe_and_recap(
                data_dir, appid, place="Zone 0", playtime_min=60, ach_unlocked=1, now=t0
            )
            self.assertEqual(rec0, "")

            # Record 15 sequential sessions so cap (_MAX_HISTORY == 12) is exercised
            for idx in range(1, 16):
                rec = session_delta.observe_and_recap(
                    data_dir,
                    appid,
                    place=f"Zone {idx}",
                    playtime_min=60 + idx * 35,
                    ach_unlocked=1 + idx,
                    now=t0 + idx * 86400,
                )
                self.assertIn(f"Zone {idx - 1} → Zone {idx}", rec)

            journal = session_delta.get_session_journal(data_dir, appid)
            self.assertTrue(journal["ok"])
            self.assertEqual(journal["total_sessions"], 12)
            self.assertEqual(journal["current_place"], "Zone 15")
            # Newest session first
            self.assertEqual(journal["sessions"][0]["place"], "Zone 15")
            self.assertEqual(journal["sessions"][0]["prev_place"], "Zone 14")
            self.assertEqual(journal["sessions"][0]["delta_playtime_min"], 35)
            self.assertEqual(journal["sessions"][0]["delta_ach"], 1)
            self.assertTrue(journal["sessions"][0]["date_text"])
            self.assertEqual(journal["sessions"][-1]["place"], "Zone 4")

    def test_plugin_rpc_get_session_journal_sfw_fail_closed(self) -> None:
        import json as _json
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base / "settings.json").write_text(
                _json.dumps({"sfw_mode": True, "sfw_hidden_appids": [666111]}), encoding="utf-8"
            )
            plugin_main = _load_plugin_main(base)
            p = plugin_main.Plugin()

            async def _run() -> None:
                res = await p.get_session_journal(666111)
                self.assertFalse(res["ok"])
                self.assertEqual(res["error"], "sfw_hidden")
                self.assertEqual(res["sessions"], [])

            asyncio.run(_run())

    def test_audit_7ade5d4e_eviction_nan_inf_and_bool_guards(self) -> None:
        """Regression: >512 KiB store evicts oldest entries (never freezes), NaN/Inf/bool never crash or fabricate deltas."""
        import json as _json
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            # #4: Fill 320 games x 12 history entries (~720 KiB > 512 KiB cap) -> newest game MUST persist!
            big_store = {}
            for i in range(320):
                aid = str(100000 + i)
                big_store[aid] = {
                    "place": f"District_{i}_LongAreaName_XYZ",
                    "playtime_min": 100 + i,
                    "ach_unlocked": 5,
                    "observed_at": 1_760_000_000 + i,
                    "updated_at": 1_760_000_000 + i,
                    "history": [
                        {
                            "ts": 1_760_000_000 + i + h,
                            "delta_playtime_min": 30,
                            "delta_ach": 1,
                            "prev_place": f"PrevArea_{i}_{h}_LongName",
                            "place": f"NextArea_{i}_{h}_LongName",
                            "total_playtime_min": 100 + h * 30,
                            "total_ach": h,
                        }
                        for h in range(12)
                    ],
                }
            session_delta._save_store(data_dir, big_store)
            dest = data_dir / "last_seen_cards.json"
            self.assertTrue(dest.is_file())
            self.assertLessEqual(dest.stat().st_size, session_delta._MAX_FILE_BYTES)
            loaded = _json.loads(dest.read_text(encoding="utf-8"))
            self.assertIn("100319", loaded)
            self.assertNotIn("100000", loaded)

            # #8: NaN / Inf never crash format_return_gap or pollute store with Infinity JSON
            self.assertEqual(session_delta.format_return_gap(float("nan")), "")
            self.assertEqual(session_delta.format_return_gap(float("inf")), "")
            self.assertEqual(session_delta.format_return_gap(1_700_000_000, now=float("nan")), "")
            session_delta.observe_and_recap(data_dir, 999111, place="Start", observed_at=float("inf"), now=1_765_000_000)
            rec = session_delta.observe_and_recap(data_dir, 999111, place="Next", observed_at=1_765_000_100, now=1_765_000_200)
            self.assertIn("Start → Next", rec)
            raw_txt = dest.read_text(encoding="utf-8")
            self.assertNotIn("Infinity", raw_txt)
            self.assertNotIn("NaN", raw_txt)

            # Bool must NOT count as int +1 achievement
            self.assertEqual(session_delta.format_recap({"delta_ach": True, "delta_playtime_min": True}), "")

    def test_verify_r21_language_switch_does_not_fabricate_session(self) -> None:
        """Regression (VERIFY-R21 #3): switching UI language on unchanged save must never record fake sessions."""
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            appid = 2947440
            t0 = 1_765_000_000.0
            save_mtime = 1_720_000_000.0

            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                r_en = session_delta.observe_and_recap(
                    data_dir, appid, place="Ebisugaoka-honmachi", playtime_min=180, ach_unlocked=10,
                    observed_at=save_mtime, now=t0,
                )
            self.assertEqual(r_en, "")

            # Steam Big Picture finishes languageReady -> switches en -> ru -> uk without playing
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                r_ru = session_delta.observe_and_recap(
                    data_dir, appid, place="Эбисугаока-хоммати", playtime_min=180, ach_unlocked=10,
                    observed_at=save_mtime, now=t0 + 2,
                )
            self.assertEqual(r_ru, "")

            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "uk"}):
                r_uk = session_delta.observe_and_recap(
                    data_dir, appid, place="Ебісуґаока-хомматі", playtime_min=180, ach_unlocked=10,
                    observed_at=save_mtime, now=t0 + 4,
                )
            self.assertEqual(r_uk, "")

            journal = session_delta.get_session_journal(data_dir, appid)
            self.assertEqual(journal["total_sessions"], 0)
            self.assertEqual(journal["sessions"], [])

            # Even without observed_at (0.0), switching language without playtime/ach progress must NOT fabricate a session
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                session_delta.observe_and_recap(data_dir, 2947441, place="Grand Hall", now=t0)
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                r_no_obs = session_delta.observe_and_recap(data_dir, 2947441, place="Большой зал", now=t0 + 3)
            self.assertEqual(r_no_obs, "")
            self.assertEqual(session_delta.get_session_journal(data_dir, 2947441)["total_sessions"], 0)

            # Genuine next session (same UI language + save mtime advanced + playtime delta) records cleanly
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "uk"}):
                r_real = session_delta.observe_and_recap(
                    data_dir, appid, place="Велика зала", playtime_min=210, ach_unlocked=11,
                    observed_at=save_mtime + 3600, now=t0 + 3600,
                )
            self.assertIn("Ебісуґаока-хомматі → Велика зала", r_real)
            self.assertEqual(session_delta.get_session_journal(data_dir, appid)["total_sessions"], 1)

            # Audit 99bdf731 #5a: Language switch + playtime/save progress in the SAME place MUST NOT record "Grand Hall → Большой зал"!
            aid_b = 2947442
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                session_delta.observe_and_recap(
                    data_dir, aid_b, place="Grand Hall", playtime_min=60, ach_unlocked=3,
                    observed_at=save_mtime, now=t0,
                )
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                r_sw_prog = session_delta.observe_and_recap(
                    data_dir, aid_b, place="Большой зал", playtime_min=95, ach_unlocked=4,
                    observed_at=save_mtime + 1800, now=t0 + 1800,
                )
            self.assertNotIn("Grand Hall", r_sw_prog)
            self.assertNotIn("→", r_sw_prog)
            self.assertIn("35", r_sw_prog)

            # Audit 99bdf731 #5b: Active delta in EN followed by RU language refresh with localized place MUST NOT mix "Grand Hall → Путь к святилищу"
            aid_c = 2947443
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                session_delta.observe_and_recap(
                    data_dir, aid_c, place="Grand Hall", playtime_min=60, ach_unlocked=3,
                    observed_at=save_mtime, now=t0,
                )
                r_en_move = session_delta.observe_and_recap(
                    data_dir, aid_c, place="Shrine Path", playtime_min=90, ach_unlocked=4,
                    observed_at=save_mtime + 600, now=t0 + 600,
                )
                self.assertIn("Grand Hall → Shrine Path", r_en_move)
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                r_ru_view = session_delta.observe_and_recap(
                    data_dir, aid_c, place="Путь к святилищу", playtime_min=90, ach_unlocked=4,
                    observed_at=save_mtime + 600, now=t0 + 605,
                )
            self.assertNotIn("Grand Hall", r_ru_view)
            self.assertNotIn("→", r_ru_view)

            # Audit 99bdf731 #14: _safe_pos_int rejects negative integers
            self.assertIsNone(session_delta._safe_pos_int(-5))
            self.assertEqual(session_delta._safe_pos_int(0), 0)


if __name__ == "__main__":
    unittest.main()
