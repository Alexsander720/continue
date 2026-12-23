"""Regression tests for all 8 bugs identified in VERIFY_CONTINUE.md (Circle 3 verification)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
PLUGIN_DIR = ROOT / "plugin"
TOOLS_DIR = ROOT / "tools"
for p in (PY_MODULES, PLUGIN_DIR, TOOLS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


class VerifyR3FixesTests(unittest.TestCase):
    def test_r3_1_nrbf_missing_header_dag_bomb_and_nesting(self):
        from ddsaves import _nrbf, sally_face

        # 1. Exact 17-byte reproducer without SerializationHeaderRecord (typ=0): must NOT raise AttributeError
        with tempfile.TemporaryDirectory(prefix="r3_nrbf_") as td:
            sav = Path(td) / "SallyFaceGameSave_0.save"
            sav.write_bytes(b"BinaryCgs=||Cgs=")
            res = sally_face.read(Path(td))
            self.assertIsInstance(res, dict)
            self.assertEqual(res["facts"], [])

        # 2. 28-level diamond DAG bomb (2^28 virtual paths) must fail fast in O(N) (<0.2s)
        #    before downstream json.dumps()/deepcopy() can hit MemoryError (R6-Bug 1),
        #    while a bounded legal diamond still resolves and serializes cleanly.
        r = _nrbf.Reader(b"")
        r.objects[28] = {"leaf": 42}
        for k in range(27, -1, -1):
            r.objects[k] = [{"__ref__": k + 1}, {"__ref__": k + 1}]
        t0 = time.perf_counter()
        with self.assertRaisesRegex(ValueError, "expanded tree size limit"):
            r.resolve({"__ref__": 0})
        elapsed_ms = (time.perf_counter() - t0) * 1000
        self.assertLess(elapsed_ms, 200.0)

        r_ok = _nrbf.Reader(b"")
        r_ok.objects[10] = {"leaf": 42}
        for k in range(9, -1, -1):
            r_ok.objects[k] = [{"__ref__": k + 1}, {"__ref__": k + 1}]
        t0 = time.perf_counter()
        resolved = r_ok.resolve({"__ref__": 0})
        elapsed_ms = (time.perf_counter() - t0) * 1000
        self.assertLess(elapsed_ms, 200.0)
        self.assertIsInstance(resolved, list)
        self.assertEqual(len(resolved), 2)
        self.assertIn('"leaf": 42', json.dumps(resolved))

        # 3. Cycles still return {'__cycle__': oid} cleanly
        cyc = _nrbf.Reader(b"")
        cyc.objects[1] = {"next": {"__ref__": 2}}
        cyc.objects[2] = {"back": {"__ref__": 1}}
        out = cyc.resolve({"__ref__": 1})
        self.assertEqual(out, {"next": {"back": {"__cycle__": 1}}})

        # 4. 200 nested ArraySingleObject (typ=16) must raise ValueError, NOT RecursionError
        nested = b"".join(bytes([16]) + struct.pack("<ii", i + 1, 1) for i in range(200))
        with self.assertRaises(ValueError):
            _nrbf.Reader(nested).record()

        # 5. Missing class metadata (typ=1) and missing ref raise ValueError
        bad_cls = bytes([1]) + struct.pack("<ii", 1, 999)
        with self.assertRaises(ValueError):
            _nrbf.Reader(bad_cls).record()
        with self.assertRaises(ValueError):
            _nrbf.Reader(b"").resolve({"__ref__": 999})

        # 6. VERIFY-R7 Bug #1: legal large primitive arrays (byte[999_999] and byte[1_000_000])
        #    MUST decode cleanly, while repeated DAG amplification of a large primitive array MUST still fail fast.
        import base64
        for count in (999_999, 1_000_000):
            stream = (
                bytes([0]) + struct.pack("<iiii", 1, -1, 1, 0)  # SerializationHeaderRecord (rootId=1)
                + bytes([15]) + struct.pack("<ii", 1, count) + bytes([2]) + (b"\x2a" * count)  # ArraySinglePrimitive byte[]
                + bytes([11])  # MessageEnd
            )
            out_arr = _nrbf.decode(b"Binary" + base64.b64encode(stream))
            self.assertEqual(len(out_arr), count)
            self.assertEqual(out_arr[0], 0x2A)
            self.assertEqual(out_arr[-1], 0x2A)

        # Repeated DAG amplification of a 500_000-byte primitive array 4 times (> 1_000_000) MUST still be rejected
        amp = _nrbf.Reader(b"")
        amp.objects[1] = [{"__ref__": 2}, {"__ref__": 2}, {"__ref__": 2}, {"__ref__": 2}]
        amp.objects[2] = [0] * 500_000
        amp._prim_array_oids.add(2)
        with self.assertRaisesRegex(ValueError, "expanded tree size limit"):
            amp.resolve({"__ref__": 1})

        # 7. VERIFY-R8 Bug #7: BinaryArray (typ=7) huge rank or overflowing dims MUST fail fast (no BigInt CPU-DoS)
        huge_rank = bytes([7]) + struct.pack("<iBi", 1, 0, 25000) + struct.pack("<i", 1_000_000) * 64
        t0 = time.perf_counter()
        with self.assertRaisesRegex(ValueError, "NRBF array rank"):
            _nrbf.Reader(huge_rank).record()
        self.assertLess((time.perf_counter() - t0) * 1000, 50.0)

        overflow_dims = bytes([7]) + struct.pack("<iBiiii", 1, 0, 3, 1_000_000, 1_000_000, 0) + bytes([0, 2])
        with self.assertRaisesRegex(ValueError, "NRBF array size"):
            _nrbf.Reader(overflow_dims).record()

    def test_r3_2_pc_prelude_navigate_to_external_web(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        prelude = (ROOT / "pc" / "bp_prelude.js").read_text(encoding="utf-8")
        self.assertIn("NavigateToExternalWeb", prelude)
        script = r"""
