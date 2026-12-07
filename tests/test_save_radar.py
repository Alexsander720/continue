"""Tests for Universal Save Radar, Zero-Code Auto-Reader & Read-Only Save Backup ZIP."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import sqlite3
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "plugin"
PY_MODULES = PLUGIN_DIR / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import community_readers  # noqa: E402
import save_radar  # noqa: E402
from ddsaves import _common  # noqa: E402


def _load_plugin_main(data_dir: Path):
    fake_decky = types.SimpleNamespace(
        DECKY_PLUGIN_RUNTIME_DIR=str(data_dir),
        DECKY_PLUGIN_SETTINGS_DIR=str(data_dir),
        DECKY_PLUGIN_DIR=str(PLUGIN_DIR),
        logger=logging.getLogger("test_save_radar_main"),
    )
    old_decky = sys.modules.get("decky")
    old_hltb = sys.modules.get("hltb")
    sys.modules["decky"] = fake_decky
    sys.modules["hltb"] = types.SimpleNamespace(HLTB=lambda *a, **k: None)
    try:
        spec = importlib.util.spec_from_file_location("test_sr_main", PLUGIN_DIR / "main.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.DATA = str(data_dir)
        return mod
    finally:
        if old_decky is None:
            sys.modules.pop("decky", None)
        else:
            sys.modules["decky"] = old_decky
        if old_hltb is None:
            sys.modules.pop("hltb", None)
        else:
            sys.modules["hltb"] = old_hltb


def _write_remotecache(app_dir: Path, appid: int, entries: list[tuple[str, int, int]]) -> None:
    lines = [f'"{appid}"', "{"]
    for rel, root_id, ts in entries:
        lines.extend([
            f'    "{rel}"',
            "    {",
            f'        "root"      "{root_id}"',
            f'        "localtime" "{ts}"',
            "    }",
        ])
    lines.append("}")
    (app_dir / "remotecache.vdf").write_text("\n".join(lines) + "\n", encoding="utf-8")


class SaveRadarTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_patch = mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"})
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()

    def test_vdf_discovery_json_diff_auto_reader_install_and_community_read(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            uid_dir = ud / "12345678"
            appid = 991234
            app_dir = uid_dir / str(appid)
            rem = app_dir / "remote"
            rem.mkdir(parents=True)

            save_file = rem / "slot0.json"
            stage1 = {
                "player": {
                    "level": 4,
                    "gold": 250,
                    "location": "Ashen Hamlet",
                    "quest": "Find the Bell",
                    "steam_id": "synthetic-account-token-1",
                },
                "settings": {"volume": 80, "resolution": "1920x1080"},
            }
            save_file.write_text(json.dumps(stage1), encoding="utf-8")
            t1 = 1_760_000_000
            os.utime(save_file, (t1, t1))
            _write_remotecache(app_dir, appid, [("slot0.json", 0, t1)])

            # Stage 1 observation: baseline recorded, auto_reader_ready is False
            r1 = save_radar.observe_save_radar(
                data_dir, appid, extra_userdata=[ud], last_played_ts=t1 + 3600, now=t1 + 4000
            )
            self.assertEqual(r1["save_files_count"], 1)
            self.assertEqual(r1["save_format"], "json")
            self.assertTrue(r1["backup_ready"])
            self.assertFalse(r1.get("auto_reader_ready"))
            self.assertEqual(r1.get("unsaved_play_minutes"), 60)
            # Zero absolute path or SteamID exposure in returned summary
            dumped1 = json.dumps(r1)
            self.assertNotIn("12345678", dumped1)
            self.assertNotIn(str(base), dumped1)

            # Stage 2 save update: level, gold, location, quest advance
            stage2 = {
                "player": {
                    "level": 7,
                    "gold": 910,
                    "location": "Sunken Citadel",
                    "quest": "Defeat the Warden",
                    "steam_id": "synthetic-account-token-1",
                },
                "settings": {"volume": 65, "resolution": "1920x1080"},
            }
            save_file.write_text(json.dumps(stage2), encoding="utf-8")
            t2 = t1 + 7200
            os.utime(save_file, (t2, t2))

            r2 = save_radar.observe_save_radar(
                data_dir, appid, extra_userdata=[ud], last_played_ts=t2 + 120, now=t2 + 300
            )
            self.assertTrue(r2["auto_reader_ready"])
            self.assertNotIn("unsaved_play_minutes", r2)
            preview = r2["discovered_preview"]
            keys = {p["key"] for p in preview}
            self.assertIn("player.level", keys)
            self.assertIn("player.gold", keys)
            self.assertIn("player.location", keys)
            self.assertIn("player.quest", keys)
            # Noise/identity fields must NEVER be discovered
            self.assertNotIn("player.steam_id", keys)
            self.assertNotIn("settings.volume", keys)

            # Build schema-valid spec and approve into community_readers
            spec = save_radar.build_auto_reader_spec(data_dir, appid, game_name="Test RPG")
            self.assertIsNotNone(spec)
            community_readers._schema(spec)
            self.assertEqual(spec["format"], "json")
            self.assertEqual(spec["root"], "remote")
            self.assertEqual(spec["place"]["path"], "player.location")
            self.assertEqual(spec["objective"]["path"], "player.quest")

            approved = save_radar.approve_auto_reader(data_dir, appid, game_name="Test RPG")
            self.assertTrue(approved["ok"])
            self.assertGreaterEqual(approved["facts_count"], 2)
            self.assertTrue(approved["has_place"])

            # Verify installed Community Reader actually reads the live save via community_readers!
            old_steam_roots = _common.steam_roots
            try:
                _common.steam_roots = lambda: [base]
                card = community_readers.read(appid, data_dir=data_dir)
            finally:
                _common.steam_roots = old_steam_roots
            self.assertIsNotNone(card)
            self.assertEqual(card["place"], "Sunken Citadel")
            self.assertEqual(card["objective"], "Defeat the Warden")
            fact_vals = {f["id"]: f["value"] for f in card["facts"]}
            self.assertEqual(fact_vals.get("level"), "7")
            self.assertEqual(fact_vals.get("gold"), "910")

            # Export shareable community reader JSON with selected_keys filter
            export_dir = base / "exports"
            export_dir.mkdir()
            exp_r = save_radar.export_auto_reader_file(
                data_dir, appid, selected_keys=["player.location", "player.level"], export_dir=export_dir
            )
            self.assertTrue(exp_r["ok"])
            exp_file = export_dir / exp_r["filename"]
            self.assertTrue(exp_file.is_file())
            exported_spec = json.loads(exp_file.read_text(encoding="utf-8"))
            community_readers._schema(exported_spec)
            self.assertEqual([f["id"] for f in exported_spec["facts"]], ["level"])

    def test_instant_multi_slot_diff_and_steamid_path_masking(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            uid_dir = ud / "12345678"
            appid = 992233
            app_dir = uid_dir / str(appid)
            # Numeric 17-digit folder segment simulating Steam Cloud SteamID64 subfolder
            acct_seg = "12345678901234567"
            slot_dir = app_dir / "remote" / "MyGame" / acct_seg
            slot_dir.mkdir(parents=True)
            s1 = slot_dir / "autosave1.json"
            s2 = slot_dir / "autosave2.json"
            s1.write_text(json.dumps({"level": 2, "gold": 100, "area": "Village"}), encoding="utf-8")
            s2.write_text(json.dumps({"level": 5, "gold": 480, "area": "Fortress"}), encoding="utf-8")
            os.utime(s1, (1_760_000_000, 1_760_000_000))
            os.utime(s2, (1_760_005_000, 1_760_005_000))

            # Single first-open scan MUST immediately prove changed fields across the 2 slots!
            r = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=1_760_006_000)
            self.assertTrue(r["auto_reader_ready"])
            self.assertTrue(r["instant_multi_slot"])
            self.assertEqual(r["save_files_count"], 2)
            self.assertNotIn(acct_seg, json.dumps(r))

            # Exported shareable reader masks numeric account segment to YOUR_STEAM_ID
            export_dir = base / "exports"
            export_dir.mkdir()
            exp = save_radar.export_auto_reader_file(data_dir, appid, export_dir=export_dir)
            self.assertTrue(exp["ok"])
            spec_txt = (export_dir / exp["filename"]).read_text(encoding="utf-8")
            self.assertNotIn(acct_seg, spec_txt)
            self.assertIn("YOUR_STEAM_ID", spec_txt)
            community_readers._schema(json.loads(spec_txt))

            # Backup ZIP also masks numeric account segment to 'user'
            bk = save_radar.export_save_backup(data_dir, appid, extra_userdata=[ud], export_dir=export_dir)
            self.assertTrue(bk["ok"])
            with zipfile.ZipFile(export_dir / bk["filename"]) as zf:
                all_names = "\n".join(zf.namelist())
                manifest_txt = zf.read("backup-manifest.json").decode("utf-8")
                self.assertNotIn(acct_seg, all_names)
                self.assertNotIn(acct_seg, manifest_txt)
                self.assertIn("/user/", all_names)

            # Verify declarative GVAS format is accepted by community_readers._schema
            gvas_spec = {
                "version": 1,
                "format": "gvas",
                "root": "localappdata",
                "path": "DemoUE/Saved/SaveGames/slot0.sav",
                "place": {"path": "LocationName"},
                "facts": [{"id": "level", "label": {"en": "Level"}, "path": "PlayerLevel"}],
            }
            community_readers._schema(gvas_spec)

    def test_universal_codecs_gzip_zlib_utf16_base64_zip_sqlite_and_backup_history(self) -> None:
        import base64
        import gzip
        import io
        import zlib

        # 1. gzip-compressed JSON
        gz_json = gzip.compress(json.dumps({"hero": {"level": 18, "zone": "Frostpeak"}}).encode("utf-8"))
        fmt, fields = save_radar.extract_fields(Path("save.dat"), gz_json)
        self.assertEqual(fmt, "json")
        self.assertEqual(fields["hero.level"], 18)
        self.assertEqual(fields["hero.zone"], "Frostpeak")

        # 2. zlib-compressed XML
        zl_xml = zlib.compress(b"<save><player><gold>777</gold></player></save>")
        fmt, fields = save_radar.extract_fields(Path("slot.sav"), zl_xml)
        self.assertEqual(fmt, "xml")
        self.assertEqual(fields["save.player.gold"], 777)

        # 3. UTF-16LE BOM INI (headerless key=value too!)
        u16_ini = "level=22\narea=Harbor\n".encode("utf-16")
        fmt, fields = save_radar.extract_fields(Path("save.cfg"), u16_ini)
        self.assertEqual(fmt, "ini")
        self.assertEqual(fields["root.level"], 22)
        self.assertEqual(fields["root.area"], "Harbor")

        # 4. Base64-encoded JSON (e.g. RPG Maker / Web saves)
        b64_json = base64.b64encode(json.dumps({"chapter": 4, "coins": 320}).encode("utf-8"))
        fmt, fields = save_radar.extract_fields(Path("file1.rpgsave"), b64_json)
        self.assertEqual(fmt, "json")
        self.assertEqual(fields["chapter"], 4)
        self.assertEqual(fields["coins"], 320)

        # 5. ZIP-packaged save container
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("meta.json", json.dumps({"day": 31, "stars": 9}))
        fmt, fields = save_radar.extract_fields(Path("world.zip"), zbuf.getvalue())
        self.assertEqual(fmt, "zip")
        self.assertEqual(fields["meta.day"], 31)
        self.assertEqual(fields["meta.stars"], 9)

        # 6. Declarative SQLite + gzipped JSON read end-to-end via community_readers!
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            appid = 994455
            rem = ud / "12345678" / str(appid) / "remote"
            rem.mkdir(parents=True)
            db_path = rem / "progress.db"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE hero (level INT, zone TEXT)")
            conn.execute("INSERT INTO hero VALUES (25, 'Obsidian Gate')")
            conn.commit()
            conn.close()
            sql_spec = {
                "version": 1,
                "format": "sqlite",
                "root": "remote",
                "path": "progress.db",
                "place": {"path": "hero.zone"},
                "facts": [{"id": "level", "label": {"en": "Level"}, "path": "hero.level"}],
            }
            res_imp = community_readers.import_reader_spec(data_dir, appid, sql_spec)
            self.assertTrue(res_imp["ok"])
            old_roots = _common.steam_roots
            try:
                _common.steam_roots = lambda: [base]
                card = community_readers.read(appid, data_dir=data_dir)
            finally:
                _common.steam_roots = old_roots
            self.assertIsNotNone(card)
            self.assertEqual(card["place"], "Obsidian Gate")
            self.assertEqual(card["facts"][0]["value"], "25")

            # 7. Backup history persisted & surfaced by observe_save_radar
            out_dir = base / "Desktop"
            out_dir.mkdir()
            t_bk = 1_765_000_000
            bk = save_radar.export_save_backup(data_dir, appid, extra_userdata=[ud], export_dir=out_dir, now=t_bk)
            self.assertTrue(bk["ok"])
            r_after = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t_bk + 300)
            self.assertEqual(r_after.get("last_backup_ts"), t_bk)
            self.assertTrue(r_after.get("last_backup_text"))
            self.assertEqual(r_after.get("last_backup_files"), 1)
            self.assertEqual(r_after.get("last_backup_sha"), bk["sha256"][:12])

    def test_ini_xml_sqlite_extractors_and_xxe_rejected(self) -> None:
        # INI
        fmt_ini, f_ini = save_radar.extract_fields(
            Path("save.ini"), b"[Hero]\nLevel=12\nGold=500\nArea=Forest\n"
        )
        self.assertEqual(fmt_ini, "ini")
        self.assertEqual(f_ini["Hero.Level"], 12)
        self.assertEqual(f_ini["Hero.Area"], "Forest")

        # XML normal
        fmt_xml, f_xml = save_radar.extract_fields(
            Path("slot.xml"), b"<save><hero><level>9</level><zone>Harbor</zone></hero></save>"
        )
        self.assertEqual(fmt_xml, "xml")
        self.assertEqual(f_xml["save.hero.level"], 9)
        self.assertEqual(f_xml["save.hero.zone"], "Harbor")

        # XML XXE / DOCTYPE must fail closed (return empty dict, never expand entities)
        xxe = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "PWN">]><save><zone>&xxe;</zone></save>'
        _, f_xxe = save_radar.extract_fields(Path("bad.xml"), xxe)
        self.assertEqual(f_xxe, {})

        # SQLite
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "game.db"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE stats (level INT, gold INT, location TEXT)")
            conn.execute("INSERT INTO stats VALUES (15, 4200, 'Sky Spire')")
            conn.commit()
            conn.close()
            raw_db = db_path.read_bytes()
            fmt_sq, f_sq = save_radar.extract_fields(db_path, raw_db)
            self.assertEqual(fmt_sq, "sqlite")
            self.assertEqual(f_sq["stats.level"], 15)
            self.assertEqual(f_sq["stats.location"], "Sky Spire")

    def test_read_only_save_backup_zip_and_privacy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            uid_dir = ud / "987654321"
            appid = 880011
            rem = uid_dir / str(appid) / "remote"
            rem.mkdir(parents=True)
            (rem / "slot1.sav").write_bytes(b"BINARY_SAVE_CONTENT_V1")
            (rem / "sub").mkdir()
            (rem / "sub" / "meta.json").write_text('{"day": 14}', encoding="utf-8")
            export_dir = base / "Desktop"
            export_dir.mkdir()

            res = save_radar.export_save_backup(
                data_dir, appid, extra_userdata=[ud], export_dir=export_dir, now=1_765_000_000
            )
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["file_count"], 2)
            self.assertEqual(len(res["sha256"]), 64)
            # Zero SteamID or local path in API response
            resp_json = json.dumps(res)
            self.assertNotIn("987654321", resp_json)
            self.assertNotIn(str(base), resp_json)

            zip_path = export_dir / res["filename"]
            self.assertTrue(zip_path.is_file())
            with zipfile.ZipFile(zip_path) as zf:
                self.assertIsNone(zf.testzip())
                names = set(zf.namelist())
                self.assertIn("backup-manifest.json", names)
                self.assertIn("saves/remote/slot1.sav", names)
                self.assertIn("saves/remote/sub/meta.json", names)
                manifest_raw = zf.read("backup-manifest.json").decode("utf-8")
                self.assertNotIn("987654321", manifest_raw)
                self.assertNotIn(str(base), manifest_raw)
                manifest = json.loads(manifest_raw)
                self.assertEqual(manifest["appid"], appid)
                self.assertEqual(manifest["file_count"], 2)

    def test_plugin_rpc_sfw_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base / "settings.json").write_text(
                json.dumps({"sfw_mode": True, "sfw_hidden_appids": [777777]}), encoding="utf-8"
            )
            plugin_main = _load_plugin_main(base)
            p = plugin_main.Plugin()

            async def _run() -> None:
                r1 = await p.get_save_radar(777777)
                self.assertFalse(r1["ok"])
                self.assertEqual(r1["error"], "sfw_hidden")
                r2 = await p.approve_auto_reader(777777)
                self.assertFalse(r2["ok"])
                self.assertEqual(r2["error"], "sfw_hidden")
                r3 = await p.export_auto_reader_file(777777)
                self.assertFalse(r3["ok"])
                self.assertEqual(r3["error"], "sfw_hidden")
                r4 = await p.export_save_backup(777777)
                self.assertFalse(r4["ok"])
                self.assertEqual(r4["error"], "sfw_hidden")

            asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
