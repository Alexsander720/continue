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


def test_localconfig_large_library_single_parse_and_fingerprint(tmp_path, monkeypatch):
    import statistics
    _setup_sys_path()
    import steam_local_facts as slf
    uid = tmp_path / '123'
    folder = uid / 'config'
    folder.mkdir(parents=True)
    path = folder / 'localconfig.vdf'
    text = '"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "Apps" { ' + ''.join(
        f'"{i}" {{ "LastPlayed" "{i + 100}" "Playtime" "{i}" "Settings" "' + 'x' * 2520 + '" }'
        for i in range(1, 2001)) + '} } } } }'
    path.write_text(text, encoding='utf-8')
    original = Path.read_text
    def read(p, *a, **kw):
        if p == path:
            reads(p)
        return original(p, *a, **kw)
    reads = mock.Mock()
    monkeypatch.setattr(Path, 'read_text', read)
    with mock.patch.object(slf, '_parse', wraps=slf._parse) as parse:
        times = []
        for aid in (1, 2, 3) * 3:
            start = time.perf_counter()
            assert slf._parse_localconfig_app(uid, tmp_path, str(aid)) == (aid + 100, aid)
            times.append((time.perf_counter() - start) * 1000)
        print(f'VDF 2000: reads={reads.call_count}, cold_ms={times[0]:.3f}, warm_median_ms={statistics.median(times[1:]):.3f}')
        assert reads.call_count == parse.call_count == 1
        st = path.stat()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10000000))
        assert slf._parse_localconfig_app(uid, tmp_path, '1') == (101, 1)
        assert parse.call_count == 2
        path.write_text(text.replace('"Playtime" "1"', '"Playtime" "999"', 1), encoding='utf-8')
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10000000))
        assert slf._parse_localconfig_app(uid, tmp_path, '1') == (101, 999)
        assert parse.call_count == 3


def test_localconfig_atomic_replacement_same_mtime_size(tmp_path, monkeypatch):
    _setup_sys_path()
    import steam_local_facts as slf
    monkeypatch.setattr(slf, '_LOCALCONFIG_CACHE', slf.OrderedDict())
    uid = tmp_path / '123'
    folder = uid / 'config'
    folder.mkdir(parents=True)
    path = folder / 'localconfig.vdf'
    text = '"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "Apps" { "400" { "Playtime" "1" } } } } } }'
    path.write_text(text, encoding='utf-8')

    def replace(value):
        st = path.stat()
        replacement = folder / 'localconfig.next'
        replacement.write_text(text.replace('"Playtime" "1"', f'"Playtime" "{value}"'), encoding='utf-8')
        os.utime(replacement, ns=(st.st_atime_ns, st.st_mtime_ns))
        assert replacement.stat().st_size == st.st_size
        assert replacement.stat().st_mtime_ns == st.st_mtime_ns
        replacement.replace(path)

    assert slf._parse_localconfig_app(uid, tmp_path, '400') == (None, 1)
    replace(9)
    assert slf._parse_localconfig_app(uid, tmp_path, '400') == (None, 9)
    # A replacement during parsing must also fail the post-read consistency check.
    slf._LOCALCONFIG_CACHE.clear()
    original = slf._parse

    def parse(tokens):
        result = original(tokens)
        replace(7)
        return result

    with mock.patch.object(slf, '_parse', side_effect=parse):
        assert slf._parse_localconfig_app(uid, tmp_path, '400') == (None, None)
        assert not slf._LOCALCONFIG_CACHE
    assert slf._parse_localconfig_app(uid, tmp_path, '400') == (None, 7)


