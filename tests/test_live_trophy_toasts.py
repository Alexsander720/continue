"""Tests for live in-game trophy toasts: diff engine (pack/RPCS3/shadPS4), RPCs, Win32 overlay & UI."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import struct
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
PC_DIR = ROOT / "pc"
for p in (str(PY_MODS), str(PC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

_MINI_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _build_tropusr(entries: list[tuple[int, bool, int]]) -> bytes:
    header = bytearray(64)
    header[0:4] = b"\x81\x8f\x54\xad"
    header[4:8] = struct.pack(">I", 1)
    body = bytearray()
    for seq, (tid, unlocked, unix_ts) in enumerate(entries):
        rec = bytearray(96)
        struct.pack_into(">I", rec, 0, tid)
        struct.pack_into(">I", rec, 16, 1 if unlocked else 0)
        greg_us = (unix_ts + 62135596800) * 1_000_000 if unlocked and unix_ts > 0 else 0
        struct.pack_into(">Q", rec, 24, greg_us)
        body.extend(struct.pack(">IIII", 6, 96, seq, 0))
        body.extend(rec)
    return bytes(header + body)


def _wait_until(pred, timeout: float = 2.5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.04)
    return pred()


class LiveTrophyToastTests(unittest.TestCase):
    def test_pack_log_diff_emits_only_newly_unlocked_with_icon_and_callbacks(self):
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_pack_") as td:
            data = Path(td)
            tdir = data / "trophies"
            (tdir / "3100001").mkdir(parents=True)
            (tdir / "3100001" / "t2.png").write_bytes(_MINI_PNG)
            (tdir / "3100001.json").write_text(json.dumps({
                "title": {"en": "Uncharted 1", "ru": "Uncharted 1"},
                "items": [
                    {"id": "1", "name": {"en": "Old Trophy"}, "desc": {"en": "Already unlocked"}, "grade": "bronze"},
                    {"id": "2", "name": {"en": "Relic Hunter", "ru": "Охотник за реликвиями"},
                     "desc": {"en": "Find the Strange Relic", "ru": "Найти странную реликвию"},
                     "grade": "gold", "icon": "t2.png"},
                ],
            }), encoding="utf-8")
            (tdir / "3100001.log").write_text("1\t1730000000\n", encoding="utf-8")
            (data / "trophy_sound.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")

            played: list[Path] = []
            win_shown: list[tuple[dict, str]] = []
            seen_toasts: list[dict] = []
            ev_sig = threading.Event()

            def _on_toast(ev):
                seen_toasts.append(ev)
                ev_sig.set()

            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                watcher = tw.TrophyWatcher(
                    data,
                    rpcs3_roots=[],
                    shadps4_roots=[],
                    sound_enabled=True,
                    toast_enabled=True,
                    win_overlay_enabled=True,
                    on_toast=_on_toast,
                    play_fn=lambda p: (played.append(p), True)[1],
                    win_toast_fn=lambda ev, hdr: (win_shown.append((ev, hdr)), True)[1],
                    poll_interval=0.1,
                )
                self.assertTrue(watcher.start())
                try:
                    time.sleep(0.25)
                    # Existing unlock must NOT trigger a toast
                    self.assertEqual(watcher.pop_toasts(), [])
                    self.assertEqual(played, [])
                    self.assertEqual(win_shown, [])

                    # Append new trophy #2
                    with open(tdir / "3100001.log", "a", encoding="utf-8") as fh:
                        fh.write("2\t1731000000\n")

                    self.assertTrue(ev_sig.wait(timeout=2.5))
                    queued = watcher.pop_toasts()
                    self.assertEqual(len(queued), 1)
                    toast = queued[0]
                    self.assertEqual(toast["id"], "2")
                    self.assertEqual(toast["name"], "Охотник за реликвиями")
                    self.assertEqual(toast["desc"], "Найти странную реликвию")
                    self.assertEqual(toast["grade"], "gold")
                    self.assertEqual(toast["source"], "pack")
                    self.assertEqual(toast["header"], "Трофей получен")
                    self.assertTrue(toast["icon_data_url"].startswith("data:image/png;base64,"))
                    self.assertEqual(len(played), 1)
                    self.assertEqual(len(win_shown), 1)
                    self.assertNotIn(td, json.dumps(toast))
                    # Second pop is drained
                    self.assertEqual(watcher.pop_toasts(), [])
                finally:
                    watcher.stop()
                    self.assertFalse(watcher.active)

    def test_rpcs3_tropusr_and_shadps4_xml_live_diff(self):
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_emu_") as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()

            # RPCS3 setup
            rpcs3_root = root / "rpcs3_trophies"
            npwr = rpcs3_root / "NPWR00777_00"
            npwr.mkdir(parents=True)
            (npwr / "TROPCONF.SFM").write_text(
                '<trophyconf><title-name>PS3 Game</title-name>'
                '<trophy id="000" hidden="no" ttype="B"><name>Intro</name><detail>Start</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="S"><name>Tower Knight</name><detail>Defeat boss</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROP_08.SFM").write_text(
                '<trophyconf><title-name>PS3 Game</title-name>'
                '<trophy id="000" hidden="no" ttype="B"><name>Вступление</name><detail>Начало</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="S"><name>Рыцарь Башни</name><detail>Победить босса</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROP001.PNG").write_bytes(_MINI_PNG)
            (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1730000000), (1, False, 0)]))

            # shadPS4 setup
            ps4_root = root / "ps4_trophies"
            ps4_base = ps4_root / "CUSA09999" / "trophyfiles" / "trophy00"
            (ps4_base / "Xml").mkdir(parents=True)
            (ps4_base / "Icons").mkdir(parents=True)
            (ps4_base / "Icons" / "TROP001.PNG").write_bytes(_MINI_PNG)
            xml_path = ps4_base / "Xml" / "TROP.XML"
            xml_path.write_text(
                '<trophyconf><title-name>PS4 Game</title-name>'
                '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1730000000"><name>Boot</name><detail>Started</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G" unlocked="false"><name>Platinum Hunt</name><detail>Clear arena</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )

            got: list[dict] = []
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                watcher = tw.TrophyWatcher(
                    data,
                    rpcs3_roots=[rpcs3_root],
                    shadps4_roots=[ps4_root],
                    sound_enabled=False,
                    toast_enabled=True,
                    win_overlay_enabled=False,
                    on_toast=lambda ev: got.append(ev),
                    poll_interval=0.1,
                )
                watcher.start()
                try:
                    time.sleep(0.25)
                    self.assertEqual(got, [])

                    # Unlock RPCS3 trophy #1 and shadPS4 trophy #1
                    (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1730000000), (1, True, 1732000000)]))
                    xml_path.write_text(
                        '<trophyconf><title-name>PS4 Game</title-name>'
                        '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1730000000"><name>Boot</name><detail>Started</detail></trophy>'
                        '<trophy id="001" hidden="no" ttype="G" unlocked="true" timestamp="1732000001"><name>Platinum Hunt</name><detail>Clear arena</detail></trophy>'
                        '</trophyconf>',
                        encoding="utf-8",
                    )

                    self.assertTrue(_wait_until(lambda: len(got) >= 2, timeout=3.0))
                    by_src = {ev["source"]: ev for ev in watcher.pop_toasts()}
                    self.assertIn("rpcs3", by_src)
                    self.assertEqual(by_src["rpcs3"]["name"], "Рыцарь Башни")
                    self.assertEqual(by_src["rpcs3"]["grade"], "silver")
                    self.assertTrue(by_src["rpcs3"]["icon_data_url"].startswith("data:image/png;base64,"))

                    self.assertIn("shadps4", by_src)
                    self.assertEqual(by_src["shadps4"]["name"], "Platinum Hunt")
                    self.assertEqual(by_src["shadps4"]["grade"], "gold")
                    self.assertTrue(by_src["shadps4"]["icon_data_url"].startswith("data:image/png;base64,"))
                finally:
                    watcher.stop()

    def test_emit_test_toast_seven_languages_and_configure(self):
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_i18n_") as td:
            watcher = tw.TrophyWatcher(td, rpcs3_roots=[], shadps4_roots=[], sound_enabled=False, win_overlay_enabled=False)
            for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
                ev = watcher.emit_test_toast(language=lang, force_sound=False, force_win=False, enqueue=True)
                self.assertEqual(ev["grade"], "gold")
                self.assertTrue(ev["name"])
                self.assertTrue(ev["header"])
            drained = watcher.pop_toasts()
            self.assertEqual(len(drained), 7)
            watcher.configure(sound_enabled=True, toast_enabled=False, win_overlay_enabled=False)
            self.assertTrue(watcher.sound_enabled)
            self.assertFalse(watcher.toast_enabled)

    def test_plugin_rpcs_poll_and_test_trophy_toast(self):
        with tempfile.TemporaryDirectory(prefix="toast_rpc_") as td:
            data = Path(td)
            fake_decky = types.SimpleNamespace(
                DECKY_PLUGIN_RUNTIME_DIR=str(data),
                DECKY_PLUGIN_SETTINGS_DIR=str(data),
                DECKY_PLUGIN_DIR=str(ROOT / "plugin"),
                logger=logging.getLogger("test_toast_rpc"),
            )
            fake_hltb = types.SimpleNamespace(HLTB=lambda *a, **k: None)
            old_decky = sys.modules.get("decky")
            old_hltb = sys.modules.get("hltb")
            sys.modules["decky"] = fake_decky
            sys.modules["hltb"] = fake_hltb
            try:
                spec = importlib.util.spec_from_file_location("test_main_toast_rpc", ROOT / "plugin" / "main.py")
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                plugin = mod.Plugin()
                with mock.patch.dict(os.environ, {"CONTINUE_NO_WIN_TOAST": "1", "CONTINUE_LANG": "en"}):
                    asyncio.run(plugin._main())
                    try:
                        s = asyncio.run(plugin.get_settings())
                        self.assertTrue(s["trophy_toast_enabled"])
                        self.assertFalse(s["trophy_sound_enabled"])

                        # Test toast returns localized payload and does not double-enqueue into poll_trophy_toasts
                        res = asyncio.run(plugin.test_trophy_toast())
                        self.assertTrue(res["ok"])
                        self.assertEqual(res["toast"]["id"], "test_trophy")
                        self.assertFalse(res["toast"]["win_shown"])
                        self.assertEqual(asyncio.run(plugin.poll_trophy_toasts()), [])

                        # Manually enqueue an event with simulated Win32 overlay success -> win_shown=True
                        plugin._trophy_watcher.win_toast_fn = lambda ev, hdr: True
                        plugin._trophy_watcher._enqueue_toast(
                            {"id": "42", "name": "Boss Clear", "desc": "Nice!", "grade": "platinum", "source": "pack"},
                            play_audio=False, show_win=True,
                        )
                        polled = asyncio.run(plugin.poll_trophy_toasts())
                        self.assertEqual(len(polled), 1)
                        self.assertEqual(polled[0]["name"], "Boss Clear")
                        self.assertTrue(polled[0]["win_shown"])
                        self.assertEqual(asyncio.run(plugin.poll_trophy_toasts()), [])

                        # Disabling toast stops background watcher cleanly and suppresses test_trophy_toast (VERIFY-R10 #8)
                        asyncio.run(plugin.set_setting("trophy_toast_enabled", False))
                        self.assertIsNone(plugin._trophy_watcher)
                        res_off = asyncio.run(plugin.test_trophy_toast())
                        self.assertTrue(res_off["ok"])
                        self.assertIsNone(res_off["toast"])
                        self.assertTrue(res_off.get("disabled"))
                    finally:
                        asyncio.run(plugin._unload())
            finally:
                if old_decky is None:
                    sys.modules.pop("decky", None)
                else:
                    sys.modules["decky"] = old_decky
                if old_hltb is None:
                    sys.modules.pop("hltb", None)
                else:
                    sys.modules["hltb"] = old_hltb

    def test_win32_toast_module_guards_and_smoke(self):
        import trophy_toast_win as ttw

        with mock.patch.dict(os.environ, {"CONTINUE_NO_WIN_TOAST": "1"}):
            self.assertFalse(ttw.show_windows_toast("Test", "Desc"))
        with mock.patch.dict(os.environ, {"CONTINUE_NO_WIN_TOAST": "0"}):
            self.assertFalse(ttw.show_windows_toast("", "Desc"))
            self.assertFalse(ttw.show_windows_toast("\x00\x07\n", "Desc"))
        # Regression (VERIFY #8b): invalid duration_sec types/values must NEVER raise
        with mock.patch.object(ttw, "_run_win32_toast", return_value=True) as m_run, \
             mock.patch.dict(os.environ, {"CONTINUE_NO_WIN_TOAST": "0"}):
            if sys.platform == "win32":
                for bad_dur in ("invalid", None, float("nan"), float("inf"), True):
                    self.assertTrue(ttw.show_windows_toast("Test", duration_sec=bad_dur, blocking=True))
                self.assertEqual(m_run.call_count, 5)
                for call_args in m_run.call_args_list:
                    self.assertEqual(call_args[0][5], 4.2)
        for g in ("platinum", "gold", "silver", "bronze", "achievement", "unknown"):
            self.assertIsInstance(ttw._colorref_for_grade(g), int)
        # Regression (VERIFY-R11 #1): Win32 grade badges localize across all 7 UI languages
        for lg, expected_gold in (
            ("en", "GOLD"), ("ru", "ЗОЛОТО"), ("uk", "ЗОЛОТО"), ("de", "GOLD"),
            ("es", "ORO"), ("pt-br", "OURO"), ("zh-cn", "黄金"),
            ("ru_RU", "ЗОЛОТО"), ("uk-UA", "ЗОЛОТО"), ("pt_BR", "OURO"), ("zh_CN", "黄金"),
        ):
            self.assertEqual(ttw._grade_badge("gold", language=lg), expected_gold)
        self.assertEqual(ttw._grade_badge("platinum", language="ru"), "ПЛАТИНА")
        self.assertEqual(ttw._grade_badge("silver", language="uk"), "СРІБЛО")
        self.assertEqual(ttw._grade_badge("achievement", language="ru"), "")
        # Self-audit: emit_test_toast propagates explicit language into event for Win32 toast
        import trophy_watcher as tw
        captured_win: list[dict] = []
        with tempfile.TemporaryDirectory(prefix="toast_lang_prop_") as td:
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                w = tw.TrophyWatcher(
                    td,
                    rpcs3_roots=[],
                    shadps4_roots=[],
                    sound_enabled=False,
                    win_overlay_enabled=True,
                    win_toast_fn=lambda ev, hdr: (captured_win.append(dict(ev)) or True),
                )
                ev = w.emit_test_toast(language="uk_UA", force_sound=False, force_win=True, enqueue=False)
                self.assertEqual(ev["language"], "uk")
                self.assertEqual(captured_win[0]["language"], "uk")
                self.assertEqual(ttw._grade_badge(captured_win[0]["grade"], language=captured_win[0]["language"]), "ЗОЛОТО")
        # Live Win32 smoke on local Windows workstation (skipped in headless CI)
        if sys.platform == "win32" and not os.environ.get("CI") and os.environ.get("CONTINUE_NO_WIN_TOAST") != "1":
            self.assertTrue(
                ttw.show_windows_toast(
                    "Smoke Trophy",
                    "Win32 overlay verified",
                    header="Trophy Unlocked",
                    grade="platinum",
                    duration_sec=0.3,
                    blocking=True,
                )
            )

    def test_frontend_and_pc_wiring_security(self):
        idx = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")
        seg = idx[idx.index("function showDomTrophyToast("):idx.index("const SH2_ECG_CSS")]
        self.assertNotIn("innerHTML", seg)
        self.assertNotIn("eval(", seg)
        self.assertIn("poll_trophy_toasts", seg)
        self.assertIn("test_trophy_toast", seg)
        self.assertIn("trophy_toast_enabled", seg)
        self.assertIn("trophy_sound_enabled", seg)
        self.assertIn("ra_enabled", seg)
        # Native Decky Gamescope toast includes trophy badge & localized grade label (VERIFY-R9 #8b)
        self.assertIn("TROPHY_GRADE_KEYS[ev.grade]", seg)

        bp_js = (ROOT / "pc" / "bp_public_settings.js").read_text(encoding="utf-8")
        self.assertIn("TrophySettingsControls", bp_js)

        bp_py = (ROOT / "pc" / "gamehub_bp.py").read_text(encoding="utf-8")
        self.assertIn("'poll_trophy_toasts'", bp_py)
        self.assertIn("'test_trophy_toast'", bp_py)
        bp_suffix = (ROOT / "pc" / "bp_suffix.js").read_text(encoding="utf-8")
        self.assertIn("startTrophyToastPoller()", bp_suffix)
        self.assertIn("__stopTrophyPoller()", bp_suffix)

    def test_transient_read_permission_error_causes_zero_false_toast_storm(self):
        """Regression (VERIFY-R13 #5b): transient PermissionError on trophy log must never re-toast old trophies."""
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_storm_") as td:
            data = Path(td)
            tdir = data / "trophies"
            tdir.mkdir()
            (tdir / "888001.json").write_text(json.dumps({
                "title": {"en": "Storm Guard"},
                "items": [
                    {"id": "1", "name": {"en": "Old One"}, "grade": "bronze"},
                    {"id": "2", "name": {"en": "Old Two"}, "grade": "silver"},
                    {"id": "3", "name": {"en": "Old Three"}, "grade": "gold"},
                    {"id": "4", "name": {"en": "Truly New"}, "grade": "platinum"},
                ],
            }), encoding="utf-8")
            log_path = tdir / "888001.log"
            log_path.write_text("1\t1700000001\n2\t1700000002\n3\t1700000003\n", encoding="utf-8")

            got: list[dict] = []
            fail_reads = {"active": False}
            real_read = tw.bounded_read_bytes

            def _flaky_read(path, *a, **kw):
                if fail_reads["active"] and Path(path).name == "888001.log":
                    raise PermissionError("temporary game write lock")
                return real_read(path, *a, **kw)

            with mock.patch.object(tw, "bounded_read_bytes", side_effect=_flaky_read):
                watcher = tw.TrophyWatcher(
                    data,
                    rpcs3_roots=[],
                    shadps4_roots=[],
                    sound_enabled=False,
                    toast_enabled=True,
                    win_overlay_enabled=False,
                    on_toast=lambda ev: got.append(ev),
                    poll_interval=0.1,
                )
                watcher.start()
                try:
                    time.sleep(0.25)
                    self.assertEqual(got, [])

                    # Simulate transient PermissionError coinciding with file mtime/size touch
                    fail_reads["active"] = True
                    log_path.write_text("1\t1700000001\n2\t1700000002\n3\t1700000003\n\n", encoding="utf-8")
                    time.sleep(0.35)
                    # Unlock file: old trophies #1..#3 must NOT re-fire!
                    fail_reads["active"] = False
                    time.sleep(0.35)
                    self.assertEqual(got, [], f"False toast storm on old trophies: {got}")

                    # Now unlock truly new trophy #4 -> ONLY #4 fires!
                    log_path.write_text(
                        "1\t1700000001\n2\t1700000002\n3\t1700000003\n4\t1700000004\n",
                        encoding="utf-8",
                    )
                    self.assertTrue(_wait_until(lambda: len(got) >= 1, timeout=3.0))
                    self.assertEqual([ev["name"] for ev in got], ["Truly New"])
                finally:
                    watcher.stop()

    def test_sfw_mode_suppresses_hidden_game_toasts_sound_and_overlay(self):
        """Regression (VERIFY-R14 #3): TrophyWatcher suppresses hidden 18+ pack & linked emulator unlocks under sfw_mode."""
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_sfw_") as td:
            root = Path(td)
            data = root / "data"
            tdir = data / "trophies"
            tdir.mkdir(parents=True)
            (root / "settings.json").write_text(json.dumps({
                "sfw_mode": True,
                "sfw_hidden_appids": [777010, 2900000777],
            }), encoding="utf-8")
            (data / "non_steam_links.json").write_text(json.dumps({
                "2900000777": {"emulator": "rpcs3", "title_id": "NPWR00999_00"},
            }), encoding="utf-8")
            (data / "trophy_sound.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")

            # Hidden local pack 777010 + visible pack 3100001
            (tdir / "777010.json").write_text(json.dumps({
                "title": {"en": "Secret Adult Game"},
                "items": [
                    {"id": "1", "name": {"en": "Old 1"}, "grade": "bronze"},
                    {"id": "2", "name": {"en": "Explicit Trophy"}, "grade": "gold"},
                ],
            }), encoding="utf-8")
            (tdir / "777010.log").write_text("1\t1700000001\n", encoding="utf-8")

            (tdir / "3100001.json").write_text(json.dumps({
                "title": {"en": "Safe Adventure"},
                "items": [
                    {"id": "1", "name": {"en": "Old Safe"}, "grade": "bronze"},
                    {"id": "2", "name": {"en": "Safe Gold"}, "grade": "gold"},
                ],
            }), encoding="utf-8")
            (tdir / "3100001.log").write_text("1\t1700000001\n", encoding="utf-8")

            # Hidden linked RPCS3 game
            rpcs3_root = root / "rpcs3_trophies"
            npwr = rpcs3_root / "NPWR00999_00"
            npwr.mkdir(parents=True)
            (npwr / "TROPCONF.SFM").write_text(
                '<trophyconf><title-name>Hidden PS3</title-name>'
                '<trophy id="000" hidden="no" ttype="B"><name>Old</name><detail>Old</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G"><name>Secret PS3</name><detail>Secret</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1700000001), (1, False, 0)]))

            got: list[dict] = []
            played: list[Path] = []
            win_shown: list[tuple[dict, str]] = []
            watcher = tw.TrophyWatcher(
                data,
                rpcs3_roots=[rpcs3_root],
                shadps4_roots=[],
                sound_enabled=True,
                toast_enabled=True,
                win_overlay_enabled=True,
                on_toast=lambda ev: got.append(ev),
                play_fn=lambda p: (played.append(p), True)[1],
                win_toast_fn=lambda ev, hdr: (win_shown.append((ev, hdr)), True)[1],
                poll_interval=0.1,
            )
            watcher.start()
            try:
                time.sleep(0.25)
                # Unlock in BOTH hidden games (pack + linked RPCS3)
                with open(tdir / "777010.log", "a", encoding="utf-8") as fh:
                    fh.write("2\t1700000002\n")
                (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1700000001), (1, True, 1700000002)]))
                time.sleep(0.4)
                self.assertEqual(got, [], f"Hidden games leaked toasts: {got}")
                self.assertEqual(watcher.pop_toasts(), [])
                self.assertEqual(played, [])
                self.assertEqual(win_shown, [])

                # Now unlock in visible game -> MUST fire normally!
                with open(tdir / "3100001.log", "a", encoding="utf-8") as fh:
                    fh.write("2\t1700000003\n")
                self.assertTrue(_wait_until(lambda: len(got) >= 1, timeout=3.0))
                self.assertEqual([ev["name"] for ev in got], ["Safe Gold"])
                self.assertEqual(len(played), 1)
                self.assertEqual(len(win_shown), 1)
            finally:
                watcher.stop()

    def test_o_trunc_and_partial_tropusr_cause_zero_false_toast_storm(self):
        """Regression (VERIFY-R14 #5): 0 B O_TRUNC on pack_log/shadps4_xml and truncated TROPUSR.DAT must never re-toast."""
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_trunc_") as td:
            root = Path(td)
            data = root / "data"
            tdir = data / "trophies"
            tdir.mkdir(parents=True)

            # 1. Pack log with 2 old unlocks
            (tdir / "888002.json").write_text(json.dumps({
                "title": {"en": "Pack Game"},
                "items": [
                    {"id": "1", "name": {"en": "Old Pack 1"}, "grade": "bronze"},
                    {"id": "2", "name": {"en": "Old Pack 2"}, "grade": "silver"},
                    {"id": "3", "name": {"en": "New Pack 3"}, "grade": "gold"},
                ],
            }), encoding="utf-8")
            log_path = tdir / "888002.log"
            old_log = "1\t1700000001\n2\t1700000002\n"
            log_path.write_text(old_log, encoding="utf-8")

            # 2. RPCS3 TROPUSR.DAT with 2 old unlocks
            rpcs3_root = root / "rpcs3"
            npwr = rpcs3_root / "NPWR00888_00"
            npwr.mkdir(parents=True)
            (npwr / "TROPCONF.SFM").write_text(
                '<trophyconf><title-name>Demons Souls</title-name>'
                '<trophy id="000" hidden="no" ttype="B"><name>Old PS3 1</name><detail>D1</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="S"><name>Old PS3 2</name><detail>D2</detail></trophy>'
                '<trophy id="002" hidden="no" ttype="G"><name>New PS3 3</name><detail>D3</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            usr_path = npwr / "TROPUSR.DAT"
            old_usr = _build_tropusr([(0, True, 1700000001), (1, True, 1700000002), (2, False, 0)])
            usr_path.write_bytes(old_usr)

            # 3. shadPS4 TROP.XML with 2 old unlocks
            ps4_root = root / "shadps4"
            xml_dir = ps4_root / "CUSA08888" / "trophyfiles" / "trophy00" / "Xml"
            xml_dir.mkdir(parents=True)
            xml_path = xml_dir / "TROP.XML"
            old_xml = (
                '<trophyconf><title-name>Bloodborne</title-name>'
                '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1700000001"><name>Old PS4 1</name><detail>D1</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="S" unlocked="true" timestamp="1700000002"><name>Old PS4 2</name><detail>D2</detail></trophy>'
                '<trophy id="002" hidden="no" ttype="G" unlocked="false"><name>New PS4 3</name><detail>D3</detail></trophy>'
                '</trophyconf>'
            )
            xml_path.write_text(old_xml, encoding="utf-8")

            got: list[dict] = []
            watcher = tw.TrophyWatcher(
                data,
                rpcs3_roots=[rpcs3_root],
                shadps4_roots=[ps4_root],
                sound_enabled=False,
                toast_enabled=True,
                win_overlay_enabled=False,
                on_toast=lambda ev: got.append(ev),
                poll_interval=0.1,
            )
            watcher.start()
            try:
                time.sleep(0.25)
                self.assertEqual(got, [])

                # Simulate mid-write truncation across all 3 sources
                log_path.write_bytes(b"")
                xml_path.write_bytes(b"")
                # Truncate TROPUSR.DAT right inside record #1 payload (len >= 64, valid magic, pos + rec_size > n)
                usr_path.write_bytes(old_usr[:64 + 112 + 40])
                time.sleep(0.35)

                # Rewrite the exact same old trophies back (non-atomic save completes without new unlock)
                log_path.write_text(old_log, encoding="utf-8")
                xml_path.write_text(old_xml, encoding="utf-8")
                usr_path.write_bytes(old_usr)
                time.sleep(0.35)
                self.assertEqual(got, [], f"False toast storm after truncation: {got}")

                # Also test partial pack_log (only line 1 of 2 written) -> monotonic union prevents storm on restore
                log_path.write_text("1\t1700000001\n", encoding="utf-8")
                time.sleep(0.25)
                log_path.write_text(old_log, encoding="utf-8")
                time.sleep(0.25)
                self.assertEqual(got, [], f"False toast storm after partial log rewrite: {got}")

                # Now unlock 1 truly new trophy per source -> ONLY those 3 fire!
                log_path.write_text(old_log + "3\t1700000003\n", encoding="utf-8")
                usr_path.write_bytes(_build_tropusr([(0, True, 1700000001), (1, True, 1700000002), (2, True, 1700000003)]))
                xml_path.write_text(old_xml.replace('id="002" hidden="no" ttype="G" unlocked="false"', 'id="002" hidden="no" ttype="G" unlocked="true" timestamp="1700000003"'), encoding="utf-8")
                self.assertTrue(_wait_until(lambda: len(got) >= 3, timeout=3.5))
                self.assertEqual({ev["name"] for ev in got}, {"New Pack 3", "New PS3 3", "New PS4 3"})
            finally:
                watcher.stop()

    def test_rpcs3_npwr_with_disc_serial_and_shadps4_shortcuts_vdf_respect_sfw_mode(self):
        """Regression (VERIFY-R15 #4): RPCS3 NPWR <-> BLUS/title & shadPS4 shortcuts.vdf match hidden AppIDs under sfw_mode."""
        import non_steam_resolver as nsr
        import trophy_watcher as tw

        def _build_shortcuts_vdf(entries: list[dict]) -> bytes:
            out = bytearray(b"\x00shortcuts\x00")
            for idx, entry in enumerate(entries):
                out.extend(b"\x00" + str(idx).encode("ascii") + b"\x00")
                out.extend(b"\x02appid\x00" + struct.pack("<I", entry["appid"] & 0xFFFFFFFF))
                for k in ("AppName", "Exe", "LaunchOptions"):
                    out.extend(b"\x01" + k.encode("ascii") + b"\x00" + entry.get(k, "").encode("utf-8") + b"\x00")
                out.extend(b"\x08")
            out.extend(b"\x08\x08")
            return bytes(out)

        with tempfile.TemporaryDirectory(prefix="toast_rpcs3_sfw_") as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "trophy_sound.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")
            (root / "settings.json").write_text(json.dumps({
                "sfw_mode": True,
                "sfw_hidden_appids": [2900000777, 2900000888],
            }), encoding="utf-8")
            # User link uses disc serial BLUS30428 (NOT NPWR00999_00!), and shadPS4 has NO link entry at all
            (data / "non_steam_links.json").write_text(json.dumps({
                "2900000777": {"emulator": "rpcs3", "title_id": "BLUS30428"},
            }), encoding="utf-8")

            # Steam userdata shortcuts.vdf defines both shortcuts (RPCS3 by title + BLUS30428, shadPS4 by CUSA08888)
            ud = root / "userdata"
            cfg = ud / "123456" / "config"
            cfg.mkdir(parents=True)
            (cfg / "shortcuts.vdf").write_bytes(_build_shortcuts_vdf([
                {"appid": 2900000777, "AppName": "Secret Adult PS3", "Exe": "/emu/rpcs3", "LaunchOptions": "/roms/BLUS30428/EBOOT.BIN"},
                {"appid": 2900000888, "AppName": "Renamed PS4 Shortcut", "Exe": "/emu/shadps4", "LaunchOptions": "/roms/CUSA08888/eboot.bin"},
            ]))

            # RPCS3 trophy dir is NPWR00999_00 with <title-name>Secret Adult PS3</title-name>
            rpcs3_root = root / "rpcs3"
            npwr = rpcs3_root / "NPWR00999_00"
            npwr.mkdir(parents=True)
            (npwr / "TROPCONF.SFM").write_text(
                '<trophyconf><title-name>Secret Adult PS3</title-name>'
                '<trophy id="000" hidden="no" ttype="B"><name>Old PS3</name><detail>D0</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G"><name>Explicit PS3 Unlock</name><detail>D1</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1700000001), (1, False, 0)]))

            # shadPS4 trophy dir is CUSA08888
            ps4_root = root / "shadps4"
            xml_dir = ps4_root / "CUSA08888" / "trophyfiles" / "trophy00" / "Xml"
            xml_dir.mkdir(parents=True)
            xml_path = xml_dir / "TROP.XML"
            xml_path.write_text(
                '<trophyconf><title-name>Different XML Name</title-name>'
                '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1700000001"><name>Old PS4</name><detail>D0</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G" unlocked="false"><name>Explicit PS4 Unlock</name><detail>D1</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )

            got: list[dict] = []
            played: list[Path] = []
            with mock.patch.dict(os.environ, {"CONTINUE_STEAM_USERDATA_DIR": str(ud)}):
                watcher = tw.TrophyWatcher(
                    data,
                    rpcs3_roots=[rpcs3_root],
                    shadps4_roots=[ps4_root],
                    sound_enabled=True,
                    toast_enabled=True,
                    win_overlay_enabled=False,
                    on_toast=lambda ev: got.append(ev),
                    play_fn=lambda p: (played.append(p), True)[1],
                    poll_interval=0.1,
                )
                watcher.start()
                try:
                    time.sleep(0.25)
                    (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1700000001), (1, True, 1700000002)]))
                    xml_path.write_text(
                        '<trophyconf><title-name>Different XML Name</title-name>'
                        '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1700000001"><name>Old PS4</name><detail>D0</detail></trophy>'
                        '<trophy id="001" hidden="no" ttype="G" unlocked="true" timestamp="1700000002"><name>Explicit PS4 Unlock</name><detail>D1</detail></trophy>'
                        '</trophyconf>',
                        encoding="utf-8",
                    )
                    time.sleep(0.45)
                    self.assertEqual(got, [], f"RPCS3/shadPS4 SFW bypass leaked toasts: {got}")
                    self.assertEqual(watcher.pop_toasts(), [])
                    self.assertEqual(played, [])
                finally:
                    watcher.stop()

    def test_startup_o_trunc_zero_byte_pack_log_and_new_empty_log(self):
        """Regression (VERIFY-R15 #7): 0 B O_TRUNC log at startup must NOT storm old trophies; new post-start log still fires."""
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="toast_startup_trunc_") as td:
            data = Path(td)
            tdir = data / "trophies"
            tdir.mkdir()
            (tdir / "888009.json").write_text(json.dumps({
                "title": {"en": "Startup O_TRUNC Game"},
                "items": [
                    {"id": "1", "name": {"en": "Old 1"}, "grade": "bronze"},
                    {"id": "2", "name": {"en": "Old 2"}, "grade": "silver"},
                    {"id": "3", "name": {"en": "Brand New 3"}, "grade": "gold"},
                ],
            }), encoding="utf-8")
            # File exists at startup with 0 B (simulating writer holding O_TRUNC mid-rewrite)
            log_path = tdir / "888009.log"
            log_path.write_bytes(b"")

            (tdir / "888010.json").write_text(json.dumps({
                "title": {"en": "Fresh Post-Start Game"},
                "items": [
                    {"id": "1", "name": {"en": "First Unlock"}, "grade": "bronze"},
                ],
            }), encoding="utf-8")

            got: list[dict] = []
            watcher = tw.TrophyWatcher(
                data,
                rpcs3_roots=[],
                shadps4_roots=[],
                sound_enabled=False,
                toast_enabled=True,
                win_overlay_enabled=False,
                on_toast=lambda ev: got.append(ev),
                poll_interval=0.1,
            )
            watcher.start()
            try:
                time.sleep(0.25)
                # Writer finishes flushing existing old trophies #1 and #2 -> MUST seed baseline, 0 false toasts!
                log_path.write_text("1\t1700000001\n2\t1700000002\n", encoding="utf-8")
                time.sleep(0.35)
                self.assertEqual(got, [], f"Startup 0 B O_TRUNC triggered false toast storm: {got}")

                # Subsequent real unlock #3 -> MUST fire ONLY #3!
                log_path.write_text("1\t1700000001\n2\t1700000002\n3\t1700000003\n", encoding="utf-8")
                self.assertTrue(_wait_until(lambda: len(got) >= 1, timeout=3.0))
                self.assertEqual([ev["name"] for ev in got], ["Brand New 3"])

                # Brand-new log created at 0 B AFTER startup, then trophy #1 written -> MUST fire First Unlock!
                new_log = tdir / "888010.log"
                new_log.write_bytes(b"")
                time.sleep(0.25)
                new_log.write_text("1\t1700000010\n", encoding="utf-8")
                self.assertTrue(_wait_until(lambda: len(got) >= 2, timeout=3.0))
                self.assertEqual([ev["name"] for ev in got], ["Brand New 3", "First Unlock"])
            finally:
                watcher.stop()

    def test_rpcs3_renamed_shortcut_param_sfo_and_custom_steam_root_userdata(self):
        """Regression (VERIFY-R16 #4): renamed RPCS3 shortcut matches via savedata PARAM.SFO TITLE and custom --steam userdata."""
        import trophy_watcher as tw

        def _build_param_sfo(entries: dict[str, str]) -> bytes:
            items = sorted(entries.items())
            key_table = bytearray()
            data_table = bytearray()
            index_entries = bytearray()
            for k, v in items:
                k_off = len(key_table)
                key_table.extend(k.encode("utf-8") + b"\x00")
                d_off = len(data_table)
                vb = v.encode("utf-8") + b"\x00"
                data_table.extend(vb)
                index_entries.extend(struct.pack("<HHIII", k_off, 0x0204, len(vb), len(vb), d_off))
            key_start = 20 + len(index_entries)
            while (key_start + len(key_table)) % 4:
                key_table.append(0)
            data_start = key_start + len(key_table)
            header = struct.pack("<4sIIII", b"\x00PSF", 0x00000101, key_start, data_start, len(items))
            return bytes(header + index_entries + key_table + data_table)

        def _build_shortcuts_vdf(entries: list[dict]) -> bytes:
            out = bytearray(b"\x00shortcuts\x00")
            for idx, entry in enumerate(entries):
                out.extend(b"\x00" + str(idx).encode("ascii") + b"\x00")
                out.extend(b"\x02appid\x00" + struct.pack("<I", entry["appid"] & 0xFFFFFFFF))
                for k in ("AppName", "Exe", "LaunchOptions"):
                    out.extend(b"\x01" + k.encode("ascii") + b"\x00" + entry.get(k, "").encode("utf-8") + b"\x00")
                out.extend(b"\x08")
            out.extend(b"\x08\x08")
            return bytes(out)

        with tempfile.TemporaryDirectory(prefix="toast_rpcs3_sfo_") as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "trophy_sound.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")
            (root / "settings.json").write_text(json.dumps({
                "sfw_mode": True,
                "sfw_hidden_appids": [2900000777, 2900000888],
            }), encoding="utf-8")

            # Custom Steam root (NO CONTINUE_STEAM_USERDATA_DIR env!)
            custom_steam = root / "custom_steam"
            cfg = custom_steam / "userdata" / "55555" / "config"
            cfg.mkdir(parents=True)
            (cfg / "shortcuts.vdf").write_bytes(_build_shortcuts_vdf([
                # Renamed/localized AppName does NOT match "KARAKARA", only disc serial BLUS30428 in LaunchOptions!
                {"appid": 2900000777, "AppName": "Моя Візуальна Новела", "Exe": "/emu/rpcs3", "LaunchOptions": "/roms/BLUS30428/EBOOT.BIN"},
                {"appid": 2900000888, "AppName": "Custom Steam PS4", "Exe": "/emu/shadps4", "LaunchOptions": "/roms/CUSA07777/eboot.bin"},
            ]))

            # RPCS3 layout: dev_hdd0 -> user profile -> {trophy, savedata}
            rpcs3_home = root / "dev_hdd0" / "home" / "00000001"
            rpcs3_trophy = rpcs3_home / "trophy"
            npwr = rpcs3_trophy / "NPWR00999_00"
            npwr.mkdir(parents=True)
            (npwr / "TROPCONF.SFM").write_text(
                '<trophyconf><title-name>KARAKARA</title-name>'
                '<trophy id="000" hidden="no" ttype="B"><name>Old</name><detail>D0</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G"><name>Explicit PS3 Unlock</name><detail>D1</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1700000001), (1, False, 0)]))
            # Companion savedata folder carries disc serial BLUS30428 -> PARAM.SFO TITLE="KARAKARA"
            sd_dir = rpcs3_home / "savedata" / "BLUS30428DATA"
            sd_dir.mkdir(parents=True)
            (sd_dir / "PARAM.SFO").write_bytes(_build_param_sfo({"TITLE_ID": "BLUS30428", "TITLE": "KARAKARA"}))

            # shadPS4 trophy dir CUSA07777 matched ONLY via custom --steam userdata_dirs_fn
            ps4_root = root / "shadps4"
            xml_dir = ps4_root / "CUSA07777" / "trophyfiles" / "trophy00" / "Xml"
            xml_dir.mkdir(parents=True)
            xml_path = xml_dir / "TROP.XML"
            xml_path.write_text(
                '<trophyconf><title-name>Unrelated XML</title-name>'
                '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1700000001"><name>Old</name><detail>D0</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G" unlocked="false"><name>Explicit PS4 Unlock</name><detail>D1</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )

            got: list[dict] = []
            played: list[Path] = []
            with mock.patch.dict(os.environ, {"CONTINUE_STEAM_USERDATA_DIR": ""}):
                watcher = tw.TrophyWatcher(
                    data,
                    rpcs3_roots=[rpcs3_trophy],
                    shadps4_roots=[ps4_root],
                    sound_enabled=True,
                    toast_enabled=True,
                    win_overlay_enabled=False,
                    userdata_dirs_fn=lambda: [custom_steam / "userdata"],
                    on_toast=lambda ev: got.append(ev),
                    play_fn=lambda p: (played.append(p), True)[1],
                    poll_interval=0.1,
                )
                # Direct match check (without env var!)
                self.assertIn(2900000777, watcher._matched_appids_for_emulator("NPWR00999_00", game_title="KARAKARA", emulator="rpcs3"))
                self.assertIn(2900000888, watcher._matched_appids_for_emulator("CUSA07777", game_title="Unrelated XML", emulator="shadps4"))

                watcher.start()
                try:
                    time.sleep(0.25)
                    (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([(0, True, 1700000001), (1, True, 1700000002)]))
                    xml_path.write_text(
                        '<trophyconf><title-name>Unrelated XML</title-name>'
                        '<trophy id="000" hidden="no" ttype="B" unlocked="true" timestamp="1700000001"><name>Old</name><detail>D0</detail></trophy>'
                        '<trophy id="001" hidden="no" ttype="G" unlocked="true" timestamp="1700000002"><name>Explicit PS4 Unlock</name><detail>D1</detail></trophy>'
                        '</trophyconf>',
                        encoding="utf-8",
                    )
                    time.sleep(0.45)
                    self.assertEqual(got, [], f"Renamed RPCS3 / custom --steam SFW bypass leaked toasts: {got}")
                    self.assertEqual(watcher.pop_toasts(), [])
                    self.assertEqual(played, [])
                finally:
                    watcher.stop()


if __name__ == "__main__":
    unittest.main()
