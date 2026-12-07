"""Reproducible in-repo format-aware adversarial fuzzer for all 36 ddsaves readers and Backend RPCs.

Exercises malformed JSON, XML, GVAS, SQLite, MessagePack, zlib/raw-deflate, DAT1, NRBF,
Hades headers, INI, NUL-byte paths, empty/0x00/0xFF files across every reader module in
plugin/py_modules/ddsaves/, asserting:
  1. Zero unhandled exceptions;
  2. Valid card contract dict returned;
  3. Zero temp-path sentinel leaks in reason/place/objective/chapter/facts.
Also tests Backend.call() against empty args and NaN/Inf/type-hostile payloads.
"""
from __future__ import annotations

import importlib
import json
import os
import sqlite3
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
PC_DIR = ROOT / "pc"
for p in (PY_MODULES, PC_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def _make_sqlite(path: Path, sql: str) -> None:
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(sql)
        conn.commit()
    finally:
        conn.close()


def _build_corpus(base: Path) -> list[tuple[str, Path | str]]:
    cases: list[tuple[str, Path | str]] = []

    def add(name: str, data: bytes, filenames: tuple[str, ...]):
        d = base / name
        d.mkdir(parents=True, exist_ok=True)
        for fn in filenames:
            (d / fn).write_bytes(data)
        cases.append((name, d / filenames[0]))
        cases.append((name + "_dir", d))

    add("json_null", b"null", ("metadata.json", "meta_0.json", "slot0.sav"))
    add("json_list", b"[1, 2, 3]", ("metadata.json", "IRONCLAD.autosave"))
    add("json_hostile", json.dumps({
        "level": None, "streetCred": "bad", "finishedQuests": [1], "playTime": "NaN",
        "day": True, "gold": 10**40, "flags": [None], "SceneSnapshots": "bad",
        "GlobalDataSection": 123, "Day": -999999999, "FollowerCount": "evil",
    }).encode("utf-8"), ("metadata.json", "meta_0.json", "IRONCLAD.autosave", "slot0.json"))
    add("xml_wrong_types", b"<SaveGame><player><money>NaN</money></player><TotalStrawberries>x</TotalStrawberries></SaveGame>", ("0.celeste", "SaveGameInfo"))
    add("xml_entity_bomb", b"<!DOCTYPE a [<!ENTITY x 'aaaaaaaaaa'><!ENTITY y '&x;&x;&x;'>]><SaveData>&y;</SaveData>", ("0.celeste", "SaveGameInfo"))
    add("gvas_trunc", b"GVAS\x02\x00\x00\x00" + b"\x00" * 12, ("slot0.sav", "SaveSlot0.sav"))
    add("gvas_huge_str", b"GVAS" + struct.pack("<IIIHHHIIII", 2, 0, 4, 27, 0, 0, 0, 0, 0, 0x7FFFFFFF), ("slot0.sav", "SaveSlot0.sav"))

    sq_dir = base / "sqlite_hostile"
    sq_dir.mkdir(parents=True, exist_ok=True)
    sq_path = sq_dir / "HL-00-00.sav"
    _make_sqlite(sq_path, """
        CREATE TABLE MiscDataDynamic (DataOwner TEXT, DataName TEXT, DataValue BLOB);
        INSERT INTO MiscDataDynamic VALUES (NULL, 'TimePlayed', X'DEADBEEF');
        INSERT INTO MiscDataDynamic VALUES ('Player', 'Level', 'not_int');
    """)
    cases.append(("sqlite_hostile", sq_path))
    cases.append(("sqlite_hostile_dir", sq_dir))

    add("mp_huge_map", b"\xdf\x7f\xff\xff\xff", ("meta_0.mp",))
    add("zlib_corrupt", b"x\x9c\xff\xff\xff\xff\xff", ("profile.jkr", "user_0.dat"))
    comp = zlib.compressobj(wbits=-15)
    add("raw_deflate_bad_lua", comp.compress(b"return {[" + b"{" * 120) + comp.flush(), ("profile.jkr",))
    add("dat1_oob", b"1TAD" + struct.pack("<IIIIII", 1, 1, 0, 0x12345678, 0x7FFFFFF0, 0x7FFFFFF0), ("slot0.save", "autosave_0.sav"))
    add("nrbf_missing_hdr", b"BinaryCgs=||Cgs=", ("SallyFaceGameSave_0.save",))
    add("hades_trunc", b"SGB1" + struct.pack("<II", 17, 999999), ("Profile1.sav",))
    add("ini_corrupt", b"[Sec\x00]\nk=v\n===\n\xff\xfe", ("save.ini", "slot0.sav", "checkpoint.dat"))
    add("empty_file", b"", ("slot0.sav", "Profile1.sav", "profile.jkr", "0.celeste", "metadata.json", "checkpoint.dat"))
    add("nul_bytes", b"\x00" * 1024, ("slot0.sav", "Profile1.sav", "user_0.dat", "checkpoint.dat"))
    add("ff_bytes", b"\xff" * 1024, ("slot0.sav", "Profile1.sav", "user_0.dat", "checkpoint.dat"))

    # Embedded NUL byte in path argument (must fail closed without ValueError)
    cases.append(("nul_path_str", str(base) + os.sep + "bad\x00save.sav"))
    return cases


class ZeroBugsFuzzTests(unittest.TestCase):
    def test_all_36_readers_format_aware_and_nul_path_fuzz(self):
        dds_dir = PY_MODULES / "ddsaves"
        mods = []
        for p in sorted(dds_dir.glob("*.py")):
            if p.name.startswith("_") or p.name == "gvas.py":
                continue
            mod = importlib.import_module(f"ddsaves.{p.stem}")
            if callable(getattr(mod, "read", None)):
                mods.append((p.stem, mod))
        self.assertGreaterEqual(len(mods), 37)

        failures: list[str] = []
        with tempfile.TemporaryDirectory(prefix="ZERO_BUGS_FUZZ_SENTINEL_") as td:
            base = Path(td)
            sentinel = base.name
            corpus = _build_corpus(base)
            for slug, mod in mods:
                for cname, target in corpus:
                    try:
                        res = mod.read(target)
                    except Exception as exc:
                        failures.append(f"CRASH {slug}/{cname}: {type(exc).__name__}: {exc}")
                        continue
                    if not isinstance(res, dict):
                        failures.append(f"BAD_TYPE {slug}/{cname}: {type(res).__name__}")
                        continue
                    for req in ("place", "objective", "chapter", "progress", "facts", "unproven", "observed_at"):
                        if req not in res:
                            failures.append(f"MISSING_KEY {slug}/{cname}: {req}")
                            break
                    for field in ("reason", "place", "objective", "chapter"):
                        val = res.get(field)
                        if isinstance(val, str) and sentinel in val:
                            failures.append(f"PATH_LEAK {slug}/{cname}.{field}")
                    for fact in (res.get("facts") or []):
                        if isinstance(fact, dict):
                            for fk in ("label", "value"):
                                fv = fact.get(fk)
                                if isinstance(fv, str) and sentinel in fv:
                                    failures.append(f"PATH_LEAK {slug}/{cname}.fact.{fk}")
        self.assertEqual(failures, [], "\n".join(failures[:25]))

    def test_backend_rpc_hostile_mutators_and_json_nan_safety(self):
        import gamehub_bp

        with tempfile.TemporaryDirectory(prefix="ZERO_BUGS_RPC_SENTINEL_") as td:
            root = Path(td)
            sentinel = root.name
            orig_read_json = gamehub_bp.read_json
            gamehub_bp.read_json = lambda p: {"channel": "public", "version": "0.1.7"} if Path(p).name == "RELEASE.json" else orig_read_json(p)
            try:
                cfg = gamehub_bp.Config(ROOT, root=root)
            finally:
                gamehub_bp.read_json = orig_read_json
            backend = gamehub_bp.Backend(cfg)
            try:
                hostile = [None, True, -1, float("nan"), float("inf"), "", "../x", "\x00", [], {}, {"a": float("nan")}]
                calls = [
                    ("get_card", []),
                    ("get_card_fields", []),
                    *[("set_setting", [k, v]) for k in ("lang", "disk_limit_gb", "music_volume") for v in hostile],
                    *[("set_card_layout", [413150, v]) for v in hostile],
                    *[("set_resume_note", [413150, v]) for v in hostile],
                    *[("import_profile", [v]) for v in hostile],
                ]
                for mname, args in calls:
                    try:
                        res = backend.call(mname, args)
                        json.dumps(res, allow_nan=False)
                        if isinstance(res, dict) and sentinel in str(res.get("error", "")):
                            self.fail(f"RPC path leak in {mname}: {res.get('error')!r}")
                    except (ValueError, TypeError) as exc:
                        self.assertNotIn(sentinel, str(exc))
                # Fuzz EVERY offline-safe public RPC in Backend.PUBLIC (catches OverflowError / uncaught crashes)
                skip_side_effect = {
                    "check_update", "apply_pc_update", "install_ytdlp", "refresh_tekken_wavu", "get_hltb",
                    "save_tester_report", "export_profile_file", "import_latest_profile",
                    "collect_save_request_bundle", "ensure_blank_movie", "update_music_loader",
                    "test_trophy_toast", "test_launch_curtain",
                    "export_save_backup", "export_auto_reader_file",
                }
                single_hostile = [[], [None], [float("inf")], [float("nan")], ["a\x00b"], ["../x"], [{}]]
                for mname in sorted(gamehub_bp.Backend.PUBLIC - skip_side_effect):
                    for args in single_hostile:
                        try:
                            res = backend.call(mname, args)
                            json.dumps(res, allow_nan=False)
                            if isinstance(res, dict) and sentinel in str(res.get("error", "")):
                                self.fail(f"RPC path leak in {mname}: {res.get('error')!r}")
                        except (ValueError, TypeError) as exc:
                            self.assertNotIn(sentinel, str(exc))
                backend.call("lan_share_stop", [])
                # Settings and profile export remain strict JSON after hostile mutations
                for probe in ("get_settings", "export_profile", "get_status"):
                    json.dumps(backend.call(probe, []), allow_nan=False)
            finally:
                backend.close()

    def test_all_36_readers_and_pc_errors_never_leak_permission_error_paths(self):
        import ast
        import builtins
        from unittest import mock
        from ddsaves import _common, _engines
        import public_customization
        import public_update

        dds_dir = PY_MODULES / "ddsaves"
        mods = []
        for p in sorted(dds_dir.glob("*.py")):
            if p.name.startswith("_") or p.name == "gvas.py":
                continue
            mod = importlib.import_module(f"ddsaves.{p.stem}")
            if callable(getattr(mod, "read", None)):
                mods.append((p, mod))
        self.assertGreaterEqual(len(mods), 37)

        # 1. Dynamic PermissionError probe across all 36 readers
        orig_open = builtins.open
        orig_rb = Path.read_bytes
        orig_rt = Path.read_text
        orig_common_rb = _common.read_bytes
        orig_eng_rb = _engines.bounded_read_bytes
        leaks: list[str] = []

        with tempfile.TemporaryDirectory(prefix="PERM_LEAK_SENTINEL_") as td:
            base = Path(td)
            sentinel = base.name
            probe_files = []
            for fname in ("save.sav", "undertale.ini", "file0", "IRONCLAD.autosave", "metadata.json", "SaveSlot0.sav", "checkpoint.dat"):
                pf = base / fname
                pf.write_bytes(b"payload")
                probe_files.append(pf)

            def _deny_open(file, *a, **kw):
                if sentinel in str(file):
                    raise PermissionError(13, "Permission denied", str(file))
                return orig_open(file, *a, **kw)

            def _deny_rb(self_p, *a, **kw):
                if sentinel in str(self_p):
                    raise PermissionError(13, "Permission denied", str(self_p))
                return orig_rb(self_p, *a, **kw)

            def _deny_rt(self_p, *a, **kw):
                if sentinel in str(self_p):
                    raise PermissionError(13, "Permission denied", str(self_p))
                return orig_rt(self_p, *a, **kw)

            def _deny_common_rb(path, *a, **kw):
                if sentinel in str(path):
                    raise PermissionError(13, "Permission denied", str(path))
                return orig_common_rb(path, *a, **kw)

            def _deny_eng_rb(path, *a, **kw):
                if sentinel in str(path):
                    raise PermissionError(13, "Permission denied", str(path))
                return orig_eng_rb(path, *a, **kw)

            with mock.patch.object(builtins, "open", _deny_open), \
                 mock.patch.object(Path, "read_bytes", _deny_rb), \
                 mock.patch.object(Path, "read_text", _deny_rt), \
                 mock.patch.object(_common, "read_bytes", _deny_common_rb), \
                 mock.patch.object(_engines, "bounded_read_bytes", _deny_eng_rb):
                for p, mod in mods:
                    for target in (probe_files[0], probe_files[1], probe_files[3], base):
                        try:
                            res = mod.read(target)
                        except Exception as exc:
                            leaks.append(f"RAISED {p.stem}: {type(exc).__name__}")
                            continue
                        if not isinstance(res, dict):
                            continue
                        for field in ("reason", "error", "place", "objective", "chapter"):
                            val = res.get(field)
                            if isinstance(val, str) and sentinel in val:
                                leaks.append(f"LEAK {p.stem}.{field}: {val}")
                        prog = res.get("progress")
                        if isinstance(prog, dict):
                            for pk in ("errors", "photo_read_reason"):
                                if pk in prog and sentinel in json.dumps(prog[pk], default=str):
                                    leaks.append(f"LEAK {p.stem}.progress.{pk}")

            # 2. PC PublicUpdater.check() and PublicCustomization._sgdb_api_get() / sgdb_list()
            secret_file = str(base / "private_token.dat")
            app_dir = base / "app"
            app_dir.mkdir(exist_ok=True)
            (app_dir / "RELEASE.json").write_text(json.dumps({"channel": "public", "version": "0.1.7"}), encoding="utf-8")
            updater = public_update.PublicUpdater(
                base,
                fetch=lambda *a, **kw: (_ for _ in ()).throw(PermissionError(13, "Denied", secret_file)),
            )
            chk = updater.check(force=True)
            self.assertTrue(chk.get("error"), f"Expected error from updater.check(), got {chk}")
            self.assertNotIn(sentinel, str(chk.get("error") or ""))
            self.assertNotIn("private_token.dat", str(chk.get("error") or ""))

            cust = public_customization.PublicCustomization(base, lambda: None, lambda: True)
            try:
                with mock.patch.object(cust, "_get_key", return_value="dummy_key_1234567890"), \
                     mock.patch.object(public_customization, "_build_api_opener") as m_open:
                    m_open.return_value.open.side_effect = PermissionError(13, "Denied", secret_file)
                    sg_res = cust.sgdb_list(413150, "Stardew Valley", "grid")
                self.assertTrue(sg_res.get("error"), f"Expected error from sgdb_list(), got {sg_res}")
                self.assertNotIn(sentinel, str(sg_res.get("error") or ""))
                self.assertNotIn("private_token.dat", str(sg_res.get("error") or ""))
            finally:
                cust.close()

            # 2b. R6-Item 8: _ag_it_takes_two_reader corrupt save & public_media_runtime._safe_err never leak paths
            from ddsaves import _ag_it_takes_two_reader
            import public_media_runtime

            bad_nuts = base / "SaveData.Nuts"
            bad_nuts.write_bytes(b"{corrupt json")
            itt_res = _ag_it_takes_two_reader.read_save(bad_nuts)
            self.assertFalse(itt_res.get("has_save"))
            self.assertNotIn("path", itt_res)
            self.assertNotIn(sentinel, json.dumps(itt_res, default=str))

            outside_path = "\\".join(["X:", "Users", "secret_user", "AppData", "Local", "Temp", "cert.pem"])
            pmr_msg = public_media_runtime._safe_err(RuntimeError(f"bad cert at {outside_path}"), base)
            self.assertNotIn("secret_user", pmr_msg)
            self.assertNotIn("cert.pem", pmr_msg)
            pmr_os = public_media_runtime._safe_err(PermissionError(13, "Denied", secret_file), base)
            self.assertNotIn(sentinel, pmr_os)
            self.assertNotIn("private_token.dat", pmr_os)

            # VERIFY-R7 Bug #2: spaces in Windows paths, UNC shares, /run/media, /sdcard must NEVER leak
            import public_update
            import standalone_media
            hostile_samples = [
                ("bad " + "\\".join(["X:", "Users", "John Smith", "AppData", "Local", "Continue", "x.zip"]), ("John Smith", "AppData", "x.zip")),
                ("err " + "/".join(["X:", "Users", "John Smith", "AppData", "Local", "Continue", "secret.zip"]), ("John Smith", "AppData", "secret.zip")),
                ("err " + "/".join(["D:", "Games", "Save Data", "AlexUser", "slot1.sav"]), ("AlexUser", "Save Data", "slot1.sav")),
                ("err file:///" + "/".join(["X:", "Users", "John%20Smith", "Documents", "secret.zip"]), ("John%20Smith", "Documents", "secret.zip", "file:///")),
                ("err FILE:///" + "/".join(["X:", "Users", "John%20Smith", "a.zip"]), ("FILE:///", "John%20Smith", "a.zip")),
                ("err file://localhost/" + "/".join(["X:", "Users", "John%20Smith", "b.zip"]), ("file://localhost", "John%20Smith", "b.zip")),
                ("err file://NAS-HOME/share/JohnSmith/secret.zip", ("file://", "NAS-HOME", "JohnSmith", "secret.zip")),
                ("err FILE://SERVER01/Public/Alice/save.bin", ("FILE://", "SERVER01", "Alice", "save.bin")),
                ("err //NAS-PRIVATE/JohnSmith_Saves/secret.zip", ("NAS-PRIVATE", "JohnSmith_Saves", "secret.zip")),
                ("err smb://NAS-PRIVATE/JohnSmith_Saves/secret.zip", ("smb://", "NAS-PRIVATE", "JohnSmith_Saves", "secret.zip")),
                ("ffmpeg: 'smb://NAS-PRIVATE/JohnSmith_Saves/John Smith/secret.zip'", ("smb://", "NAS-PRIVATE", "John Smith", "secret.zip")),
                ("err SFTP://alice@nas-box/private/save.bin", ("SFTP://", "nas-box", "private", "save.bin")),
                ("err " + "\\\\" + "NAS-HOME\\share\\JohnSmith\\media.zip", ("NAS-HOME", "JohnSmith", "media.zip")),
                ("err /run/media/deck/SD card/x.zip", ("SD card", "x.zip", "/run/media")),
                ("err /sdcard/PrivateDir/file.bin", ("PrivateDir", "file.bin")),
            ]
            for raw_msg, forbidden in hostile_samples:
                exc = RuntimeError(raw_msg)
                for fn_name, cleaned in (
                    ("public_media_runtime", public_media_runtime._safe_err(exc, base)),
                    ("public_customization", public_customization._safe_err(exc)),
                    ("public_update", public_update._safe_error_text(exc)),
                    ("standalone_media", standalone_media.MediaManager._safe_error(exc)),
                ):
                    for tok in forbidden:
                        self.assertNotIn(tok, cleaned, f"{fn_name} leaked {tok!r} in {cleaned!r}")
            # Plain messages and https:// URLs without local paths stay intact
            self.assertIn("bad value", public_media_runtime._safe_err(ValueError("bad value"), base))
            self.assertIn("https://github.com/example", public_media_runtime._safe_err(RuntimeError("fetch https://github.com/example failed"), base))

        self.assertEqual(leaks, [], "\n".join(leaks[:20]))

        # 3. Static AST guard: no ddsaves reader/helper (including _*.py) formats an OSError/Exception without OSError guard
        ast_violations: list[str] = []
        ast_targets = [p for p, _mod in mods] + [
            p for p in sorted(dds_dir.glob("_*.py"))
            if p.name not in ("__init__.py", "_engines.py")
        ]
        safe_only_exc = {"ValueError", "TypeError", "KeyError", "IndexError", "UnicodeDecodeError", "struct.error", "JSONDecodeError"}
        def _handler_can_catch_oserror(exc_node) -> bool:
            if exc_node is None:
                return True
            elts = exc_node.elts if isinstance(exc_node, ast.Tuple) else [exc_node]
            for el in elts:
                if isinstance(el, ast.Name):
                    name = el.id
                elif isinstance(el, ast.Attribute) and isinstance(el.value, ast.Name):
                    name = f"{el.value.id}.{el.attr}"
                else:
                    return True
                if name not in safe_only_exc:
                    return True
            return False

        for p in ast_targets:
            txt = p.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(txt, filename=str(p))
            lines = txt.splitlines()
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler) and node.name and _handler_can_catch_oserror(node.type):
                    ename = node.name
                    for sub in ast.walk(node):
                        is_fmt = isinstance(sub, ast.FormattedValue) and isinstance(sub.value, ast.Name) and sub.value.id == ename
                        is_str = isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "str" and len(sub.args) == 1 and isinstance(sub.args[0], ast.Name) and sub.args[0].id == ename
                        if is_fmt or is_str:
                            line = lines[sub.lineno - 1]
                            if "isinstance(" not in line or "OSError" not in line:
                                ast_violations.append(f"{p.name}:{sub.lineno}: {line.strip()}")
        self.assertEqual(ast_violations, [], "\n".join(ast_violations))

    def test_concurrent_windows_json_stores_zero_permission_errors(self):
        """Regression (VERIFY-R11 #2): parallel reads/writes on Windows must never raise PermissionError or drop rows."""
        import concurrent.futures
        import threading
        import card_layout
        import gamehub_bp
        import public_preferences
        from resume_notes import ResumeNotes

        with tempfile.TemporaryDirectory(prefix="conc_stores_") as td:
            root = Path(td)
            # 1. 24 distinct PublicPreferences instances writing concurrently while readers hit settings.json
            stop_readers = threading.Event()
            settings_path = root / "settings.json"
            def _bg_reader():
                while not stop_readers.is_set():
                    gamehub_bp.read_json(settings_path)
            r_threads = [threading.Thread(target=_bg_reader, daemon=True) for _ in range(4)]
            for th in r_threads:
                th.start()
            try:
                def _write_pref(i: int):
                    pp = public_preferences.PublicPreferences(root)
                    return pp.set_card_preference(500000 + i, "facts", False)
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    for f in [pool.submit(_write_pref, i) for i in range(24)]:
                        f.result()
            finally:
                stop_readers.set()
                for th in r_threads:
                    th.join(timeout=2.0)
            final_prefs = public_preferences.PublicPreferences(root)
            for i in range(24):
                self.assertFalse(final_prefs.get_card_preferences(500000 + i)["effective"]["facts"])

            # 2. ResumeNotes: 24 concurrent writers + simultaneous raw readers
            notes_path = root / "resume_notes.json"
            stop_n = threading.Event()
            def _n_reader():
                while not stop_n.is_set():
                    ResumeNotes(notes_path).get_entry("600000")
            nt = [threading.Thread(target=_n_reader, daemon=True) for _ in range(3)]
            for th in nt:
                th.start()
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    futs = [pool.submit(lambda i: ResumeNotes(notes_path).set_entry(str(600000 + i), f"note-{i}", ""), i) for i in range(24)]
                    for f in futs:
                        f.result()
            finally:
                stop_n.set()
                for th in nt:
                    th.join(timeout=2.0)
            rn = ResumeNotes(notes_path)
            for i in range(24):
                self.assertEqual(rn.get(str(600000 + i)), f"note-{i}")

            # 3. card_layout: 24 concurrent writers + simultaneous readers
            stop_c = threading.Event()
            def _c_reader():
                while not stop_c.is_set():
                    card_layout.get_game_layout(root, 700000)
            ct = [threading.Thread(target=_c_reader, daemon=True) for _ in range(3)]
            for th in ct:
                th.start()
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    futs = [pool.submit(card_layout.set_game_layout, root, 700000 + i, {"hidden_facts": [f"f{i}"]}) for i in range(24)]
                    for f in futs:
                        f.result()
            finally:
                stop_c.set()
                for th in ct:
                    th.join(timeout=2.0)
            for i in range(24):
                self.assertEqual(card_layout.get_game_layout(root, 700000 + i)["hidden_facts"], [f"f{i}"])

    def test_prolonged_read_permission_error_never_wipes_settings_or_notes(self):
        """Regression (VERIFY-R12 #1): exhausted read PermissionError must NEVER reset SFW/settings/notes."""
        import asyncio
        import importlib.util
        import logging
        import types
        from unittest import mock

        sys.path.insert(0, str(ROOT / "pc"))
        sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
        import public_customization
        import public_preferences
        from resume_notes import ResumeNotes

        initial_settings = {
            "sfw_mode": True,
            "sfw_hidden_appids": [440],
            "game_bg": {"10": "trailer"},
            "live_bg": "off",
            "music_choices": {"20": "none"},
            "card_display": {"story": False},
        }
        with tempfile.TemporaryDirectory(prefix="perm_nowipe_") as td:
            root = Path(td)
            sp = root / "settings.json"
            sp.write_text(json.dumps(initial_settings, indent=2), encoding="utf-8")
            original_bytes = sp.read_bytes()

            # 1. PublicPreferences refuses overwrite when read_text raises PermissionError
            prefs = public_preferences.PublicPreferences(root)
            with mock.patch.object(Path, "read_text", side_effect=PermissionError("AV lock")), \
                 mock.patch.object(public_preferences.time, "sleep", return_value=None):
                with self.assertRaises(ValueError):
                    prefs.set_card_preference(367520, "story", True)
                with self.assertRaises(ValueError):
                    prefs.reset_card_preferences(None)
            self.assertEqual(sp.read_bytes(), original_bytes)

            # 2. PublicCustomization refuses overwrite when open raises PermissionError,
            #    and music_choose("none"/"auto") keeps custom theme file intact on settings read error (VERIFY-R13 #5a).
            media_dir = root / "media"
            media_dir.mkdir(parents=True, exist_ok=True)
            custom_audio = media_dir / "367520_theme.m4a"
            custom_audio.write_bytes(b"FAKEAUDIO")
            sp_music = json.loads(sp.read_text(encoding="utf-8"))
            sp_music["music_choices"]["367520"] = "dQw4w9WgXcQ"
            sp.write_text(json.dumps(sp_music, indent=2), encoding="utf-8")
            original_bytes = sp.read_bytes()
            fake_media = types.SimpleNamespace(media=media_dir, invalidate_theme=lambda _aid: None)
            cust = public_customization.PublicCustomization(root, lambda: fake_media, lambda: True)
            with mock.patch.object(Path, "open", side_effect=PermissionError("AV lock")), \
                 mock.patch.object(public_customization.time, "sleep", return_value=None):
                with self.assertRaises(PermissionError):
                    cust._write_settings_key("music_volume", 0.5)
                with self.assertRaises(PermissionError):
                    cust._save_settings({"music_volume": 0.5})
                with self.assertRaises(PermissionError):
                    cust.music_choose(367520, "none")
                with self.assertRaises(PermissionError):
                    cust.music_choose(367520, "auto")
            self.assertEqual(sp.read_bytes(), original_bytes)
            self.assertTrue(custom_audio.is_file(), "Custom theme audio must not be deleted before settings.json write succeeds")

            # 3. Plugin.set_setting / set_game_bg / set_game_source never wipe sfw_mode on read PermissionError
            fake_decky = types.SimpleNamespace(
                DECKY_PLUGIN_RUNTIME_DIR=str(root),
                DECKY_PLUGIN_SETTINGS_DIR=str(root),
                DECKY_PLUGIN_DIR=str(ROOT / "plugin"),
                logger=logging.getLogger("test_perm_nowipe"),
            )
            old_decky = sys.modules.get("decky")
            old_hltb = sys.modules.get("hltb")
            sys.modules["decky"] = fake_decky
            sys.modules["hltb"] = types.SimpleNamespace(HLTB=lambda *a, **k: None)
            try:
                spec = importlib.util.spec_from_file_location("test_main_perm_nowipe", ROOT / "plugin" / "main.py")
                main_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(main_mod)
                plugin = main_mod.Plugin()
                plugin._settings_path = lambda: str(sp)
                with mock.patch.object(main_mod, "_read_json", side_effect=PermissionError("AV lock")):
                    res = asyncio.run(plugin.set_setting("max_visible_facts", 3))
                    self.assertIn("write_error", res)
                    self.assertIsNone(asyncio.run(plugin.set_game_bg(10, "image")))
                    self.assertIsNone(asyncio.run(plugin.set_game_source(10, "youtube")))
                self.assertEqual(sp.read_bytes(), original_bytes)
                parsed = json.loads(sp.read_text(encoding="utf-8"))
                self.assertIs(parsed["sfw_mode"], True)
            finally:
                if old_decky is None:
                    sys.modules.pop("decky", None)
                else:
                    sys.modules["decky"] = old_decky
                if old_hltb is None:
                    sys.modules.pop("hltb", None)
                else:
                    sys.modules["hltb"] = old_hltb

            # 4. ResumeNotes refuses overwrite when read_text raises PermissionError
            np = root / "resume_notes.json"
            rn = ResumeNotes(str(np))
            rn.set_entry("367520", "Important boss tip", "RB = dash")
            notes_bytes = np.read_bytes()
            with mock.patch.object(Path, "read_text", side_effect=PermissionError("AV lock")), \
                 mock.patch("resume_notes.time.sleep", return_value=None):
                with self.assertRaises(PermissionError):
                    rn.set("1091500", "Night City")
                with self.assertRaises(PermissionError):
                    rn.set_entry("1091500", "Night City", "X = scan")
            self.assertEqual(np.read_bytes(), notes_bytes)

    def test_locked_visuals_recordings_and_secondary_replace_retries(self):
        """Regression (VERIFY-R12 #7): visuals/recordings share settings lock & 7 secondary writers retry PermissionError."""
        import concurrent.futures
        import threading
        from unittest import mock

        sys.path.insert(0, str(ROOT / "pc"))
        sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
        import community_readers
        import hltb_stdlib
        import profile_sync
        import public_owner_recordings
        import public_preferences
        import public_themes
        import public_update
        import public_visuals
        import tekken_wavu

        with tempfile.TemporaryDirectory(prefix="sec_retry_") as td:
            root = Path(td)
            sp = root / "settings.json"
            sp.write_text(json.dumps({"disk_limit_gb": 16, "recording_enabled": True}), encoding="utf-8")

            # 1. Locked settings readers (public_visuals + public_owner_recordings) run concurrently with writers
            stop_ev = threading.Event()
            seen_bad: list[object] = []

            def _viz_loop():
                while not stop_ev.is_set():
                    d = public_visuals._read_settings_locked(sp)
                    if d.get("disk_limit_gb") != 16:
                        seen_bad.append(("visuals", d))

            def _rec_loop():
                while not stop_ev.is_set():
                    d = public_owner_recordings._read_settings_locked(sp)
                    if not isinstance(d, dict) or d.get("recording_enabled") is not True:
                        seen_bad.append(("recordings", d))

            threads = [
                threading.Thread(target=_viz_loop, daemon=True),
                threading.Thread(target=_rec_loop, daemon=True),
            ]
            for th in threads:
                th.start()
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                    futs = [
                        pool.submit(
                            lambda i: public_preferences.PublicPreferences(root).set_card_preference(800000 + i, "facts", False),
                            i,
                        )
                        for i in range(18)
                    ]
                    for f in futs:
                        f.result()
            finally:
                stop_ev.set()
                for th in threads:
                    th.join(timeout=2.0)
            self.assertEqual(seen_bad, [], f"Unlocked read saw missing settings: {seen_bad[:3]}")

            # 2. Transient PermissionError (2 failures then success) retried cleanly in secondary writers
            real_replace = os.replace

            def _make_flaky_replace(fail_times: int = 2):
                state = {"n": 0}
                def _flaky(src, dst):
                    if state["n"] < fail_times:
                        state["n"] += 1
                        raise PermissionError("transient lock")
                    return real_replace(src, dst)
                return _flaky

            with mock.patch("os.replace", side_effect=_make_flaky_replace(2)), \
                 mock.patch("time.sleep", return_value=None):
                h = hltb_stdlib.HLTB(str(root))
                h.cache["42"] = {"main": 10.0, "fetched_at": 1}
                h._save()
                self.assertEqual(json.loads((root / "hltb.json").read_text(encoding="utf-8"))["42"]["main"], 10.0)

            with mock.patch("os.replace", side_effect=_make_flaky_replace(2)), \
                 mock.patch("time.sleep", return_value=None):
                public_update._write_json(root / "upd.json", {"ok": True})
                self.assertTrue(json.loads((root / "upd.json").read_text(encoding="utf-8"))["ok"])

            with mock.patch("os.replace", side_effect=_make_flaky_replace(2)), \
                 mock.patch("time.sleep", return_value=None):
                profile_sync._atomic_write_bytes(root / "prof.json", b'{"v":1}\n')
                self.assertEqual((root / "prof.json").read_text(encoding="utf-8").strip(), '{"v":1}')

            with mock.patch("os.replace", side_effect=_make_flaky_replace(2)), \
                 mock.patch("time.sleep", return_value=None):
                tekken_wavu._write_cache(root / "wavu.json", {"k": 1})
                self.assertEqual(json.loads((root / "wavu.json").read_text(encoding="utf-8")), {"k": 1})

            with mock.patch("os.replace", side_effect=_make_flaky_replace(2)), \
                 mock.patch("time.sleep", return_value=None):
                spec = {
                    "version": 1,
                    "format": "json",
                    "root": "documents",
                    "path": "FlakyGame/save.json",
                    "facts": [{"id": "lvl", "label": {"en": "Level"}, "path": "level"}],
                }
                res = community_readers.import_reader_spec(root, 424242, spec)
                self.assertTrue(res["ok"])

            with mock.patch("os.replace", side_effect=_make_flaky_replace(2)), \
                 mock.patch("time.sleep", return_value=None):
                themes_mgr = public_themes.PublicThemes(root / "assets_empty", root)
                themes_mgr._save_state({"TestTheme": {"active": True}})
                self.assertTrue(json.loads((root / "themes.json").read_text(encoding="utf-8"))["TestTheme"]["active"])

    def test_r14_bugs1_2_3_store_wipe_http_note_503_and_sfw_fail_closed(self):
        """Regression (VERIFY-R13 #1, #2, #3): no wipe on read PermissionError, HTTP 503 /api/note, SFW fail-closed."""
        import asyncio
        import http.server
        import importlib.util
        import logging
        import threading
        import types
        import urllib.error
        import urllib.request
        from unittest import mock

        sys.path.insert(0, str(ROOT / "pc"))
        sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
        import emulator_saves as es
        import gamehub_bp
        import non_steam_resolver as nsr
        import profile_sync
        import session_delta
        from resume_notes import ResumeNotes

        with tempfile.TemporaryDirectory(prefix="r14_b123_") as td:
            root = Path(td)

            # 1a. non_steam_links.json: read PermissionError refuses overwrite (preserves all 5 links)
            for i in range(5):
                nsr.set_user_link(root, 2900000100 + i, {"emulator": "rpcs3", "title_id": f"BLUS3000{i}"})
            links_before = (root / "non_steam_links.json").read_bytes()
            with mock.patch.object(nsr, "bounded_read_bytes", side_effect=PermissionError("AV lock")), \
                 mock.patch.object(nsr.time, "sleep", return_value=None):
                with self.assertRaises(PermissionError):
                    nsr.set_user_link(root, 2900000199, {"emulator": "rpcs3", "title_id": "BLUS39999"})
            self.assertEqual((root / "non_steam_links.json").read_bytes(), links_before)

            # 1b. custom_emu_roots.json: append=True refuses overwrite on read PermissionError
            dirs = []
            for i in range(4):
                d = root / f"emu_sub_{i}"
                d.mkdir()
                dirs.append(str(d))
            es.save_custom_emu_roots(root, dirs[:3])
            roots_before = (root / "custom_emu_roots.json").read_bytes()
            with mock.patch.object(es, "bounded_read_bytes", side_effect=PermissionError("AV lock")), \
                 mock.patch.object(es.time, "sleep", return_value=None):
                with self.assertRaises(PermissionError):
                    es.save_custom_emu_roots(root, [dirs[3]], append=True)
            self.assertEqual((root / "custom_emu_roots.json").read_bytes(), roots_before)

            # 1c. last_seen_cards.json (session_delta): read PermissionError returns "" without wiping history
            for i in range(5):
                session_delta.observe_and_recap(root, 500000 + i, place=f"Area {i}", playtime_min=30)
            delta_before = (root / "last_seen_cards.json").read_bytes()
            with mock.patch.object(session_delta, "bounded_read_bytes", side_effect=PermissionError("AV lock")), \
                 mock.patch.object(session_delta.time, "sleep", return_value=None):
                self.assertEqual(session_delta.observe_and_recap(root, 500099, place="New Area", playtime_min=10), "")
            self.assertEqual((root / "last_seen_cards.json").read_bytes(), delta_before)

            # 1d. profile_sync.import_profile(mode='merge') & export_profile refuse to drop notes on PermissionError
            rn = ResumeNotes(str(root / "resume_notes.json"))
            rn.set_entry("367520", "Keep HK note", "RB = dash")
            rn.set_entry("1091500", "Keep CP77 note", "")
            notes_before = (root / "resume_notes.json").read_bytes()
            incoming = {
                "schema": 1,
                "product": "Continue?",
                "exported_at": 1733000000,
                "resume_notes": {"646570": {"note": "Incoming StS", "controls": "", "updated_at": 1733000000}},
                "card_layout": {},
            }
            with mock.patch.object(Path, "read_text", side_effect=PermissionError("AV lock")), \
                 mock.patch("resume_notes.time.sleep", return_value=None):
                with self.assertRaises(PermissionError):
                    profile_sync.import_profile(root, incoming, mode="merge")
                with self.assertRaises(PermissionError):
                    profile_sync.export_profile(root)
            self.assertEqual((root / "resume_notes.json").read_bytes(), notes_before)

            # 2. HTTP POST /api/note/<appid> & /api/card_layout/<appid> return clean 503 JSON on PermissionError
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gamehub_bp.MediaHandler)
            srv.token = "tok"
            srv.version = "0.1.7"
            srv.stop_event = threading.Event()
            srv.notes = ResumeNotes(str(root / "resume_notes.json"))
            srv.backend = types.SimpleNamespace(
                call=lambda method, args: (_ for _ in ()).throw(PermissionError("AV lock"))
            )
            port = srv.server_address[1]
            t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
            t_srv.start()
            try:
                with mock.patch.object(srv.notes, "set_entry", side_effect=PermissionError("AV lock")):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/note/367520",
                        data=json.dumps({"note": "New tip", "controls": ""}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req, timeout=5)
                    self.assertEqual(ctx.exception.code, 503)
                    body = json.loads(ctx.exception.read().decode("utf-8"))
                    self.assertIn("error", body)
                # Regression (VERIFY-R14 #8c): /api/card_layout returns 503 JSON on OSError (not 400)
                with self.assertRaises(urllib.error.HTTPError) as cl_ctx:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/card_layout/367520", timeout=5)
                self.assertEqual(cl_ctx.exception.code, 503)
                self.assertIn("error", json.loads(cl_ctx.exception.read().decode("utf-8")))
            finally:
                srv.shutdown()
                srv.server_close()

            # 3. SFW fail-closed: both cached and cold-start read PermissionError never leak adult/hidden game
            tdir = root / "trophies"
            tdir.mkdir(parents=True, exist_ok=True)
            (tdir / "777010.json").write_text(json.dumps({
                "title": {"en": "Adult Game"},
                "items": [{"id": "1", "name": {"en": "Secret"}, "grade": "gold"}],
            }), encoding="utf-8")
            sp = root / "settings.json"
            sp.write_text(json.dumps({"sfw_mode": True, "sfw_hidden_appids": [777010]}), encoding="utf-8")
            fake_decky = types.SimpleNamespace(
                DECKY_PLUGIN_RUNTIME_DIR=str(root),
                DECKY_PLUGIN_SETTINGS_DIR=str(root),
                DECKY_PLUGIN_DIR=str(ROOT / "plugin"),
                logger=logging.getLogger("test_sfw_fail_closed"),
            )
            old_decky = sys.modules.get("decky")
            old_hltb = sys.modules.get("hltb")
            sys.modules["decky"] = fake_decky
            sys.modules["hltb"] = types.SimpleNamespace(HLTB=lambda *a, **k: None)
            try:
                spec = importlib.util.spec_from_file_location("test_main_sfw_fc", ROOT / "plugin" / "main.py")
                main_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(main_mod)

                # (a) Warm plugin: read once normally, then settings.json hits PermissionError -> stays hidden!
                p_warm = main_mod.Plugin()
                p_warm._settings_path = lambda: str(sp)
                p_warm._hub_index = lambda: {}
                card_ok = asyncio.run(p_warm.get_card(777010, "Adult Game"))
                self.assertTrue(card_ok.get("sfw_hidden"))
                with mock.patch.object(main_mod, "_read_json", side_effect=PermissionError("AV lock")):
                    card_perm = asyncio.run(p_warm.get_card(777010, "Adult Game"))
                    self.assertTrue(card_perm.get("sfw_hidden"))
                    tr_perm = asyncio.run(p_warm.get_trophies(777010, "Adult Game"))
                    self.assertFalse(tr_perm.get("ok"))
                    self.assertEqual(tr_perm.get("error"), "sfw_hidden")

                # (b) Cold plugin: very first read hits PermissionError -> fails closed!
                p_cold = main_mod.Plugin()
                p_cold._settings_path = lambda: str(sp)
                p_cold._hub_index = lambda: {}
                with mock.patch.object(main_mod, "_read_json", side_effect=PermissionError("AV lock")):
                    card_cold = asyncio.run(p_cold.get_card(777010, "Adult Game"))
                    self.assertTrue(card_cold.get("sfw_hidden"))
                    tr_cold = asyncio.run(p_cold.get_trophies(777010, "Adult Game"))
                    self.assertFalse(tr_cold.get("ok"))
                    self.assertEqual(tr_cold.get("error"), "sfw_hidden")

                # 4. Regression (VERIFY-R14 #4): Corrupt/truncated JSON fails closed & never wipes stores
                corrupt_bytes = b'{"sfw_mode": true, "sfw_hidden_appids": [777010'
                sp.write_bytes(corrupt_bytes)
                # Warm plugin keeps cached SFW snapshot & refuses overwrite in set_setting
                card_warm_corrupt = asyncio.run(p_warm.get_card(777010, "Adult Game"))
                self.assertTrue(card_warm_corrupt.get("sfw_hidden"))
                res_set = asyncio.run(p_warm.set_setting("home_live", False))
                self.assertTrue(res_set.get("write_error"))
                self.assertEqual(sp.read_bytes(), corrupt_bytes)
                self.assertIsNone(asyncio.run(p_warm.set_game_bg(367520, "image")))
                self.assertEqual(sp.read_bytes(), corrupt_bytes)
                # Cold plugin on corrupt settings.json fails closed too
                p_cold_corrupt = main_mod.Plugin()
                p_cold_corrupt._settings_path = lambda: str(sp)
                p_cold_corrupt._hub_index = lambda: {}
                self.assertTrue(asyncio.run(p_cold_corrupt.get_card(777010, "Adult Game")).get("sfw_hidden"))
                # gamehub_bp.read_json(raise_on_io_error=True) raises ValueError on corrupt JSON
                with self.assertRaises(ValueError):
                    gamehub_bp.read_json(sp, raise_on_io_error=True)
                # non_steam_links.json, custom_emu_roots.json, resume_notes.json, last_seen_cards.json refuse wipe
                (root / "non_steam_links.json").write_bytes(b"{corrupt_links")
                with self.assertRaises(ValueError):
                    nsr.set_user_link(root, 2900000102, {"emulator": "rpcs3", "title_id": "BLUS30443"})
                self.assertEqual((root / "non_steam_links.json").read_bytes(), b"{corrupt_links")
                (root / "custom_emu_roots.json").write_bytes(b"[corrupt_roots")
                with self.assertRaises(ValueError):
                    es.save_custom_emu_roots(root, [dirs[3]], append=True)
                self.assertEqual((root / "custom_emu_roots.json").read_bytes(), b"[corrupt_roots")
                (root / "resume_notes.json").write_bytes(b"{corrupt_notes")
                rn_c = ResumeNotes(str(root / "resume_notes.json"))
                self.assertIsNone(rn_c.get("367520"))
                with self.assertRaises(ValueError):
                    rn_c.set_entry("367520", "Do not wipe", "")
                self.assertEqual((root / "resume_notes.json").read_bytes(), b"{corrupt_notes")
                (root / "last_seen_cards.json").write_bytes(b"{corrupt_delta")
                self.assertEqual(session_delta.observe_and_recap(root, 500099, place="New", playtime_min=10), "")
                self.assertEqual((root / "last_seen_cards.json").read_bytes(), b"{corrupt_delta")

                # 5. Regression (VERIFY-R14 #8b): export_profile/import_profile RPCs return clean dicts on PermissionError
                with mock.patch.object(main_mod.profile_sync, "export_profile", side_effect=PermissionError("AV lock")), \
                     mock.patch.object(main_mod.profile_sync, "import_profile", side_effect=PermissionError("AV lock")):
                    exp_res = asyncio.run(p_warm.export_profile())
                    imp_res = asyncio.run(p_warm.import_profile(incoming))
                self.assertEqual(exp_res, {"ok": False, "error": "export_failed"})
                self.assertEqual(imp_res, {"ok": False, "error": "import_failed"})
            finally:
                if old_decky is None:
                    sys.modules.pop("decky", None)
                else:
                    sys.modules["decky"] = old_decky
                if old_hltb is None:
                    sys.modules.pop("hltb", None)
                else:
                    sys.modules["hltb"] = old_hltb


if __name__ == "__main__":
    unittest.main()
