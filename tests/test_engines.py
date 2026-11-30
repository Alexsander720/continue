"""Synthetic fixtures only; no installed game, network, or third-party packages."""
import base64
import builtins
import os
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin" / "py_modules"))
from ddsaves import _engines as e


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def file(self, data, name="save"):
        p = self.root / name
        p.write_bytes(data)
        return p


class BoundedTests(Fixtures):
    def test_exact_cap_and_empty(self):
        self.assertEqual(e.bounded_read_bytes(self.file(b"abc"), max_bytes=3), b"abc")
        self.assertEqual(e.bounded_read_bytes(self.file(b""), max_bytes=1), b"")

    def test_oversize_missing_directory(self):
        with self.assertRaises(e.SizeLimitError):
            e.bounded_read_bytes(self.file(b"abcd"), max_bytes=3)
        with self.assertRaises(FileNotFoundError):
            e.bounded_read_bytes(self.root / "absent")
        with self.assertRaises(e.UnsafePathError):
            e.bounded_read_bytes(self.root)

    def test_invalid_caps(self):
        for cap in [0, -1, True, 1.5, e.HARD_MAX_BYTES + 1]:
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                e.bounded_read_bytes(self.root / "absent", max_bytes=cap)

    def test_text_encodings(self):
        for encoding in ["utf-8-sig", "utf-16", "utf-16-be", "utf-32"]:
            data = "Привіт".encode(encoding)
            if encoding == "utf-16-be":
                data = b"\xfe\xff" + data
            self.assertEqual(e.bounded_read_text(self.file(data)), "Привіт")
        p = self.file("Привет".encode("cp1251"))
        self.assertEqual(e.bounded_read_text(p, encodings=("utf-8", "cp1251")), "Привет")
        with self.assertRaises(e.SaveFormatError):
            e.bounded_read_text(self.file(b"\xff"))

    def test_parent_traversal_and_mock_reparse_point(self):
        from types import SimpleNamespace
        p = self.file(b"abc")
        with self.assertRaises(e.UnsafePathError):
            e.bounded_read_bytes(self.root / "anything" / ".." / "save")
        with patch.object(e.Path, "lstat", return_value=SimpleNamespace(st_mode=0o100644, st_file_attributes=0x400)):
            with self.assertRaises(e.UnsafePathError):
                e.bounded_read_bytes(p)

    def test_file_and_parent_symlinks(self):
        target = self.file(b"hello")
        link = self.root / "link"
        try:
            link.symlink_to(target)
        except OSError as exc:
            self.skipTest("symlink creation unavailable: " + type(exc).__name__)
        with self.assertRaises(e.UnsafePathError):
            e.bounded_read_bytes(link)
        directory = self.root / "alias"
        directory.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(e.UnsafePathError):
            e.bounded_read_bytes(directory / "save")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO only")
    def test_fifo_rejected_without_blocking(self):
        fifo = self.root / "pipe"
        os.mkfifo(fifo)
        with self.assertRaises(e.UnsafePathError):
            e.bounded_read_bytes(fifo)

    def test_growth_bound_even_after_stat(self):
        p = self.file(b"abc")
        original = e._open_regular
        from contextlib import contextmanager

        @contextmanager
        def growing(path):
            with original(path) as fd:
                p.write_bytes(b"abcdef")
                yield fd

        with patch.object(e, "_open_regular", growing):
            with self.assertRaises(e.SizeLimitError):
                e.bounded_read_bytes(p, max_bytes=3)