const fs = require('fs');
const vm = require('vm');
const calls = [];
const fakeFocusable = function(p) { const{"flow-children":a,"onActivate":b,"onCancel":c,"focusClassName":d,"focusWithinClassName":e}=p; return [a,b,c,d,e]; };
const reqFn = Object.assign(id => ({ Focusable: fakeFocusable }), { m: { f1: () => {} }, c: {} });
const sandbox = {
  window: {
    SteamClient: { URL: { ExecuteSteamURL: u => calls.push(u) } },
    SP_REACT: {},
    SP_JSX: {},
    webpackChunksteamui: [],
  },
  setTimeout,
  clearTimeout,
};
sandbox.globalThis = sandbox;
sandbox.window.webpackChunksteamui.push = ([, , fn]) => fn(reqFn);
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), sandbox);
const nav = sandbox.window.DFL.Navigation;
if (typeof nav.NavigateToExternalWeb !== 'function') throw new Error('missing fn');
nav.NavigateToExternalWeb('https://www.steamgriddb.com/profile/preferences/api');
nav.NavigateToExternalWeb('javascript:alert(1)');
nav.NavigateToExternalWeb('http://insecure.example');
nav.NavigateToExternalWeb(null);
if (calls.length !== 1 || calls[0] !== 'steam://openurl/https://www.steamgriddb.com/profile/preferences/api') {
  throw new Error('unexpected calls: ' + JSON.stringify(calls));
}
"""
        proc = subprocess.run(
            [node, "-e", script, str(ROOT / "pc" / "bp_prelude.js")],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_r3_3_profile_sync_ntfs_over_64_onedrive_order_and_toctou(self):
        import profile_sync
        import resume_notes as rn

        with tempfile.TemporaryDirectory(prefix="r3_sync_") as td:
            root = Path(td)
            home = root / "home"
            downloads = home / "Downloads"
            downloads.mkdir(parents=True)
            data_dir = root / "data"
            data_dir.mkdir()

            # 1. Create 70 profiles in chronological filename order (NTFS returns sorted ascending)
            for i in range(1, 71):
                p = downloads / f"continue-profile-20261204-{i:06d}.json"
                payload = {
                    "schema": 1,
                    "exported_at": 1700000000 + i,
                    "resume_notes": {"413150": {"note": f"Stage #{i}", "controls": "", "updated_at": 1700000000 + i}},
                    "card_layout": {},
                }
                p.write_text(json.dumps(payload), encoding="utf-8")
                os.utime(p, (1700000000 + i, 1700000000 + i))

            preview = profile_sync.import_latest_profile_from_downloads(data_dir, mode="merge", dry_run=True, home=home)
            self.assertTrue(preview["ok"])
            self.assertEqual(preview["filename"], "continue-profile-20261204-000070.json")
            self.assertIn("sha256", preview)

            # 2. TOCTOU: mutate file #70 between preview and apply -> must refuse with profile_changed
            p70 = downloads / "continue-profile-20261204-000070.json"
            tampered = {
                "schema": 1,
                "exported_at": 1700009999,
                "resume_notes": {"413150": {"note": "TAMPERED", "controls": "", "updated_at": 1700009999}},
                "card_layout": {},
            }
            p70.write_text(json.dumps(tampered), encoding="utf-8")
            os.utime(p70, (1700009999, 1700009999))
            rejected = profile_sync.import_latest_profile_from_downloads(
                data_dir, mode="merge", dry_run=False, home=home, expected_sha256=preview["sha256"]
            )
            self.assertFalse(rejected["ok"])
            self.assertEqual(rejected["error"], "profile_changed")
            self.assertIsNone(rn.ResumeNotes(str(data_dir / "resume_notes.json")).get("413150"))

            # 3. Re-preview and apply with matching sha256 -> succeeds
            preview2 = profile_sync.import_latest_profile_from_downloads(data_dir, mode="merge", dry_run=True, home=home)
            applied = profile_sync.import_latest_profile_from_downloads(
                data_dir, mode="merge", dry_run=False, home=home, expected_sha256=preview2["sha256"]
            )
            self.assertTrue(applied["ok"])
            self.assertEqual(rn.ResumeNotes(str(data_dir / "resume_notes.json")).get("413150"), "TAMPERED")

            # 4. Windows Known Folder (e.g., OneDrive\Desktop) prioritized BEFORE base/Desktop
            if sys.platform == "win32":
                od_desktop = home / "CloudSync" / "Desktop"
                od_desktop.mkdir(parents=True)
                local_desktop = home / "Desktop"
                local_desktop.mkdir(parents=True)
                import tester_report
                with mock.patch.object(
                    tester_report,
                    "windows_known_folder",
                    side_effect=lambda guid: od_desktop if guid.startswith("B4BFCC3A") else None,
                ):
                    dirs = profile_sync.default_exchange_dirs(home=home)
                    self.assertEqual(dirs[0], ("Desktop", od_desktop))

    def test_r3_4_r3_5_pc_settings_note_editor_universal_toggle_and_css(self):
        pc_settings = (ROOT / "pc" / "bp_public_settings.js").read_text(encoding="utf-8")
        pc_suffix = (ROOT / "pc" / "bp_suffix.js").read_text(encoding="utf-8")
        index_js = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")

        # R3-4: NoteEditor + universal_steam_facts wired into PcSettings; sourceListeners fired on import & note save
        self.assertIn("NoteEditor,{key:'note-'+appid,appid,pcStyle:true,text:psText}", pc_settings)
        self.assertIn("psText('universal_steam_facts')", pc_settings)
        self.assertIn("import_latest_profile\", \"merge\", false, expectedSha", index_js)
        self.assertIn("sourceListeners.forEach(f => { try { f(null); } catch {} });", index_js)
        self.assertIn("sourceListeners.forEach(f => { try { f(targetAppid); } catch {} });", index_js)

        # R3-5: the dialog keeps its border inside its width & dark styling on .cps textarea
        self.assertIn(".cps{width:100%;box-sizing:border-box;", pc_settings)
        self.assertNotIn("continue-pc-control", pc_suffix)   # the shared controls use the look of the settings
        self.assertIn(".cps textarea", pc_settings)
        self.assertIn('.cps input[type="password"]', pc_settings)

    def test_r3_6_site_hides_music_button_and_skips_404_head_by_default(self):
        html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        data_js = (ROOT / "site" / "data.js").read_text(encoding="utf-8")
        app_js = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="musicBtn" aria-pressed="false" hidden', html)
        self.assertIn("const THEME_MUSIC_BUNDLED = false;", data_js)
        self.assertIn("THEME_MUSIC_BUNDLED === true", app_js)

    def test_r3_7_zip_lf_normalization_and_settings_write_error_sanitized(self):
        import build_deck_zip
        self.assertEqual(build_deck_zip._normalize_entry_bytes("Continue/a.py", b"a\r\nb\r\n"), b"a\nb\n")
        self.assertEqual(build_deck_zip._normalize_entry_bytes("Continue/LICENSE", b"MIT\r\n"), b"MIT\n")
        # Binary files MUST NOT be altered
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\r\n"
        self.assertEqual(build_deck_zip._normalize_entry_bytes("Continue/icon.png", png_bytes), png_bytes)

        # plugin/main.py:219 must NOT leak OS path in write_error
        main_src = (ROOT / "plugin" / "main.py").read_text(encoding="utf-8")
        self.assertNotIn('s["write_error"] = f"{type(e).__name__}: {e}"', main_src)
        self.assertIn('s["write_error"] = e.strerror or type(e).__name__', main_src)


if __name__ == "__main__":
    unittest.main()
