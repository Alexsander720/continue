"""Regression tests for all 8 findings in VERIFY_CONTINUE.md (Circle 4 verification)."""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
TOOLS_DIR = ROOT / "tools"
for p in (PY_MODULES, TOOLS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


class VerifyR4FixesTests(unittest.TestCase):
    def test_r4_1_local_ci_discovers_all_root_pytest_files(self):
        import local_ci
        discovered = set(local_ci._root_pytest_files(ROOT / "tests"))
        for req in (
            "tests/test_community_readers.py",
            "tests/test_onedrive_reparse_safety.py",
            "tests/test_sfw_mode.py",
            "tests/test_v020_bug_audit.py",
        ):
            self.assertIn(req, discovered)

    def test_r4_2_site_viz_preset_unclipped_css(self):
        css = (ROOT / "site" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".viz-preset{height:auto;min-height:160px;overflow:visible;", css)

    def test_r4_3_r4_4_r4_5_r4_6_note_editor_focus_labels_profile_changed_uk(self):
        idx = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")
        pcs = (ROOT / "pc" / "bp_public_settings.js").read_text(encoding="utf-8")
        ui_i18n = (ROOT / "plugin" / "py_modules" / "ui_i18n.py").read_text(encoding="utf-8")

        # R4-3: pcStyle textarea must NOT inline outline:"none" or background
        self.assertIn('const pcTextareaStyle = { resize: "none" };', idx)
        self.assertNotIn('outline: "none"', idx[idx.index("function NoteEditor"):idx.index("function UpdateRow")])

        # R4-4: separate Add / Edit labels when not editing
        self.assertIn('text((note || controls) ? "note_edit" : "note_add")', idx)
        self.assertIn('t((note || controls) ? "resume_note_edit" : "resume_note_add")', idx)
        for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
            self.assertIn("note_add:", pcs)
            self.assertIn("note_edit:", pcs)

        # R4-5: dedicated profile_changed error branch and 7-lang translations
        self.assertIn('r?.error === "profile_changed"', idx)
        self.assertEqual(idx.count("profile_changed:"), 7)

        # R4-6: Ukrainian grammar ("Нотатка" / "Моя нотатка", not "Нотаток" / "Мій нотаток")
        self.assertIn('resume_note_label: "Моя нотатка"', idx)
        self.assertIn("resume_notes:'Нотатка'", pcs)
        self.assertIn('"resume_note_label": "Моя нотатка"', ui_i18n)
        self.assertNotIn("Мій нотаток", idx)
        self.assertNotIn("Мій нотаток", ui_i18n)

    def test_r4_7_nul_path_permission_error_and_name_surrogate_reparse_bit(self):
        from ddsaves import _common, _engines, crash_bandicoot, silent_hill_f
        import profile_sync

        with tempfile.TemporaryDirectory(prefix="r4_7_t_") as td:
            nul_str = td + os.sep + "bad\x00save.sav"
            self.assertTrue(_common.is_unsafe_path(nul_str))
            self.assertTrue(_common.is_unsafe_path(Path(nul_str)))
            # Readers must never leak ValueError: embedded null character
            for reader in (crash_bandicoot, silent_hill_f):
                res = reader.read(nul_str)
                self.assertIsInstance(res, dict)
                self.assertEqual(res["facts"], [])

            # PermissionError on lstat must fail CLOSED (unsafe -> True)
            probe = Path(td) / "locked.sav"
            probe.write_bytes(b"ok")
            orig_lstat = Path.lstat
            with mock.patch.object(
                Path,
                "lstat",
                lambda p: (_ for _ in ()).throw(PermissionError("denied")) if p == probe else orig_lstat(p),
            ):
                self.assertTrue(_common.is_unsafe_path(probe))

        # Name-surrogate bit 0x20000000 blocks WSL LX_SYMLINK (0xA000001D), allows OneDrive (0x9000101A)
        lx_symlink = types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0x400, st_reparse_tag=0xA000001D)
        onedrive = types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0x400, st_reparse_tag=0x9000101A)
        self.assertTrue(_common._stat_is_link(lx_symlink))
        self.assertFalse(_common._stat_is_link(onedrive))
        self.assertTrue(_engines._linked(lx_symlink))
        self.assertFalse(_engines._linked(onedrive))
        with tempfile.TemporaryDirectory(prefix="r4_7_ps_") as td:
            p = Path(td) / "x"
            p.write_bytes(b"1")
            with mock.patch.object(Path, "lstat", return_value=lx_symlink):
                self.assertTrue(profile_sync._is_link_or_junction(p))
            with mock.patch.object(Path, "lstat", return_value=onedrive):
                self.assertFalse(profile_sync._is_link_or_junction(p))

    def test_r4_7_nrbf_diamond_backref_and_large_legal_graphs(self):
        from ddsaves import _nrbf

        # 1. 28-level exponential diamond with back-reference to root (0) -> rejected fast (< 50 ms)
        #    by expanded tree size cap (R6-Bug 1), while a bounded 10-level diamond resolves & serializes
        r = _nrbf.Reader(b"")
        r.objects[28] = {"back": {"__ref__": 0}, "leaf": 7}
        for k in range(27, 0, -1):
            r.objects[k] = [{"__ref__": k + 1}, {"__ref__": k + 1}]
        r.objects[0] = {"start": {"__ref__": 1}}
        t0 = time.perf_counter()
        with self.assertRaises(ValueError) as ctx_dag:
            r.resolve({"__ref__": 0})
        self.assertLess((time.perf_counter() - t0) * 1000, 50.0)
        self.assertIn("tree size limit", str(ctx_dag.exception))

        r_ok = _nrbf.Reader(b"")
        r_ok.objects[10] = {"back": {"__ref__": 0}, "leaf": 7}
        for k in range(9, 0, -1):
            r_ok.objects[k] = [{"__ref__": k + 1}, {"__ref__": k + 1}]
        r_ok.objects[0] = {"start": {"__ref__": 1}}
        out = r_ok.resolve({"__ref__": 0})
        self.assertIsInstance(out["start"], list)
        self.assertEqual(out["start"][0][0][0][0][0][0][0][0][0]["back"], {"__cycle__": 0})

        # 2. 40,000 child objects with parent -> root (oid=1) must succeed cleanly
        r2 = _nrbf.Reader(b"")
        r2.objects[1] = {"children": [{"__ref__": i} for i in range(2, 40002)]}
        for i in range(2, 40002):
            r2.objects[i] = {"parent": {"__ref__": 1}, "id": i}
        out2 = r2.resolve({"__ref__": 1})
        self.assertEqual(len(out2["children"]), 40000)
        self.assertEqual(out2["children"][0]["parent"], {"__cycle__": 1})

        # 3. 210,000 flat small objects must succeed cleanly
        r3 = _nrbf.Reader(b"")
        r3.objects[1] = [{"__ref__": i} for i in range(2, 210002)]
        for i in range(2, 210002):
            r3.objects[i] = {"v": i}
        out3 = r3.resolve({"__ref__": 1})
        self.assertEqual(len(out3), 210000)
        self.assertEqual(out3[-1], {"v": 210001})

    def test_pc_error_sanitizers_never_leak_oserror_paths(self):
        pc_dir = ROOT / "pc"
        if str(pc_dir) not in sys.path:
            sys.path.insert(0, str(pc_dir))
        import public_customization
        import public_update

        with tempfile.TemporaryDirectory(prefix="SECRET_PRIVATE_ROOT_") as td:
            err = PermissionError(13, "Permission denied", str(Path(td) / "file.bin"))
            c_msg = public_customization._safe_err(err)
            u_msg = public_update._safe_error_text(err)
            self.assertNotIn("SECRET_PRIVATE_ROOT_", c_msg)
            self.assertNotIn("file.bin", c_msg)
            self.assertNotIn("SECRET_PRIVATE_ROOT_", u_msg)
            self.assertNotIn("file.bin", u_msg)
        self.assertIn("bad value", public_customization._safe_err(ValueError("bad value")))
        self.assertIn("bad update", public_update._safe_error_text(RuntimeError("bad update")))

    def test_r5_bug3_nrbf_intersecting_cycles_depth_bypass_and_self_loop_bomb(self):
        from ddsaves import _nrbf

        # 1. PROBE_A1: intersecting cycles 1 -> (a=2, b=4), 2 -> 3 -> 4 -> 2
        #    Branch b (1 -> 4 -> 2 -> 3 -> 4) MUST report {'__cycle__': 4}, NOT cached {'__cycle__': 2}!
        r1 = _nrbf.Reader(b"")
        r1.objects = {
            1: {"a": {"__ref__": 2}, "b": {"__ref__": 4}},
            2: {"n": {"__ref__": 3}},
            3: {"n": {"__ref__": 4}},
            4: {"n": {"__ref__": 2}},
        }
        out1 = r1.resolve({"__ref__": 1})
        self.assertEqual(out1["a"]["n"]["n"]["n"], {"__cycle__": 2})
        self.assertEqual(out1["b"]["n"]["n"]["n"], {"__cycle__": 4})

        # 2. PROBE_A2: acyclic cached-chain stitching MUST NOT bypass _MAX_DEPTH = 64
        #    Build a cached chain of height 25 and stitch 4 blocks -> depth 100 > 64.
        r2 = _nrbf.Reader(b"")
        # Chain 100..124 (25 dicts deep)
        r2.objects[124] = {"leaf": 1}
        for i in range(123, 99, -1):
            r2.objects[i] = {"next": {"__ref__": i + 1}}
        # Pre-warm cache for oid 100 at shallow depth, then attach it at depth 45 (45 + 25 = 70 > 64)
        r2.objects[245] = {"tail": {"__ref__": 100}}
        for i in range(244, 199, -1):
            r2.objects[i] = {"next": {"__ref__": i + 1}}
        r2.objects[1] = {"warm": {"__ref__": 100}, "deep": {"__ref__": 200}}
        with self.assertRaises(ValueError) as ctx:
            r2.resolve({"__ref__": 1})
        self.assertIn("depth limit", str(ctx.exception))

        # 3. Bounded 12-level self-loop diamond resolves fast, accurately, and is JSON-serializable
        r3_ok = _nrbf.Reader(b"")
        r3_ok.objects[12] = {"self": {"__ref__": 12}, "end": True}
        for k in range(11, 0, -1):
            r3_ok.objects[k] = {"l": {"__ref__": k + 1}, "r": {"__ref__": k + 1}, "self": {"__ref__": k}}
        t0 = time.perf_counter()
        out3 = r3_ok.resolve({"__ref__": 1})
        self.assertLess((time.perf_counter() - t0) * 1000.0, 50.0)
        self.assertEqual(out3["self"], {"__cycle__": 1})
        self.assertEqual(out3["l"]["self"], {"__cycle__": 2})
        self.assertEqual(out3["r"]["self"], {"__cycle__": 2})
        import json
        serialized = json.dumps(out3)
        self.assertGreater(len(serialized), 1000)

        # 4. Exponential 26-level self-loop DAG bomb (2^26 logical nodes) MUST reject fast (< 50 ms)
        #    with expanded tree size limit so json.dumps/deepcopy can never MemoryError (R6-Bug 1)
        r3_bomb = _nrbf.Reader(b"")
        r3_bomb.objects[26] = {"self": {"__ref__": 26}, "end": True}
        for k in range(25, 0, -1):
            r3_bomb.objects[k] = {"l": {"__ref__": k + 1}, "r": {"__ref__": k + 1}, "self": {"__ref__": k}}
        t0 = time.perf_counter()
        with self.assertRaises(ValueError) as ctx_bomb:
            r3_bomb.resolve({"__ref__": 1})
        self.assertLess((time.perf_counter() - t0) * 1000.0, 50.0)
        self.assertIn("tree size limit", str(ctx_bomb.exception))

        # 5. Bounded 12-level diamond with 2-node cycles resolves accurately and fast
        r4 = _nrbf.Reader(b"")
        r4.objects[12] = {"up": {"__ref__": 11}, "v": 12}
        for k in range(11, 1, -1):
            r4.objects[k] = {"l": {"__ref__": k + 1}, "r": {"__ref__": k + 1}, "up": {"__ref__": k - 1}}
        r4.objects[1] = {"l": {"__ref__": 2}, "r": {"__ref__": 2}}
        t0 = time.perf_counter()
        out4 = r4.resolve({"__ref__": 1})
        self.assertLess((time.perf_counter() - t0) * 1000.0, 50.0)
        self.assertEqual(out4["l"]["up"], {"__cycle__": 1})
        self.assertEqual(out4["r"]["l"]["up"], {"__cycle__": 2})

        # 6. Binary _nrbf.decode() registers r.root in seen so root self-cycle returns {'__cycle__': 1}
        #    at the very first hop (R6-Bug 1)
        import base64, struct
        def _lstr(s: str) -> bytes:
            b = s.encode("utf-8")
            return bytes([len(b)]) + b
        # SerializedStreamHeader (0): root=1, header=-1, major=1, minor=0
        # SystemClassWithMembersAndTypes (4): oid=1, name="Node", members=["s"], types=[Object(2)]
        # MemberReference (9): idref=1 (root self-reference!)
        # MessageEnd (11)
        stream = (
            b"\x00" + struct.pack("<iiii", 1, -1, 1, 0)
            + b"\x04" + struct.pack("<i", 1) + _lstr("Node") + struct.pack("<i", 1) + _lstr("s") + b"\x02"
            + b"\x09" + struct.pack("<i", 1)
            + b"\x0b"
        )
        decoded_root = _nrbf.decode(b"Binary" + base64.b64encode(stream))
        self.assertEqual(decoded_root["s"], {"__cycle__": 1})

    def test_r5_bug5_sm2_dat1_selective_bounds_and_tail_validation(self):
        import struct
        from ddsaves import _sm2_dat1

        NAMES_OFF = 16 + 12  # 16-byte header + 1x12-byte section entry

        def _build_dat1(section_payload: bytes, names: bytes) -> bytes:
            payload_off = (NAMES_OFF + len(names) + 3) & ~3
            pad = b"\x00" * (payload_off - (NAMES_OFF + len(names)))
            total = payload_off + len(section_payload)
            hdr = struct.pack("<IIIHH", _sm2_dat1.MAGIC, 9, total, 1, 0)
            entry = struct.pack("<III", 0x11223344, payload_off, len(section_payload))
            return hdr + entry + names + pad + section_payload

        def _make_obj(fields: list[tuple[int, tuple[int, int], bytes]], tail: bytes = b"") -> bytes:
            cnt = len(fields)
            descs = b"".join(struct.pack("<IHBB", 0, fl, 0, kd) for _, (fl, kd), _ in fields)
            noffs = struct.pack(f"<{cnt}I", *(no for no, _, _ in fields)) if cnt else b""
            body = descs + noffs
            if len(body) & 3:
                body += b"\x00" * (4 - (len(body) & 3))
            body += b"".join(val for _, _, val in fields) + tail
            return struct.pack("<IIII", 0, _sm2_dat1.OBJ_MARK, cnt, len(body)) + body

        # 1. PROBE_B: OOB primitive array (4000 x u32 = 16000 B inside tiny object) before Systems
        names = b"BadArr\x00Systems\x00"
        oob_obj = _make_obj([(NAMES_OFF, ((4000 << 4) | 1, 2), b"\x00" * 4)])
        bad_dat1 = _build_dat1(oob_obj, names)
        with self.assertRaises(ValueError) as ctx_full:
            _sm2_dat1.save_systems(bad_dat1)
        with self.assertRaises(ValueError) as ctx_sel:
            _sm2_dat1.save_systems(bad_dat1, only={"SaveFile"})
        self.assertIn("truncated value", str(ctx_full.exception))
        self.assertIn("truncated value", str(ctx_sel.exception))

        # 2. Valid minimal DAT1 with Systems -> both full and selective return identical dict
        names2 = b"Systems\x00Sys0\x00SaveName\x00SaveData\x00Obj\x00Val\x00"
        off_systems = NAMES_OFF + 0
        off_sys0 = NAMES_OFF + names2.index(b"Sys0\x00")
        off_savename = NAMES_OFF + names2.index(b"SaveName\x00")
        off_savedata = NAMES_OFF + names2.index(b"SaveData\x00")
        off_obj = NAMES_OFF + names2.index(b"Obj\x00")
        off_val = NAMES_OFF + names2.index(b"Val\x00")

        def _ddl_str(s: str) -> bytes:
            raw = s.encode("utf-8")
            padded = ((len(raw) + 4) & ~3)
            return struct.pack("<IIII", len(raw), 0, 0, 0) + raw + b"\x00" * (padded - len(raw))

        inner_obj = _make_obj([(off_val, (1 << 4, 2), struct.pack("<I", 42))])
        save_data_obj = _make_obj([(off_obj, (1 << 4, 13), inner_obj)])
        sys0_entry = _make_obj([
            (off_savename, (1 << 4, 10), _ddl_str("SaveFile")),
            (off_savedata, (1 << 4, 13), save_data_obj),
        ])
        systems_obj = _make_obj([(off_sys0, (1 << 4, 13), sys0_entry)])
        root_obj = _make_obj([(off_systems, (1 << 4, 13), systems_obj)])
        good_dat1 = _build_dat1(root_obj, names2)
        self.assertEqual(_sm2_dat1.save_systems(good_dat1), {"SaveFile": {"Val": 42}})
        self.assertEqual(_sm2_dat1.save_systems(good_dat1, only={"SaveFile"}), {"SaveFile": {"Val": 42}})
        self.assertEqual(_sm2_dat1.save_systems(good_dat1, only={"Other"}), {})

        # 3. Nonzero DDL tail at root, Systems, and entry levels -> both full and selective MUST raise ValueError
        bad_root = _build_dat1(_make_obj([(off_systems, (1 << 4, 13), systems_obj)], tail=b"\x01\x00\x00\x00"), names2)
        bad_sys = _build_dat1(_make_obj([(off_systems, (1 << 4, 13), _make_obj([(off_sys0, (1 << 4, 13), sys0_entry)], tail=b"\x01\x00\x00\x00"))]), names2)
        bad_ent_inner = _make_obj([
            (off_savename, (1 << 4, 10), _ddl_str("SaveFile")),
            (off_savedata, (1 << 4, 13), save_data_obj),
        ], tail=b"\x01\x00\x00\x00")
        bad_ent = _build_dat1(_make_obj([(off_systems, (1 << 4, 13), _make_obj([(off_sys0, (1 << 4, 13), bad_ent_inner)]))]), names2)
        for blob in (bad_root, bad_sys, bad_ent):
            with self.assertRaises(ValueError):
                _sm2_dat1.save_systems(blob)
            with self.assertRaises(ValueError):
                _sm2_dat1.save_systems(blob, only={"SaveFile"})
            with self.assertRaises(ValueError):
                _sm2_dat1.save_systems(blob, only={"Other"})

        # 4. Duplicate field name in Systems -> both full and selective raise ValueError
        dup_sys = _build_dat1(_make_obj([(off_systems, (1 << 4, 13), _make_obj([
            (off_sys0, (1 << 4, 13), sys0_entry),
            (off_sys0, (1 << 4, 13), sys0_entry),
        ]))]), names2)
        with self.assertRaises(ValueError):
            _sm2_dat1.save_systems(dup_sys)
        with self.assertRaises(ValueError):
            _sm2_dat1.save_systems(dup_sys, only={"SaveFile"})


if __name__ == "__main__":
    unittest.main()