class TextParserTests(unittest.TestCase):
    def test_ini_duplicates_case_literal_percent_comments(self):
        text = '\ufeff; comment\nGlobal=1\n[Save]\nName="Fran"\nPct=100%\n[Save]\nName="Bow"\n+Items=A\n+Items=B\nPath=a=b;literal\n# end\n'
        data = e.parse_ini_kv(text)
        self.assertEqual(data[""], {"Global": "1"})
        self.assertEqual(data["Save"]["Name"], "Bow")
        self.assertEqual(data["Save"]["Pct"], "100%")
        self.assertEqual(data["Save"]["+Items"], "B")
        self.assertEqual(data["Save"]["Path"], "a=b;literal")
        self.assertNotIn("name", data["Save"])

    def test_ini_unreal_keys_and_quoted_semicolon(self):
        d = e.parse_ini_kv('[Engine.Game]\n+Maps="A;B"\n!Maps=ClearArray\n-Maps=C')
        self.assertEqual(d["Engine.Game"], {"+Maps": "A;B", "!Maps": "ClearArray", "-Maps": "C"})

    def test_ini_malformed_bounds_and_controls(self):
        for text in ["[bad", "=value", "bareword", "[s]\nx=\x00", '[s]\nx="unclosed', "[s]junk"]:
            with self.subTest(text=text), self.assertRaises(e.SaveFormatError):
                e.parse_ini_kv(text)
        with self.assertRaises(e.SizeLimitError):
            e.parse_ini_kv("x=" + "a" * 10, max_bytes=5)
        with self.assertRaises(e.SizeLimitError):
            e.parse_ini_kv("x=1\ny=2", max_entries=1)

    def test_json_bom_and_null_padding(self):
        for data in [b'\xef\xbb\xbf{"level":2}\x00\x00\n', '\ufeff{"level":2}\x00\r\n', '{"level":2}'.encode("utf-16")]:
            self.assertEqual(e.parse_json_safe(data), {"level": 2})
        self.assertEqual(e.parse_json_safe(b"[0,false,null]"), [0, False, None])

    def test_json_bad_duplicate_nonfinite_depth_and_bounds(self):
        for data in [b"", b"{", b'{"x":1}junk', b'{"x":1}\x00junk', b'{"x":NaN}', b'{"x":1e999}', b'{"x":1,"x":2}', b"\xff"]:
            with self.subTest(data=data), self.assertRaises(e.SaveFormatError):
                e.parse_json_safe(data)
        with self.assertRaises(e.SizeLimitError):
            e.parse_json_safe('"' + "a" * 10 + '"', max_bytes=4)
        with self.assertRaises(e.SaveFormatError):
            e.parse_json_safe("[" * 100 + "0" + "]" * 100)
        with self.assertRaises(e.SizeLimitError):
            e.parse_json_safe("[1,2,3]", max_nodes=2)
        self.assertEqual(e.parse_json_safe('{"brackets":"[[["}'), {"brackets": "[[["})


