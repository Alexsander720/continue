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
        # Less than 7 days -> empty
        self.assertEqual(session_delta.format_return_gap(now - 6 * 86400, now=now), "")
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


if __name__ == "__main__":
    unittest.main()
