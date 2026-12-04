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
    add("ini_corrupt", b"[Sec\x00]\nk=v\n===\n\xff\xfe", ("save.ini", "slot0.sav"))
    add("empty_file", b"", ("slot0.sav", "Profile1.sav", "profile.jkr", "0.celeste", "metadata.json"))
    add("nul_bytes", b"\x00" * 1024, ("slot0.sav", "Profile1.sav", "user_0.dat"))
    add("ff_bytes", b"\xff" * 1024, ("slot0.sav", "Profile1.sav", "user_0.dat"))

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
        self.assertGreaterEqual(len(mods), 36)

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
                # Settings and profile export remain strict JSON after hostile mutations
                for probe in ("get_settings", "export_profile", "get_status"):
                    json.dumps(backend.call(probe, []), allow_nan=False)
            finally:
                backend.close()


if __name__ == "__main__":
    unittest.main()