class PrefsTests(Fixtures):
    XML = b'''<?xml version="1.0"?><unity_prefs><pref name="level" type="int">4</pref><pref name="volume" type="float">0.5</pref><pref name="name" type="string">A &amp; B</pref><pref name="word" type="string" encoding="base64">0J/RgNC40LLRltGC</pref></unity_prefs>'''

    def test_unity_playerprefs(self):
        self.assertEqual(e.read_playerprefs_xml(self.file(self.XML)), {"level": 4, "volume": .5, "name": "A & B", "word": "Привіт"})

    def test_missing_xml_etree_uses_expat(self):
        original = builtins.__import__

        def missing(name, *a, **kw):
            if name == "xml.etree" or name.startswith("xml.etree."):
                raise ModuleNotFoundError("synthetic missing etree")
            return original(name, *a, **kw)

        with patch("builtins.__import__", side_effect=missing):
            self.assertEqual(e.read_playerprefs_xml(self.file(self.XML))["level"], 4)

    def test_missing_all_xml_still_works(self):
        original = builtins.__import__

        def missing(name, *a, **kw):
            if name == "xml" or name.startswith("xml."):
                raise ModuleNotFoundError("synthetic missing xml package")
            return original(name, *a, **kw)

        with patch("builtins.__import__", side_effect=missing):
            self.assertEqual(e.read_playerprefs_xml(self.file(self.XML))["name"], "A & B")

    def test_missing_pyexpat_is_quiet_and_explicit(self):
        original = builtins.__import__
        def missing(name, *a, **kw):
            if name == "pyexpat":
                raise ModuleNotFoundError("synthetic missing expat")
            return original(name, *a, **kw)
        with patch("builtins.__import__", side_effect=missing):
            with self.assertRaises(e.ParserUnavailableError):
                e.read_playerprefs_xml(self.file(self.XML))

    def test_base64_policy_and_utf16_xml(self):
        raw = '<unity_prefs><pref name="x" type="string">aGVsbG8=</pref></unity_prefs>'
        self.assertEqual(e.read_playerprefs_xml(self.file(raw.encode("utf-16"))), {"x": "aGVsbG8="})
        self.assertEqual(e.read_playerprefs_xml(self.file(raw.encode()), string_encoding="base64"), {"x": "hello"})
        with self.assertRaises(ValueError):
            e.read_playerprefs_xml(self.file(raw.encode()), string_encoding="guess")

    def test_prefs_corrupt_unsafe_types_bounds(self):
        bad = [b"<unity_prefs>", b'<unity_prefs><pref name="x" type="int">bad</pref></unity_prefs>', b'<unity_prefs><pref name="x" type="float">nan</pref></unity_prefs>', b'<unity_prefs><pref name="x" type="object">a</pref></unity_prefs>', b'<unity_prefs><pref name="x" type="string" encoding="base64">!!</pref></unity_prefs>', b'<unity_prefs><pref name="x" type="int">1</pref><pref name="x" type="int">2</pref></unity_prefs>', b'<!DOCTYPE unity_prefs [<!ENTITY e SYSTEM "file:///absent">]><unity_prefs/>', b'<wrong/>', b'<unity_prefs><other/></unity_prefs>', b'<unity_prefs>junk</unity_prefs>', b'<unity_prefs><pref type="string">x</pref></unity_prefs>']
        for raw in bad:
            with self.subTest(raw=raw), self.assertRaises(e.SaveFormatError):
                e.read_playerprefs_xml(self.file(raw))
        with self.assertRaises(e.SizeLimitError):
            e.read_playerprefs_xml(self.file(self.XML), max_bytes=8)
        with self.assertRaises(e.SizeLimitError):
            e.read_playerprefs_xml(self.file(self.XML), max_entries=1)


