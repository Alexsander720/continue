"""Regression tests closing all 8 VERIFY_CONTINUE findings (SSL, CSRF, readers, PC UI/i18n, site UX)."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import sqlite3
import ssl
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))


def _load_module(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class VerifyR2FixesTests(unittest.TestCase):
    def test_bug1_ssl_without_certifi_or_debian_bundle_never_raises(self):
        old_decky = sys.modules.get("decky")
        old_hltb = sys.modules.get("hltb")
        sys.modules["decky"] = types.SimpleNamespace(
            DECKY_PLUGIN_RUNTIME_DIR=str(ROOT),
            logger=types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None),
        )
        sys.modules["hltb"] = types.SimpleNamespace(HLTB=lambda *a, **k: None)
        try:
            main = _load_module("verify_main_ssl", "plugin/main.py")
            with mock.patch.dict(sys.modules, {"certifi": None}), \
                 mock.patch("os.path.isfile", return_value=False):
                ctx = main.Plugin._ssl()
                self.assertIsInstance(ctx, ssl.SSLContext)
        finally:
            if old_decky is None:
                sys.modules.pop("decky", None)
            else:
                sys.modules["decky"] = old_decky
            if old_hltb is None:
                sys.modules.pop("hltb", None)
            else:
                sys.modules["hltb"] = old_hltb

    def test_bug2_media_handler_blocks_cross_site_csrf_and_startup_race(self):
        bp = _load_module("verify_bp_csrf", "pc/gamehub_bp.py")

        def make_handler(path: str, headers: dict, body: bytes = b"{}", with_backend: bool = True):
            server = types.SimpleNamespace(server_port=8793, notes=mock.Mock(), token="tok", stop_event=mock.Mock())
            if with_backend:
                server.backend = types.SimpleNamespace(call=mock.Mock(return_value={"ok": True}))
            return types.SimpleNamespace(
                path=path,
                headers=headers,
                rfile=io.BytesIO(body),
                wfile=io.BytesIO(),
                server=server,
                _card_layout_request=lambda **kw: bp.MediaHandler._card_layout_request(h, **kw),
                send_error=mock.Mock(),
                send_response=mock.Mock(),
                send_header=mock.Mock(),
                end_headers=mock.Mock(),
            )

        # Cross-site Origin on /api/note -> 403
        h = make_handler("/api/note/1091500", {"Origin": "https://evil.example", "Content-Length": "14"}, b'{"note":"pwn"}')
        bp.MediaHandler.do_POST(h)
        h.send_error.assert_called_once()
        self.assertEqual(h.send_error.call_args[0][0], 403)
        h.server.notes.set_entry.assert_not_called()

        # Sec-Fetch-Site: cross-site on /api/card_layout -> 403
        h = make_handler("/api/card_layout/1091500", {"Sec-Fetch-Site": "cross-site", "Content-Length": "2"}, b"{}")
        bp.MediaHandler.do_POST(h)
        h.send_error.assert_called_once()
        self.assertEqual(h.send_error.call_args[0][0], 403)
        h.server.backend.call.assert_not_called()

        # Trusted Steam loopback Origin -> 200
        h = make_handler("/api/card_layout/1091500", {"Origin": "https://steamloopback.host", "Content-Length": "2"}, b"{}")
        bp.MediaHandler.do_POST(h)
        h.send_response.assert_called_once_with(200)

        # Startup race: backend not yet attached -> 503 (never AttributeError)
        h = make_handler("/api/card_layout/1091500", {"Content-Length": "2"}, b"{}", with_backend=False)
        bp.MediaHandler.do_POST(h)
        h.send_error.assert_called_once_with(503)

        # Non-dict JSON payload on /api/card_layout -> 400
        h = make_handler("/api/card_layout/1091500", {"Content-Length": "2"}, b"[]", with_backend=True)
        bp.MediaHandler.do_POST(h)
        h.send_error.assert_called_once_with(400)

    def test_bug3_spider_man_2_empty_graph_and_dat1_bounds(self):
        from ddsaves import spider_man_2, _sm2_dat1

        # DAT1 node() bounds check before indexing b[p] / _U32(b, p)
        d = _sm2_dat1.Dat1.__new__(_sm2_dat1.Dat1)
        d.b = b"\x00" * 4
        with self.assertRaises(ValueError):
            d.node(15, 4, 4, 0)  # bool at bound
        with self.assertRaises(ValueError):
            d.node(10, 0, 8, 0)  # string header truncated (< 16 bytes)

        # spider_man_2.read() with empty GraphDataTable -> clean empty() (no StopIteration)
        with tempfile.TemporaryDirectory(prefix="sm2_fix_") as td:
            sav = Path(td) / "slot0-s.save"
            sav.write_bytes(b"placeholder")
            fake_systems = {
                "ObjectiveSystem": {"SystemData": {"Obj": {}}, "GraphDataTable": {}},
                "CollectibleSystemGame": {"TypeSaveData": {}},
                "HeroSystem": {},
                "SaveFile": {"GamePercent": 0.5},
                "DifficultySystem": {},
            }
            with mock.patch.object(spider_man_2, "save_systems", return_value=fake_systems):
                out = spider_man_2.read(sav)
            self.assertIsNone(out["place"])
            self.assertEqual(out["facts"], [])

    def test_bug3_hogwarts_legacy_dynamic_sqlite_int_cell_no_crash(self):
        from ddsaves import hogwarts_legacy

        with tempfile.TemporaryDirectory(prefix="hl_fix_") as td:
            db_path = Path(td) / "HL-00-00.sav"
            conn = sqlite3.connect(":memory:")
            conn.executescript("""
                CREATE TABLE MiscDataDynamic (DataOwner TEXT, DataName TEXT, DataValue);
                CREATE TABLE LocksDynamic (LockID);
                CREATE TABLE MissionDynamic (Type TEXT, MissionID, Text1);
                CREATE TABLE SphinxPuzzleDynamic (SphinxPuzzleGUID TEXT, EInteractiveState INT);
                CREATE TABLE CollectionDynamic (CategoryID TEXT, SubcategoryID TEXT, ItemID TEXT, ItemState TEXT);
                CREATE TABLE MapLocationDataDynamic (MapLocationID TEXT, State INT);
                CREATE TABLE InventoryDynamic (CharacterID TEXT, ItemID TEXT, HolderID TEXT, Count INT);
                INSERT INTO MiscDataDynamic VALUES ('Player', 'HouseID', 12345);
                INSERT INTO LocksDynamic VALUES (99999);
                INSERT INTO MissionDynamic VALUES ('FocusMission', 'M1', 54321);
            """)
            db_path.write_bytes(conn.serialize())
            conn.close()
            out = hogwarts_legacy.read(db_path)
            self.assertIsInstance(out, dict)
            self.assertIsNone(out["place"])

    def test_bug4_and_bug5_pc_ui_styles_play_labels_and_no_ru_error_hardcode(self):
        sfx = (ROOT / "pc" / "bp_suffix.js").read_text(encoding="utf-8")
        pcs = (ROOT / "pc" / "bp_public_settings.js").read_text(encoding="utf-8")
        ctl = (ROOT / "pc" / "bp_public_controls.js").read_text(encoding="utf-8")

        for label in ("Play", "Играть", "Грати", "Spielen", "Jugar", "Jogar", "开始游戏"):
            self.assertIn(f"'{label}'", sfx, f"Missing Steam Play button label {label!r}")
        self.assertIn("__pcSettingsStyle", pcs)
        self.assertIn(".cps input", pcs)
        self.assertNotIn('"не поставилось: "', ctl)
        self.assertNotIn('"не получилось: "', ctl)
        self.assertIn('t("pc_art_failed")', ctl)
        self.assertIn('t("pc_music_failed")', ctl)

    def test_bug6_and_bug7_site_guards(self):
        app_js = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "site" / "style.css").read_text(encoding="utf-8")
        self.assertIn("isContentEditable", app_js)
        self.assertIn("c.facts || []", app_js)
        self.assertIn(".catch(() => {})", app_js)
        self.assertIn(".cards2>*,.cards3>*,.grid>*{min-width:0}", css.split("@media (max-width:1060px)")[0])
        self.assertIn(".gh-fact-editable", css)


if __name__ == "__main__":
    unittest.main()
