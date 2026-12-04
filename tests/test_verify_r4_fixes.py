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

        # 1. 28-level diamond with back-reference to root (0) -> O(N), < 200 ms
        r = _nrbf.Reader(b"")
        r.objects[28] = {"back": {"__ref__": 0}, "leaf": 7}
        for k in range(27, 0, -1):
            r.objects[k] = [{"__ref__": k + 1}, {"__ref__": k + 1}]
        r.objects[0] = {"start": {"__ref__": 1}}
        t0 = time.perf_counter()
        out = r.resolve({"__ref__": 0})
        self.assertLess((time.perf_counter() - t0) * 1000, 200.0)
        self.assertIsInstance(out["start"], list)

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


if __name__ == "__main__":
    unittest.main()
