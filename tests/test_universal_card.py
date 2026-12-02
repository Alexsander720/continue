"""Tests for steam_local_facts.py, resume_notes.py, and universal card integration."""
import asyncio
import importlib.util
import json
import logging
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _setup_sys_path():
    if str(PY_MODULES) not in sys.path:
        sys.path.insert(0, str(PY_MODULES))
    plugin_dir = str(ROOT / "plugin")
    if plugin_dir not in sys.path:
        sys.path.insert(0, plugin_dir)


# ─── VDF / steam_local_facts tests ───────────────────────────────────────────

class VdfParserTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        import steam_local_facts as slf
        self.slf = slf

    def test_tokenize_simple_kv(self):
        tokens = self.slf._tokenize('"key" "value"')
        self.assertEqual(tokens, ["key", "value"])

    def test_tokenize_nested(self):
        tokens = self.slf._tokenize('"a" { "b" "c" }')
        self.assertEqual(tokens, ["a", "{", "b", "c", "}"])

    def test_tokenize_strips_comments(self):
        tokens = self.slf._tokenize('"k" "v" // comment\n"k2" "v2"')
        self.assertEqual(tokens, ["k", "v", "k2", "v2"])

    def test_parse_flat(self):
        tokens = self.slf._tokenize('"key" "value"')
        result = self.slf._parse(tokens)
        self.assertEqual(result["key"], "value")

    def test_parse_nested(self):
        tokens = self.slf._tokenize('"outer" { "inner" "42" }')
        result = self.slf._parse(tokens)
        self.assertIsInstance(result["outer"], dict)
        self.assertEqual(result["outer"]["inner"], "42")

    def test_app_node_full_path(self):
        vdf_text = (
            '"UserLocalConfigStore" {\n'
            '  "Software" {\n'
            '    "Valve" {\n'
            '      "Steam" {\n'
            '        "apps" {\n'
            '          "12345" {\n'
            '            "LastPlayed" "1700000000"\n'
            '            "Playtime" "180"\n'
            '          }\n'
            '        }\n'
            '      }\n'
            '    }\n'
            '  }\n'
            '}\n'
        )
        vdf = self.slf._parse(self.slf._tokenize(vdf_text))
        node = self.slf._app_node(vdf, "12345")
        self.assertIsNotNone(node)
        self.assertEqual(node["lastplayed"], "1700000000")
        self.assertEqual(node["playtime"], "180")

    def test_app_node_missing_returns_none(self):
        vdf = {}
        self.assertIsNone(self.slf._app_node(vdf, "99999"))

    def test_get_facts_with_mocked_vdf(self):
        """get_facts returns last_played_ts and playtime_minutes from a fake VDF."""
        slf = self.slf
        vdf_text = (
            '"UserLocalConfigStore" {\n'
            '  "Software" {\n'
            '    "Valve" {\n'
            '      "Steam" {\n'
            '        "apps" {\n'
            '          "367520" {\n'
            '            "LastPlayed" "1700000000"\n'
            '            "Playtime" "300"\n'
            '          }\n'
            '        }\n'
            '      }\n'
            '    }\n'
            '  }\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            ud = Path(tmpdir) / "userdata" / "9999" / "config"
            ud.mkdir(parents=True)
            (ud / "localconfig.vdf").write_text(vdf_text, encoding="utf-8")

            def fake_dirs():
                return [Path(tmpdir) / "userdata"]

            with mock.patch.object(slf, "_steam_userdata_dirs", fake_dirs):
                facts = slf.get_facts(367520)
        self.assertEqual(facts.get("last_played_ts"), 1700000000)
        self.assertEqual(facts.get("playtime_minutes"), 300)

    def test_get_facts_missing_vdf_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [Path(tmpdir) / "missing"]):
                facts = self.slf.get_facts(367520)
        self.assertIsInstance(facts, dict)
        self.assertNotIn("last_played_ts", facts)

    def test_get_facts_oversized_vdf_skipped(self):
        slf = self.slf
        with tempfile.TemporaryDirectory() as tmpdir:
            ud = Path(tmpdir) / "userdata" / "9999" / "config"
            ud.mkdir(parents=True)
            vdf_path = ud / "localconfig.vdf"
            # Write a file that appears larger than _MAX_VDF_BYTES to stat
            vdf_path.write_text('"key" "val"\n', encoding="utf-8")

            def fake_dirs():
                return [Path(tmpdir) / "userdata"]

            with mock.patch.object(slf, "_steam_userdata_dirs", fake_dirs):
                with mock.patch("os.stat") as mock_stat:
                    stat_result = mock.MagicMock()
                    stat_result.st_size = slf._MAX_VDF_BYTES + 1
                    stat_result.st_mtime = 0.0
                    mock_stat.return_value = stat_result
                    # Path.stat() is used in the actual code, so patch that
                    pass
            # Test via size check on the real module path
            orig_max = slf._MAX_VDF_BYTES
            slf._MAX_VDF_BYTES = 5  # Smaller than any real VDF
            try:
                ud2 = Path(tmpdir) / "userdata" / "9999" / "config"
                vdf_path.write_text('"key" "val"\n', encoding="utf-8")
                with mock.patch.object(slf, "_steam_userdata_dirs", fake_dirs):
                    facts = slf.get_facts(367520)
                self.assertNotIn("last_played_ts", facts)
            finally:
                slf._MAX_VDF_BYTES = orig_max

    def test_get_facts_malformed_vdf_skipped(self):
        slf = self.slf
        with tempfile.TemporaryDirectory() as tmpdir:
            ud = Path(tmpdir) / "userdata" / "9999" / "config"
            ud.mkdir(parents=True)
            (ud / "localconfig.vdf").write_text('{ invalid json vdf }{{{', encoding="utf-8")

            def fake_dirs():
                return [Path(tmpdir) / "userdata"]

            with mock.patch.object(slf, "_steam_userdata_dirs", fake_dirs):
                facts = slf.get_facts(367520)
        self.assertIsInstance(facts, dict)

    def test_get_facts_never_raises(self):
        with mock.patch.object(self.slf, "_steam_userdata_dirs", side_effect=RuntimeError("boom")):
            facts = self.slf.get_facts(99999)
        self.assertIsInstance(facts, dict)

    def test_no_steamid_or_username_in_facts(self):
        slf = self.slf
        vdf_text = (
            '"UserLocalConfigStore" {\n'
            '  "Software" {\n'
            '    "Valve" {\n'
            '      "Steam" {\n'
            '        "apps" {\n'
            '          "12345" {\n'
            '            "LastPlayed" "1700000000"\n'
            '            "Playtime" "60"\n'
            '          }\n'
            '        }\n'
            '      }\n'
            '    }\n'
            '  }\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            ud = Path(tmpdir) / "userdata" / "1234567890" / "config"
            ud.mkdir(parents=True)
            (ud / "localconfig.vdf").write_text(vdf_text, encoding="utf-8")

            def fake_dirs():
                return [Path(tmpdir) / "userdata"]

            with mock.patch.object(slf, "_steam_userdata_dirs", fake_dirs):
                facts = slf.get_facts(12345)
        # Steam UID must NOT appear in any returned value
        facts_str = json.dumps(facts)
        self.assertNotIn("1234567890", facts_str, "SteamID must not appear in facts")
        # Temp dir path (OS username) must not appear
        self.assertNotIn(str(Path(tmpdir).name), facts_str)

    def test_screenshot_discovery(self):
        slf = self.slf
        with tempfile.TemporaryDirectory() as tmpdir:
            shots_dir = Path(tmpdir) / "userdata" / "9999" / "760" / "remote" / "12345" / "screenshots"
            shots_dir.mkdir(parents=True)
            (shots_dir / "2024_01_01_01.jpg").write_bytes(b"\xff\xd8\xff")
            time.sleep(0.01)
            (shots_dir / "2024_06_01_01.png").write_bytes(b"\x89PNG")

            def fake_dirs():
                return [Path(tmpdir) / "userdata"]

            with mock.patch.object(slf, "_steam_userdata_dirs", fake_dirs):
                facts = slf.get_facts(12345)
        self.assertTrue(facts.get("has_screenshot"))
        self.assertIn("screenshot_mtime", facts)
        # screenshot_path must not be in UI return from format functions
        # (it's internal only — not leaked through format helpers)


# ─── Relative time and playtime formatting ───────────────────────────────────

class RelativeTimeTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        import steam_local_facts as slf
        self.slf = slf

    def test_format_today(self):
        now = time.time()
        result = self.slf.format_relative_time(int(now - 100), now)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_format_yesterday(self):
        now = time.time()
        result = self.slf.format_relative_time(int(now - 86400 - 100), now)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_format_days(self):
        now = time.time()
        result = self.slf.format_relative_time(int(now - 10 * 86400), now)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_format_months(self):
        now = time.time()
        result = self.slf.format_relative_time(int(now - 400 * 86400), now)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_format_playtime_minutes(self):
        result = self.slf.format_playtime(45)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_format_playtime_hours(self):
        result = self.slf.format_playtime(120)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_all_seven_languages_produce_output(self):
        import ui_i18n
        slf = self.slf
        now = time.time()
        for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
            os.environ["CONTINUE_LANG"] = lang
            ui_i18n._LANG_CACHE = {}  # flush cache if any
            r = slf.format_relative_time(int(now - 5 * 86400), now)
            self.assertIsInstance(r, str)
            self.assertGreater(len(r), 0, f"Empty relative time for {lang}")
            p = slf.format_playtime(90)
            self.assertIsInstance(p, str)
            self.assertGreater(len(p), 0, f"Empty playtime for {lang}")
        os.environ.pop("CONTINUE_LANG", None)
        ui_i18n._LANG_CACHE = {}


# ─── ResumeNotes tests ────────────────────────────────────────────────────────

class ResumeNotesTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        from resume_notes import ResumeNotes
        self.ResumeNotes = ResumeNotes
        self._tmp = tempfile.TemporaryDirectory(prefix="rn-test-")
        self.path = Path(self._tmp.name) / "resume_notes.json"

    def tearDown(self):
        self._tmp.cleanup()

    def _notes(self):
        return self.ResumeNotes(str(self.path))

    def test_get_missing_returns_none(self):
        self.assertIsNone(self._notes().get("12345"))

    def test_set_and_get(self):
        n = self._notes()
        stored = n.set("12345", "chapter 3")
        self.assertEqual(stored, "chapter 3")
        self.assertEqual(n.get("12345"), "chapter 3")

    def test_update_overwrites(self):
        n = self._notes()
        n.set("12345", "chapter 3")
        n.set("12345", "chapter 7")
        self.assertEqual(n.get("12345"), "chapter 7")

    def test_empty_string_deletes(self):
        n = self._notes()
        n.set("12345", "chapter 3")
        result = n.set("12345", "")
        self.assertIsNone(result)
        self.assertIsNone(n.get("12345"))

    def test_whitespace_only_deletes(self):
        n = self._notes()
        n.set("12345", "something")
        result = n.set("12345", "   \t  ")
        self.assertIsNone(result)
        self.assertIsNone(n.get("12345"))

    def test_240_char_cap(self):
        from resume_notes import _MAX_CHARS
        n = self._notes()
        long_note = "x" * 500
        stored = n.set("12345", long_note)
        self.assertEqual(len(stored), _MAX_CHARS)

    def test_control_chars_stripped(self):
        n = self._notes()
        stored = n.set("12345", "hello\x00\x01\x07world")
        self.assertNotIn("\x00", stored)
        self.assertNotIn("\x01", stored)
        self.assertNotIn("\x07", stored)
        self.assertIn("hello", stored)
        self.assertIn("world", stored)

    def test_newlines_preserved(self):
        n = self._notes()
        # \n (0x0A) is NOT in the control-char strip range
        stored = n.set("12345", "line1\nline2")
        self.assertIn("line1", stored)
        self.assertIn("line2", stored)

    def test_invalid_appid_raises(self):
        n = self._notes()
        with self.assertRaises(ValueError):
            n.get("abc")
        with self.assertRaises(ValueError):
            n.set("not-an-id", "note")
        with self.assertRaises(ValueError):
            n.get("12.34")

    def test_multiple_games_isolated(self):
        n = self._notes()
        n.set("111", "note A")
        n.set("222", "note B")
        self.assertEqual(n.get("111"), "note A")
        self.assertEqual(n.get("222"), "note B")
        n.set("111", "")
        self.assertIsNone(n.get("111"))
        self.assertEqual(n.get("222"), "note B")

    def test_atomic_persistence(self):
        """Data survives a new ResumeNotes instance loading the same file."""
        n1 = self._notes()
        n1.set("42", "saved note")
        n2 = self._notes()
        self.assertEqual(n2.get("42"), "saved note")

    def test_concurrent_writes_do_not_corrupt(self):
        n = self._notes()
        errors = []

        def writer(appid, note):
            try:
                n.set(str(appid), note)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(i, f"note {i}")) for i in range(1, 10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertFalse(errors, f"Concurrent write errors: {errors}")
        # File must be valid JSON
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)

    def test_no_tmp_file_left_on_success(self):
        n = self._notes()
        n.set("12345", "note")
        tmps = list(Path(self._tmp.name).glob("*.tmp"))
        self.assertEqual(tmps, [], "Temp files must be cleaned up after successful write")