def test_localconfig_concurrent_load_and_lru(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    _setup_sys_path()
    import steam_local_facts as slf
    monkeypatch.setattr(slf, '_LOCALCONFIG_CACHE', slf.OrderedDict())
    def account(n):
        uid = tmp_path / str(n)
        (uid / 'config').mkdir(parents=True)
        (uid / 'config/localconfig.vdf').write_text('"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "Apps" { "1" { "Playtime" "7" } } } } } }')
        return uid
    uid = account(1)
    with mock.patch.object(slf, '_parse', wraps=slf._parse) as parse:
        with ThreadPoolExecutor(max_workers=8) as pool:
            values = list(pool.map(lambda _: slf._parse_localconfig_app(uid, tmp_path, '1'), range(24)))
        assert values == [(None, 7)] * 24
        assert parse.call_count == 1
    for n in range(2, 11):
        slf._parse_localconfig_app(account(n), tmp_path, '1')
    assert len(slf._LOCALCONFIG_CACHE) == 8
    assert all(key[0] != os.path.normcase(str((uid / 'config/localconfig.vdf').resolve())) for key in slf._LOCALCONFIG_CACHE)
    assert all(isinstance(value, tuple) for index in slf._LOCALCONFIG_CACHE.values() for value in index.values())
    # Access promotes a retained identity, and path safety still runs on hits.
    third = tmp_path / '3'
    slf._parse_localconfig_app(third, tmp_path, '1')
    slf._parse_localconfig_app(account(11), tmp_path, '1')
    paths = {key[0] for key in slf._LOCALCONFIG_CACHE}
    assert os.path.normcase(str((third / 'config/localconfig.vdf').resolve())) in paths
    assert os.path.normcase(str((tmp_path / '4/config/localconfig.vdf').resolve())) not in paths
    monkeypatch.setattr(slf, '_ancestor_has_symlink', lambda *a: True)
    assert slf._parse_localconfig_app(third, tmp_path, '1') == (None, None)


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

    def test_active_account_selected_from_loginusers_vdf(self):
        """With 2 userdata accounts, _read_app_data picks MostRecent='1' from config/loginusers.vdf."""
        slf = self.slf

        def _make_lc(last_played: int, playtime: int) -> str:
            return (
                '"UserLocalConfigStore" {\n'
                '  "Software" { "Valve" { "Steam" { "apps" {\n'
                '    "391540" {\n'
                f'      "LastPlayed" "{last_played}"\n'
                f'      "Playtime" "{playtime}"\n'
                '    }\n'
                '  } } } }\n'
                '}\n'
            )

        uid_old = 100001
        uid_active = 200002
        sid64_old = 0x0110000100000000 + uid_old
        sid64_active = 0x0110000100000000 + uid_active
        loginusers_vdf = (
            '"users"\n{\n'
            f'  "{sid64_old}"\n  {{\n'
            '    "AccountName" "old_account_secret"\n'
            '    "MostRecent" "0"\n'
            '    "Timestamp" "1650000000"\n'
            '  }\n'
            f'  "{sid64_active}"\n  {{\n'
            '    "AccountName" "active_account_secret"\n'
            '    "MostRecent" "1"\n'
            '    "Timestamp" "1760000000"\n'
            '  }\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            steam_root = Path(tmpdir)
            (steam_root / "config").mkdir(parents=True)
            (steam_root / "config" / "loginusers.vdf").write_text(loginusers_vdf, encoding="utf-8")

            u1 = steam_root / "userdata" / str(uid_old) / "config"
            u2 = steam_root / "userdata" / str(uid_active) / "config"
            u1.mkdir(parents=True)
            u2.mkdir(parents=True)
            (u1 / "localconfig.vdf").write_text(_make_lc(1650000000, 1), encoding="utf-8")
            (u2 / "localconfig.vdf").write_text(_make_lc(1760500000, 912), encoding="utf-8")

            with mock.patch.object(slf, "_steam_userdata_dirs", lambda: [steam_root / "userdata"]):
                facts = slf.get_facts(391540)
            self.assertEqual(facts.get("last_played_ts"), 1760500000)
            self.assertEqual(facts.get("playtime_minutes"), 912)
            dumped = json.dumps(facts)
            self.assertNotIn(str(uid_active), dumped)
            self.assertNotIn(str(sid64_active), dumped)
            self.assertNotIn("active_account_secret", dumped)

            # Even if the inactive account has a higher LastPlayed, the active MostRecent="1" account wins
            (u1 / "localconfig.vdf").write_text(_make_lc(1765000000, 50), encoding="utf-8")
            (u2 / "localconfig.vdf").write_text(_make_lc(1760500000, 912), encoding="utf-8")
            with mock.patch.object(slf, "_steam_userdata_dirs", lambda: [steam_root / "userdata"]):
                facts2 = slf.get_facts(391540)
            self.assertEqual(facts2.get("last_played_ts"), 1760500000)
            self.assertEqual(facts2.get("playtime_minutes"), 912)

    def test_fallback_fails_closed_for_multiple_accounts_without_loginusers(self):
        """Without loginusers.vdf and multiple accounts, get_facts fails closed; a sole account still works."""
        slf = self.slf
        import steam_account

        def _make_lc(last_played: int, playtime: int) -> str:
            return (
                '"UserLocalConfigStore" {\n'
                '  "Software" { "Valve" { "Steam" { "apps" {\n'
                '    "391540" {\n'
                f'      "LastPlayed" "{last_played}"\n'
                f'      "Playtime" "{playtime}"\n'
                '    }\n'
                '  } } } }\n'
                '}\n'
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            steam_root = Path(tmpdir)
            u1 = steam_root / "userdata" / "100001" / "config"
            u2 = steam_root / "userdata" / "200002" / "config"
            u1.mkdir(parents=True)
            u2.mkdir(parents=True)
            (u1 / "localconfig.vdf").write_text(_make_lc(1650000000, 1), encoding="utf-8")
            (u2 / "localconfig.vdf").write_text(_make_lc(1760500000, 912), encoding="utf-8")

            with mock.patch.object(slf, "_steam_userdata_dirs", lambda: [steam_root / "userdata"]), \
                    mock.patch.object(steam_account, "_running_account", lambda: 0):
                self.assertEqual(slf.get_facts(391540), {})

        with tempfile.TemporaryDirectory() as tmpdir:
            steam_root = Path(tmpdir)
            u1 = steam_root / "userdata" / "200002" / "config"
            u1.mkdir(parents=True)
            (u1 / "localconfig.vdf").write_text(_make_lc(1760500000, 912), encoding="utf-8")
            with mock.patch.object(slf, "_steam_userdata_dirs", lambda: [steam_root / "userdata"]), \
                    mock.patch.object(steam_account, "_running_account", lambda: 0):
                facts = slf.get_facts(391540)
            self.assertEqual(facts.get("last_played_ts"), 1760500000)
            self.assertEqual(facts.get("playtime_minutes"), 912)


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


_COMMON_PATCH_ATTRS = (
    "steam_roots", "steam_libraries", "documents_dirs",
    "game_dirs", "steam_userdata", "proton_user", "windows_users", "deck_home",
)


def _save_common_attrs():
    from ddsaves import _common
    return {attr: getattr(_common, attr) for attr in _COMMON_PATCH_ATTRS if hasattr(_common, attr)}


def _restore_common_attrs(saved):
    from ddsaves import _common
    for attr, val in saved.items():
        setattr(_common, attr, val)


class GetCardIntegrationTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        self._saved_common = _save_common_attrs()
        self._tmp = tempfile.TemporaryDirectory(prefix="gc-test-")
        self._loop = asyncio.new_event_loop()

    def tearDown(self):
        self._loop.close()
        self._tmp.cleanup()
        _restore_common_attrs(self._saved_common)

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

    def test_set_resume_note_entry_clear_returns_empty_dict_and_error_on_write_failure(self):
        plugin = _make_plugin(self._tmp.name)
        self._run(plugin._main())
        saved = self._run(asyncio.wait_for(plugin.set_resume_note(367520, "boss tip", "LB parry"), 5))
        self.assertIsInstance(saved, dict)
        self.assertEqual(saved["note"], "boss tip")
        self.assertEqual(saved["controls"], "LB parry")
        cleared = self._run(asyncio.wait_for(plugin.set_resume_note(367520, "", ""), 5))
        self.assertEqual(cleared, {"note": "", "controls": "", "updated_at": None})
        self.assertEqual(
            self._run(asyncio.wait_for(plugin.get_resume_entry(367520), 5)),
            {"note": "", "controls": "", "updated_at": None},
        )
        # Simulated PermissionError on write must return {"error": "write_failed"} so NoteEditor preserves draft
        orig_set_entry = plugin._resume_notes.set_entry
        def _boom(*a, **kw):
            raise PermissionError("locked")
        plugin._resume_notes.set_entry = _boom
        try:
            err = self._run(asyncio.wait_for(plugin.set_resume_note(367520, "keep draft", "RB"), 5))
            self.assertIsInstance(err, dict)
            self.assertEqual(err.get("error"), "write_failed")
        finally:
            plugin._resume_notes.set_entry = orig_set_entry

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
        self._saved_common = _save_common_attrs()
        self._loop = asyncio.new_event_loop()

    def tearDown(self):
        self._loop.close()
        _restore_common_attrs(self._saved_common)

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

    def test_r19_custom_steam_root_propagates_to_facts_screenshot_and_tester_report(self):
        """Regression (VERIFY-R18 #4): Plugin._steam_root() feeds steam_local_facts, screenshot preview, and tester_report."""
        import steam_local_facts as slf
        import tester_report

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            custom_steam = root / "CustomSteam"
            cfg_dir = custom_steam / "userdata" / "55555" / "config"
            cfg_dir.mkdir(parents=True)
            fake_ts = int(time.time()) - 3600
            (cfg_dir / "localconfig.vdf").write_text(
                f'"UserLocalConfigStore" {{ "Software" {{ "Valve" {{ "Steam" {{ "apps" {{ "367520" {{ "LastPlayed" "{fake_ts}" "Playtime" "185" }} }} }} }} }} }}',
                encoding="utf-8",
            )
            shots_dir = custom_steam / "userdata" / "55555" / "760" / "remote" / "367520" / "screenshots"
            shots_dir.mkdir(parents=True)
            (shots_dir / "shot01.png").write_bytes(b"\x89PNG\r\n\x1a\ncustomsteamshot")
            (custom_steam / "steamapps").mkdir(parents=True)
            (custom_steam / "steamapps" / "appmanifest_367520.acf").write_text(
                '"AppState" { "appid" "367520" "name" "Hollow Knight" }',
                encoding="utf-8",
            )

            plugin = _make_plugin(tmpdir)
            plugin._steam_root = lambda: str(custom_steam)
            self._run(plugin._main())

            # Zero default OS Steam roots — ONLY custom _steam_root() exists
            from ddsaves import _common as _dds_common
            with mock.patch.object(slf, "_steam_userdata_dirs", lambda extra_userdata=None: list(extra_userdata or [])), \
                 mock.patch.object(_dds_common, "steam_libraries", return_value=[]):
                ufacts = self._run(asyncio.wait_for(plugin.get_universal_facts(367520), 5))
                self.assertEqual(ufacts.get("last_played_ts"), fake_ts)
                self.assertEqual(ufacts.get("playtime_minutes"), 185)
                self.assertTrue(ufacts.get("has_screenshot"))

                shot = self._run(asyncio.wait_for(plugin.get_universal_screenshot(367520), 5))
                self.assertTrue(shot.get("ok"), f"Screenshot not found on custom --steam: {shot}")
                self.assertEqual(shot.get("mime"), "image/png")

                fake_decky = types.SimpleNamespace(DECKY_VERSION="0.0-test", logger=types.SimpleNamespace(handlers=[]))
                report = tester_report.collect(plugin, {}, fake_decky, root / "runtime")
                game_appids = [g.get("appid") for g in report.get("games", [])]
                self.assertIn(367520, game_appids, f"tester_report missed game on custom --steam: {report.get('games')}")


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


# ─── Offline Steam Binary VDF Achievements Tests ─────────────────────────────

def _pack_bvdf(obj: dict) -> bytes:
    """Serialize a nested dict into Valve Binary KeyValues v1 bytes for synthetic testing."""
    import struct as _st

    parts = []
    for key, val in obj.items():
        kb = str(key).encode("utf-8") + b"\x00"
        if isinstance(val, dict):
            parts.append(b"\x00" + kb + _pack_bvdf(val))
        elif isinstance(val, str):
            parts.append(b"\x01" + kb + val.encode("utf-8") + b"\x00")
        elif isinstance(val, int):
            parts.append(b"\x02" + kb + _st.pack("<I", val & 0xFFFFFFFF))
        elif isinstance(val, float):
            parts.append(b"\x03" + kb + _st.pack("<f", val))
        else:
            raise TypeError(type(val))
    parts.append(b"\x08")
    return b"".join(parts)


class LocalAchievementsTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        import steam_local_facts as slf
        self.slf = slf

    def _build_fixture(self, root: Path, appid: int = 1030300, uid: int = 987654321):
        stats_dir = root / "appcache" / "stats"
        stats_dir.mkdir(parents=True, exist_ok=True)
        (root / "userdata" / str(uid)).mkdir(parents=True, exist_ok=True)
        schema = {
            str(appid): {
                "stats": {
                    "1": {
                        "bits": {
                            "0": {
                                "display": {
                                    "name": {
                                        "english": "First Boss",
                                        "russian": "Первый босс",
                                        "ukrainian": "Перший бос",
                                        "german": "Erster Boss",
                                        "spanish": "Primer jefe",
                                        "brazilian": "Primeiro chefe",
                                        "schinese": "首个首领",
                                    }
                                }
                            },
                            "1": {
                                "display": {
                                    "name": {
                                        "english": "Lace Defeated",
                                        "russian": "Лейс побеждена",
                                        "german": "Lace besiegt",
                                        "spanish": "Lace derrotada",
                                        "brazilian": "Lace derrotada",
                                        "schinese": "击败蕾丝",
                                    }
                                }
                            },
                            "2": {
                                "display": {
                                    "name": {"english": "Secret Ending"}
                                }
                            },
                        }
                    }
                }
            }
        }
        user = {
            "cache": {
                "crc": 123456,
                "1": {
                    "data": 0b11,  # bits 0 and 1 unlocked; bit 2 locked
                    "AchievementTimes": {
                        "0": 1700001000,
                        "1": 1700009000,
                        "2": 1700099999,  # stale timestamp on locked bit must be ignored
                    },
                },
            }
        }
        (stats_dir / f"UserGameStatsSchema_{appid}.bin").write_bytes(_pack_bvdf(schema))
        (stats_dir / f"UserGameStats_{uid}_{appid}.bin").write_bytes(_pack_bvdf(user))
        return root / "userdata"

    def test_bvdf_roundtrip_and_bounds(self):
        raw = _pack_bvdf({"a": {"b": "hello", "n": 42, "f": 1.5}})
        parsed = self.slf._parse_bvdf(raw)
        self.assertEqual(parsed["a"]["b"], "hello")
        self.assertEqual(parsed["a"]["n"], 42)
        self.assertAlmostEqual(parsed["a"]["f"], 1.5, places=4)
        # Truncated / unknown tag / depth / node-cap fail closed
        with self.assertRaises(ValueError):
            self.slf._parse_bvdf(b"\x01key\x00unterminated")
        with self.assertRaises(ValueError):
            self.slf._parse_bvdf(b"\x7fbad\x00")
        with self.assertRaises(ValueError):
            self.slf._parse_bvdf(_pack_bvdf({"a": {"b": {"c": 1}}}), max_depth=1)
        with self.assertRaises(ValueError):
            self.slf._parse_bvdf(raw, max_nodes=2)

    def test_achievements_decoded_7_langs_and_uk_fallback_to_en(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ud = self._build_fixture(Path(tmpdir))
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                # Bit 1 (ts=1700009000) is latest; bit 2 is locked so ignored
                for code, expected in (
                    ("en", "Lace Defeated"),
                    ("ru", "Лейс побеждена"),
                    ("uk", "Lace Defeated"),  # bit 1 has no Ukrainian -> falls back to EN, never RU!
                    ("de", "Lace besiegt"),
                    ("es", "Lace derrotada"),
                    ("pt-br", "Lace derrotada"),
                    ("zh-cn", "击败蕾丝"),
                ):
                    facts = self.slf.get_facts(1030300, language=code)
                    self.assertEqual(facts.get("achievements_unlocked"), 2)
                    self.assertEqual(facts.get("achievements_total"), 3)
                    self.assertEqual(facts.get("last_achievement_name"), expected, f"lang={code}")
                    self.assertEqual(facts.get("last_achievement_ts"), 1700009000)

    def test_empty_stub_zero_unlocked_omitted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ud = self._build_fixture(root, appid=1030300, uid=111)
            # Overwrite user stats with empty 0-unlocked stub
            stub = _pack_bvdf({"cache": {"crc": 0, "Pending": 0}})
            (root / "appcache/stats/UserGameStats_111_1030300.bin").write_bytes(stub)
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts = self.slf.get_facts(1030300)
            self.assertNotIn("achievements_unlocked", facts)
            self.assertNotIn("last_achievement_name", facts)

    def test_privacy_no_accountid_or_path_in_facts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ud = self._build_fixture(Path(tmpdir), appid=1030300, uid=778697619)
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts = self.slf.get_facts(1030300, language="en")
            blob = json.dumps(facts)
            self.assertNotIn("778697619", blob)
            self.assertNotIn(Path(tmpdir).name, blob)

    def test_oversized_and_control_char_sanitization(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ud = self._build_fixture(root, appid=4242, uid=555)
            # Control chars + >160 chars in title are stripped/capped
            long_name = "Boss\x07\x0b\n " + ("A" * 220)
            schema = {"4242": {"stats": {"1": {"bits": {"0": {"display": {"name": {"english": long_name}}}}}}}}
            user = {"cache": {"1": {"data": 1, "AchievementTimes": {"0": 1700000100}}}}
            (root / "appcache/stats/UserGameStatsSchema_4242.bin").write_bytes(_pack_bvdf(schema))
            (root / "appcache/stats/UserGameStats_555_4242.bin").write_bytes(_pack_bvdf(user))
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts = self.slf.get_facts(4242, language="en")
            nm = facts.get("last_achievement_name", "")
            self.assertEqual(len(nm), 160)
            self.assertNotIn("\x07", nm)
            self.assertNotIn("\n", nm)
            self.assertEqual(self.slf._pick_ach_name("Hi\x00\x01There", "en"), "HiThere")
            # Oversized schema rejected cleanly
            orig_max = self.slf._MAX_STATS_SCHEMA_BYTES
            self.slf._MAX_STATS_SCHEMA_BYTES = 8
            try:
                with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                    facts2 = self.slf.get_facts(4242, language="en")
                self.assertNotIn("achievements_unlocked", facts2)
            finally:
                self.slf._MAX_STATS_SCHEMA_BYTES = orig_max

    def test_card_layout_hides_universal_achievements_when_disabled(self):
        import card_layout
        with tempfile.TemporaryDirectory() as tmpdir:
            card_layout.set_game_layout(tmpdir, 1030300, {"sections": {"achievements": False}})
            card = {
                "appid": 1030300,
                "facts": [],
                "universal": {
                    "last_played_text": "today",
                    "achievements_unlocked": 5,
                    "achievements_total": 40,
                    "last_achievement_name": "Lace Defeated",
                    "last_achievement_ts": 1700009000,
                    "last_achievement_text": "today",
                },
            }
            out = card_layout.apply_card_layout(card, 1030300, tmpdir, {})
            self.assertIsNone(out["universal"]["achievements_unlocked"])
            self.assertIsNone(out["universal"]["last_achievement_name"])
            self.assertEqual(out["universal"]["last_played_text"], "today")


class GameRecordingFactsTests(unittest.TestCase):
    def setUp(self):
        _setup_sys_path()
        import steam_local_facts as slf
        self.slf = slf

    def test_clip_thumbnail_fallback_and_screenshot_priority(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ud = root / "userdata"
            clip_dir = ud / "987654321" / "gamerecordings" / "clips" / "clip_1778820_20260513_175414"
            clip_dir.mkdir(parents=True)
            (clip_dir / "thumbnail.jpg").write_bytes(b"\xff\xd8\xff\xe0clipjpg")
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts = self.slf.get_facts(1778820)
                preview = self.slf.read_latest_screenshot_preview(1778820)
            self.assertTrue(facts.get("has_screenshot"))
            self.assertEqual(facts.get("screenshot_source"), "clip")
            self.assertEqual(facts.get("recording_clips_count"), 1)
            self.assertTrue(preview.get("ok"))
            self.assertEqual(preview.get("source"), "clip")
            self.assertEqual(preview.get("mime"), "image/jpeg")
            self.assertNotIn("987654321", json.dumps(preview))

            # Once an F12 screenshot exists, screenshot takes precedence over clip thumbnail
            shots_dir = ud / "987654321" / "760" / "remote" / "1778820" / "screenshots"
            shots_dir.mkdir(parents=True)
            (shots_dir / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\nshotpng")
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts2 = self.slf.get_facts(1778820)
                preview2 = self.slf.read_latest_screenshot_preview(1778820)
            self.assertEqual(facts2.get("screenshot_source"), "screenshot")
            self.assertTrue(preview2.get("ok"))
            self.assertEqual(preview2.get("source"), "screenshot")
            self.assertEqual(preview2.get("mime"), "image/png")

    def test_timeline_markers_duration_and_appid_prefix_isolation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ud = root / "userdata"
            tl_dir = ud / "123456" / "gamerecordings" / "timelines"
            tl_dir.mkdir(parents=True)
            # Newer recording with 0 markers (20 min)
            (tl_dir / "timeline_177882020261130_233705.json").write_text(json.dumps({
                "daterecorded": "1796000000",
                "starttime": "0",
                "endtime": "1200000",
            }), encoding="utf-8")
            # Earlier recording with 3 markers including a titled ISteamTimeline event
            (tl_dir / "timeline_177882020260513_144453.json").write_text(json.dumps({
                "daterecorded": "1778683493",
                "starttime": "0",
                "endtime": "5400000",
                "entries": [
                    {"id": "1", "time": "100000", "type": "usermarker", "icon": "steam_marker"},
                    {"id": "2", "time": "250000", "type": "event", "title": "Rank\x07 Up\n: Raijin"},
                    {"id": "3", "time": "200000", "type": "event", "title": "Older Event"},
                ],
            }), encoding="utf-8")

            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts = self.slf.get_facts(1778820)
                # Prefix collision check: appid 177 must NOT match 1778820 timelines
                other = self.slf.get_facts(177)

            self.assertEqual(facts.get("last_recording_ts"), 1796000000)
            self.assertEqual(facts.get("last_recording_duration_min"), 20)
            self.assertEqual(facts.get("recording_markers_count"), 3)
            self.assertEqual(facts.get("last_recording_marker"), "Rank Up: Raijin")
            self.assertNotIn("123456", json.dumps(facts))
            self.assertNotIn(root.name, json.dumps(facts))
            self.assertNotIn("last_recording_ts", other)
            self.assertNotIn("recording_markers_count", other)

    def test_oversized_and_invalid_recording_files_ignored(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ud = root / "userdata"
            tl_dir = ud / "42" / "gamerecordings" / "timelines"
            tl_dir.mkdir(parents=True)
            (tl_dir / "timeline_200112020260803_202026.json").write_text("{not valid json", encoding="utf-8")
            clip_dir = ud / "42" / "gamerecordings" / "clips" / "clip_2001120_20260803_203050"
            clip_dir.mkdir(parents=True)
            (clip_dir / "thumbnail.jpg").write_bytes(b"NOT_A_JPEG_HEADER")
            with mock.patch.object(self.slf, "_steam_userdata_dirs", lambda: [ud]):
                facts = self.slf.get_facts(2001120)
                preview = self.slf.read_latest_screenshot_preview(2001120)
            self.assertNotIn("last_recording_ts", facts)
            self.assertEqual(facts.get("recording_clips_count"), 1)
            self.assertFalse(preview.get("ok"))
            self.assertEqual(preview.get("error"), "invalid_magic")

    def test_card_layout_clears_clip_source_when_screenshot_hidden(self):
        import card_layout
        with tempfile.TemporaryDirectory() as tmpdir:
            card_layout.set_game_layout(tmpdir, 1778820, {"sections": {"screenshot": False}})
            card = {
                "appid": 1778820,
                "facts": [],
                "universal": {
                    "has_screenshot": True,
                    "screenshot_source": "clip",
                    "screenshot_data_url": "data:image/jpeg;base64,/9j/",
                    "screenshot_mtime": 1778683493,
                },
            }
            out = card_layout.apply_card_layout(card, 1778820, tmpdir, {})
            self.assertIsNone(out["universal"]["screenshot_source"])
            self.assertIsNone(out["universal"]["screenshot_data_url"])


if __name__ == "__main__":
    unittest.main()