class SQLiteTests(Fixtures):
    def db(self, name="save #%.db"):
        p = self.root / name
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE progress (day INTEGER)")
        c.execute("INSERT INTO progress VALUES (7)")
        c.commit()
        c.close()
        return p

    def test_uri_readonly_and_no_sidecars(self):
        p = self.db()
        before = p.read_bytes()
        names = set(self.root.iterdir())
        connect = sqlite3.connect
        with patch.object(e.sqlite3, "connect", wraps=connect) as call:
            with e.open_sqlite_ro(p) as c:
                self.assertEqual(c.execute("SELECT day FROM progress").fetchone(), (7,))
                for sql in ["INSERT INTO progress VALUES (9)", "CREATE TABLE bad(x)", "PRAGMA query_only=OFF", "ATTACH DATABASE ':memory:' AS extra", "VACUUM"]:
                    with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                        c.execute(sql)
            uri = call.call_args_list[0].args[0]
            self.assertTrue(uri.endswith("?mode=ro&immutable=1"))
            self.assertTrue(call.call_args_list[0].kwargs["uri"])
        self.assertEqual(p.read_bytes(), before)
        self.assertEqual(set(self.root.iterdir()), names)
        with self.assertRaises(sqlite3.ProgrammingError):
            c.execute("SELECT 1")

    def test_exclusive_lock_and_readonly_file(self):
        p = self.db()
        writer = sqlite3.connect(p)
        self.addCleanup(writer.close)
        writer.execute("BEGIN EXCLUSIVE")
        with e.open_sqlite_ro(p) as c:
            self.assertEqual(c.execute("SELECT day FROM progress").fetchone(), (7,))
        writer.rollback()
        p.chmod(0o444)
        self.addCleanup(p.chmod, 0o666)
        with e.open_sqlite_ro(p) as c:
            self.assertEqual(c.execute("SELECT day FROM progress").fetchone(), (7,))

    def test_locked_fallback_snapshot_cleanup_and_uri(self):
        p = self.db()
        connect = sqlite3.connect
        calls = []

        def locked(database, **kw):
            calls.append(database)
            if len(calls) == 1:
                raise sqlite3.OperationalError("database is locked")
            return connect(database, **kw)

        with patch.object(e.sqlite3, "connect", side_effect=locked):
            with e.open_sqlite_ro(p) as c:
                self.assertEqual(c.execute("SELECT day FROM progress").fetchone(), (7,))
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(uri.endswith("?mode=ro&immutable=1") for uri in calls))
        self.assertNotEqual(calls[0], calls[1])
        from urllib.parse import urlsplit, unquote
        snapshot = Path(unquote(urlsplit(calls[1]).path).lstrip("/") if os.name == "nt" else unquote(urlsplit(calls[1]).path))
        self.assertFalse(snapshot.exists())

    def test_corrupt_missing_oversized_and_wal_rejected(self):
        with self.assertRaises(e.SaveFormatError):
            with e.open_sqlite_ro(self.file(b"not sqlite")):
                self.fail("corrupt DB accepted")
        with self.assertRaises(sqlite3.DatabaseError):
            with e.open_sqlite_ro(self.file(b"SQLite format 3\0" + b"invalid-page" * 40)):
                self.fail("corrupt SQLite page accepted")
        with self.assertRaises(FileNotFoundError):
            with e.open_sqlite_ro(self.root / "missing.db"):
                self.fail("missing DB accepted")
        p = self.db()
        with self.assertRaises(e.SizeLimitError):
            with e.open_sqlite_ro(p, max_bytes=10):
                self.fail("oversized DB accepted")
        self.file(b"uncheckpointed", p.name + "-wal")
        with self.assertRaises(e.SaveFormatError):
            with e.open_sqlite_ro(p):
                self.fail("WAL DB accepted as complete")

    def test_nonlock_error_no_fallback(self):
        p = self.db()
        with patch.object(e.sqlite3, "connect", side_effect=sqlite3.OperationalError("bad database")) as call:
            with self.assertRaises(sqlite3.OperationalError):
                with e.open_sqlite_ro(p):
                    pass
            self.assertEqual(call.call_count, 1)

    def test_exception_cleanup_and_source_stays_identical(self):
        p = self.db()
        before = p.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            with e.open_sqlite_ro(p) as c:
                raise RuntimeError("synthetic")
        self.assertEqual(p.read_bytes(), before)
        with self.assertRaises(sqlite3.ProgrammingError):
            c.execute("SELECT 1")

    def test_shm_and_journal_are_rejected(self):
        for suffix in ["-shm", "-journal"]:
            p = self.db("save" + suffix + ".db")
            self.file(b"", p.name + suffix)
            with self.assertRaises(e.SaveFormatError):
                with e.open_sqlite_ro(p):
                    self.fail("sidecar accepted")

    def test_real_wal_writer_rejected_without_source_mutation(self):
        p = self.db("wal.db")
        writer = sqlite3.connect(p)
        try:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("INSERT INTO progress VALUES (8)")
            writer.commit()
            files = {q.name:q.read_bytes() for q in self.root.iterdir()}
            with self.assertRaises(e.SaveFormatError):
                with e.open_sqlite_ro(p):
                    self.fail("uncheckpointed WAL accepted")
            self.assertEqual({q.name:q.read_bytes() for q in self.root.iterdir()}, files)
        finally:
            writer.close()

    def test_query_budget(self):
        with e.open_sqlite_ro(self.db(), max_steps=1000) as c:
            with self.assertRaises(sqlite3.OperationalError):
                c.execute("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT sum(x) FROM n").fetchone()


def fstr(value):
    raw = value.encode() + b"\0"
    return struct.pack("<i", len(raw)) + raw


def gvas_fixture():
    return b"GVAS" + struct.pack("<iiHHHI", 2, 522, 4, 27, 2, 0) + fstr("") + struct.pack("<ii", 0, 0) + fstr("SaveGame") + fstr("None")