# ─── Integration: get_card includes note + universal ─────────────────────────

def _make_plugin(tmpdir):
    """Load plugin.main.Plugin in an isolated subprocess-safe context."""
    plugin_dir = ROOT / "plugin"
    sys.path[:0] = [str(plugin_dir / "py_modules"), str(plugin_dir)]
    decky = types.ModuleType("decky")
    decky.DECKY_PLUGIN_RUNTIME_DIR = str(Path(tmpdir) / "runtime")
    decky.logger = logging.getLogger("test-decky")
    sys.modules["decky"] = decky

    aiohttp = types.ModuleType("aiohttp")
    aiohttp.ClientSession = lambda *a, **kw: (_ for _ in ()).throw(OSError("no network"))
    aiohttp.ClientTimeout = lambda *a, **kw: None
    sys.modules["aiohttp"] = aiohttp

    from ddsaves import _common
    for attr in ("steam_roots", "steam_libraries", "documents_dirs", "game_dirs", "steam_userdata", "proton_user", "windows_users"):
        if hasattr(_common, attr):
            setattr(_common, attr, lambda *a, **kw: [])
    _common.deck_home = lambda: Path(tmpdir)

    spec = importlib.util.spec_from_file_location("plugin_under_test", plugin_dir / "main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    plugin = main.Plugin()
    plugin._steam_root = lambda: str(Path(tmpdir) / "Steam")
    return plugin


class GetCardIntegrationTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        self._tmp = tempfile.TemporaryDirectory(prefix="gc-test-")
        self._loop = asyncio.new_event_loop()

    def tearDown(self):
        self._loop.close()
        self._tmp.cleanup()

    def _run(self, coro):
        return self._loop.run_until_complete(coro)

    def test_get_card_includes_note_field(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        # Pre-set a note
        plugin._resume_notes.set("367520", "just before final boss")
        card = self._run(asyncio.wait_for(plugin.get_card(367520, "Test Game"), 5))
        self.assertIsInstance(card, dict)
        self.assertEqual(card.get("note"), "just before final boss")

    def test_get_card_note_none_when_unset(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        card = self._run(asyncio.wait_for(plugin.get_card(367520, "Test Game"), 5))
        self.assertIsInstance(card, dict)
        self.assertIn("note", card)
        self.assertIsNone(card["note"])

    def test_get_card_no_universal_when_toggle_off(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        self._run(plugin.set_setting("universal_steam_facts", False))
        card = self._run(asyncio.wait_for(plugin.get_card(367520, "Test Game"), 5))
        self.assertIsInstance(card, dict)
        self.assertNotIn("universal", card)

    def test_get_card_universal_absent_when_no_facts(self):
        """When steam_local_facts returns empty, 'universal' key is omitted."""
        import steam_local_facts as slf
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        with mock.patch.object(slf, "get_facts", return_value={}):
            card = self._run(asyncio.wait_for(plugin.get_card(367520, "Test Game"), 5))
        self.assertIsInstance(card, dict)
        self.assertNotIn("universal", card)

    def test_get_card_universal_contains_text_fields(self):
        """When steam_local_facts returns data, universal has human-readable text."""
        import steam_local_facts as slf
        fake_ts = int(time.time()) - 86400 * 3
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        with mock.patch.object(slf, "get_facts", return_value={"last_played_ts": fake_ts, "playtime_minutes": 150}):
            card = self._run(asyncio.wait_for(plugin.get_card(367520, "Test Game"), 5))
        self.assertIsInstance(card, dict)
        universal = card.get("universal")
        self.assertIsNotNone(universal)
        self.assertEqual(universal["last_played_ts"], fake_ts)
        self.assertEqual(universal["playtime_minutes"], 150)
        self.assertIsInstance(universal.get("last_played_text"), str)
        self.assertIsInstance(universal.get("playtime_text"), str)

    def test_set_and_get_resume_note_roundtrip(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        stored = self._run(asyncio.wait_for(plugin.set_resume_note(367520, "world 3-4"), 5))
        self.assertEqual(stored, "world 3-4")
        retrieved = self._run(asyncio.wait_for(plugin.get_resume_note(367520), 5))
        self.assertEqual(retrieved, "world 3-4")

    def test_set_resume_note_clears_on_empty(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        self._run(asyncio.wait_for(plugin.set_resume_note(367520, "some note"), 5))
        result = self._run(asyncio.wait_for(plugin.set_resume_note(367520, ""), 5))
        self.assertIsNone(result)
        retrieved = self._run(asyncio.wait_for(plugin.get_resume_note(367520), 5))
        self.assertIsNone(retrieved)

    def test_universal_facts_toggle_is_valid_setting(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        settings = self._run(asyncio.wait_for(plugin.set_setting("universal_steam_facts", False), 5))
        self.assertFalse(settings["universal_steam_facts"])
        settings = self._run(asyncio.wait_for(plugin.set_setting("universal_steam_facts", True), 5))
        self.assertTrue(settings["universal_steam_facts"])


# ─── XSS escaping (structural check) ─────────────────────────────────────────

class XssEscapingTests(unittest.TestCase):
    """Verify note text from the backend contains no HTML — the frontend
    must render it via React h() text nodes, not innerHTML."""

    def setUp(self):
        _setup_sys_path()

    def test_note_returned_as_plain_string(self):
        from resume_notes import ResumeNotes
        with tempfile.TemporaryDirectory() as tmpdir:
            n = ResumeNotes(str(Path(tmpdir) / "notes.json"))
            xss_attempt = '<script>alert(1)</script>'
            stored = n.set("12345", xss_attempt)
            # Backend stores the raw string — the frontend is responsible for
            # safe rendering via React text nodes (never innerHTML). The backend
            # must not silently mangle user data, but also must not output HTML.
            self.assertEqual(stored, xss_attempt)
            # Verify it round-trips correctly so the frontend can safely escape it
            self.assertEqual(n.get("12345"), xss_attempt)

    def test_index_js_note_rendering_no_innerhtml(self):
        """index.js must not render note text via innerHTML (XSS risk)."""
        index_js = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")
        # Look for any innerHTML assignment that could include the note field
        import re
        # A naive but effective check: innerHTML should never receive card.note directly
        dangerous = re.findall(r'innerHTML\s*=.*?card\.note', index_js)
        self.assertFalse(dangerous, f"Potential XSS: innerHTML set from card.note: {dangerous}")


# ─── get_universal_facts standalone method ───────────────────────────────────

class GetUniversalFactsTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        self._loop = asyncio.new_event_loop()

    def tearDown(self):
        self._loop.close()

    def _run(self, coro):
        return self._loop.run_until_complete(coro)

    def test_invalid_appid_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin = _make_plugin(tmpdir)
            self._run(plugin._main())
            result = self._run(asyncio.wait_for(plugin.get_universal_facts("not-an-id"), 5))
            self.assertIsInstance(result, dict)
            self.assertEqual(result, {})

    def test_returns_dict_always(self):
        import steam_local_facts as slf
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin = _make_plugin(tmpdir)
            self._run(plugin._main())
            with mock.patch.object(slf, "get_facts", return_value={}):
                result = self._run(asyncio.wait_for(plugin.get_universal_facts(367520), 5))
            self.assertIsInstance(result, dict)

    def test_includes_last_played_text(self):
        import steam_local_facts as slf
        fake_ts = int(time.time()) - 2 * 86400
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin = _make_plugin(tmpdir)
            self._run(plugin._main())
            with mock.patch.object(slf, "get_facts", return_value={"last_played_ts": fake_ts}):
                result = self._run(asyncio.wait_for(plugin.get_universal_facts(367520), 5))
            self.assertIn("last_played_text", result)
            self.assertIsInstance(result["last_played_text"], str)


# ─── Non-Steam AppID (uint32) support ────────────────────────────────────────

class NonSteamAppIdTests(unittest.TestCase):
    """Non-Steam shortcuts use AppIDs > 2^31. Must be accepted everywhere."""

    def setUp(self):
        _setup_sys_path()
        self._tmp = tempfile.TemporaryDirectory(prefix="ns-appid-test-")

    def tearDown(self):
        self._tmp.cleanup()

    def _notes(self):
        from resume_notes import ResumeNotes
        return ResumeNotes(str(Path(self._tmp.name) / "notes.json"))

    def test_max_uint32_accepted_by_resume_notes(self):
        n = self._notes()
        result = n.set("4294967295", "final boss checkpoint")
        self.assertEqual(result, "final boss checkpoint")
        self.assertEqual(n.get("4294967295"), "final boss checkpoint")

    def test_large_non_steam_appid_accepted(self):
        n = self._notes()
        result = n.set("3294967295", "emudeck shortcut")
        self.assertEqual(result, "emudeck shortcut")

    def test_one_is_accepted(self):
        n = self._notes()
        self.assertIsNone(n.get("1"))
        n.set("1", "tiny")
        self.assertEqual(n.get("1"), "tiny")

    def test_zero_is_rejected(self):
        n = self._notes()
        with self.assertRaises(ValueError):
            n.get("0")
        with self.assertRaises(ValueError):
            n.set("0", "note")

    def test_overflow_appid_rejected(self):
        n = self._notes()
        with self.assertRaises(ValueError):
            n.get("4294967296")
        with self.assertRaises(ValueError):
            n.set("4294967296", "overflow")

    def test_negative_appid_rejected(self):
        n = self._notes()
        with self.assertRaises(ValueError):
            n.set("-1", "negative")

    def test_set_entry_non_steam_appid(self):
        n = self._notes()
        entry = n.set_entry("3294967295", "chapter 3", "LT aim RT fire")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["note"], "chapter 3")
        self.assertEqual(entry["controls"], "LT aim RT fire")

    def test_get_entry_non_steam_appid(self):
        n = self._notes()
        n.set_entry("3294967295", "note text", "RB parry")
        got = n.get_entry("3294967295")
        self.assertEqual(got["note"], "note text")
        self.assertEqual(got["controls"], "RB parry")
        self.assertIsInstance(got["updated_at"], int)

    def test_steam_local_facts_non_steam_appid(self):
        import steam_local_facts as slf
        result = slf.get_facts(3294967295)
        self.assertIsInstance(result, dict)


# ─── Controls / keybinds entry tests ─────────────────────────────────────────

class ResumeNotesEntryTests(unittest.TestCase):
    """Tests for the new get_entry / set_entry structured API."""

    def setUp(self):
        _setup_sys_path()
        self._tmp = tempfile.TemporaryDirectory(prefix="entry-test-")

    def tearDown(self):
        self._tmp.cleanup()

    def _notes(self):
        from resume_notes import ResumeNotes
        return ResumeNotes(str(Path(self._tmp.name) / "notes.json"))

    def test_get_entry_missing_returns_empty_dict(self):
        n = self._notes()
        entry = n.get_entry("42")
        self.assertEqual(entry["note"], "")
        self.assertEqual(entry["controls"], "")
        self.assertIsNone(entry["updated_at"])

    def test_set_entry_stores_dict(self):
        n = self._notes()
        entry = n.set_entry("42", "chapter 3", "LT aim RT fire")
        self.assertEqual(entry["note"], "chapter 3")
        self.assertEqual(entry["controls"], "LT aim RT fire")
        self.assertIsInstance(entry["updated_at"], int)

    def test_set_entry_persists_across_instances(self):
        n1 = self._notes()
        n1.set_entry("42", "my note", "Y dodge")
        n2 = self._notes()
        got = n2.get_entry("42")
        self.assertEqual(got["note"], "my note")
        self.assertEqual(got["controls"], "Y dodge")

    def test_set_entry_clears_on_both_empty(self):
        n = self._notes()
        n.set_entry("42", "note", "ctrl")
        result = n.set_entry("42", "", "")
        self.assertIsNone(result)
        self.assertIsNone(n.get("42"))

    def test_controls_capped_at_160_chars(self):
        n = self._notes()
        long_ctrl = "X" * 200
        entry = n.set_entry("42", "note", long_ctrl)
        self.assertEqual(len(entry["controls"]), 160)

    def test_legacy_string_read_as_entry(self):
        path = Path(self._tmp.name) / "notes.json"
        path.write_text('{"42": "legacy plain text"}', encoding="utf-8")
        from resume_notes import ResumeNotes
        n = ResumeNotes(str(path))
        entry = n.get_entry("42")
        self.assertEqual(entry["note"], "legacy plain text")
        self.assertEqual(entry["controls"], "")
        self.assertIsNone(entry["updated_at"])

    def test_set_preserves_string_format(self):
        """set() must still write plain strings for backward compat with security tests."""
        n = self._notes()
        n.set("42", "my note")
        raw = json.loads(Path(self._tmp.name).glob("notes.json").__next__().read_text())
        self.assertIsInstance(raw["42"], str)

    def test_get_reads_note_from_legacy_string(self):
        n = self._notes()
        n.set("42", "legacy")
        self.assertEqual(n.get("42"), "legacy")


if __name__ == "__main__":
    unittest.main()