def nrbf_fixture(value="hello"):
    raw = value.encode()
    return b"\0" + struct.pack("<iiii", 1, -1, 1, 0) + b"\x06" + struct.pack("<i", 1) + bytes([len(raw)]) + raw + b"\x0b"


class BridgeTests(Fixtures):
    def test_gvas_and_nrbf_injected_bridges(self):
        calls = []
        def decoder(raw):
            calls.append(raw)
            return {"ok": True}
        self.assertEqual(e.read_gvas(self.file(gvas_fixture()), decoder=decoder), {"ok": True})
        self.assertTrue(calls[0].startswith(b"GVAS"))
        data = b"Binary" + base64.b64encode(nrbf_fixture())
        self.assertEqual(e.read_nrbf(self.file(data), decoder=decoder), {"ok": True})
        self.assertEqual(calls[1], data)

    def test_bridges_real_modules_if_provided(self):
        module_dir = os.environ.get("ENGINE_BRIDGE_DIR")
        if not module_dir:
            self.skipTest("optional existing parser integration: set ENGINE_BRIDGE_DIR")
        import importlib.util
        def load(name):
            spec = importlib.util.spec_from_file_location("bridge_" + name, Path(module_dir) / (name + ".py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        self.assertEqual(e.read_gvas(self.file(gvas_fixture()), decoder=load("gvas").read)["class"], "SaveGame")
        ac = b"Binary" + base64.b64encode(nrbf_fixture("Привіт"))
        self.assertEqual(e.read_nrbf(self.file(ac), decoder=load("_nrbf").decode), "Привіт")
        pair = ac + b"||" + base64.b64encode(nrbf_fixture("scene"))
        self.assertEqual(e.read_nrbf(self.file(pair), decoder=load("_nrbf").decode), ("Привіт", "scene"))
        with self.assertRaises(e.SaveFormatError):
            e.read_gvas(self.file(b"GVAS"), decoder=load("gvas").read)
        with self.assertRaises(e.SaveFormatError):
            e.read_nrbf(self.file(b"Binary" + base64.b64encode(b"\0" * 17)), decoder=load("_nrbf").decode)

    def test_ac_two_streams_must_both_validate(self):
        a = base64.b64encode(nrbf_fixture("save"))
        b = base64.b64encode(nrbf_fixture("scene"))
        calls = []
        def decoder(data):
            calls.append(data)
            return len(calls)
        self.assertEqual(e.read_nrbf(self.file(b"Binary" + a + b"||" + b), decoder=decoder), (1, 2))
        self.assertEqual(calls, [b"Binary" + a, b"Binary" + b])
        with self.assertRaises(e.SaveFormatError):
            e.read_nrbf(self.file(b"Binary" + a + b"||!!!"), decoder=decoder)

    def test_corrupt_header_encoding_size_and_decoder_error(self):
        for data in [b"bad", b"Binary!!!", b"Binary", b"Binary" + base64.b64encode(b"bad"), b"BinaryAA==||", b"BinaryAA==||AA==||AA=="]:
            with self.subTest(data=data), self.assertRaises(e.SaveFormatError):
                e.read_nrbf(self.file(data), decoder=lambda _: None)
        with self.assertRaises(e.SaveFormatError):
            e.read_gvas(self.file(b"bad"), decoder=lambda _: None)
        with self.assertRaises(e.SizeLimitError):
            e.read_gvas(self.file(b"GVAS123"), max_bytes=4, decoder=lambda _: None)
        def bad(_):
            raise IndexError("corrupt parser input")
        with self.assertRaises(e.SaveFormatError):
            e.read_gvas(self.file(b"GVAS"), decoder=bad)

    def test_missing_optional_parser_is_explicit(self):
        with patch.object(e.importlib, "import_module", side_effect=ModuleNotFoundError("synthetic")):
            with self.assertRaises(e.ParserUnavailableError):
                e.read_gvas(self.file(gvas_fixture()))


if __name__ == "__main__":
    unittest.main()
