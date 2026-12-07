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

    def test_slot_pattern_account_wildcard_msgpack_prefixed_json_and_emulator_backup(self) -> None:
        # 1. Binary-header-prefixed JSON (e.g. 16-byte header + UTF-8 JSON)
        prefixed = b"\x01\x02\x03\x04SAVE\x00\x00\x00\x00\xde\xad\xbe\xef" + json.dumps(
            {"zone": "Iron Coast", "level": 19, "gold": 1250}
        ).encode("utf-8") + b"\x00\x00"
        fmt_pj, f_pj = save_radar.extract_fields(Path("slot0.sav"), prefixed)
        self.assertEqual(fmt_pj, "json")
        self.assertEqual(f_pj["zone"], "Iron Coast")
        self.assertEqual(f_pj["level"], 19)

        # 2. MessagePack map save (fixmap of 3 keys: area, level, gold)
        def _mp_str(s: str) -> bytes:
            b = s.encode("utf-8")
            return bytes([0xA0 | len(b)]) + b

        mp_payload = (
            b"\x83"
            + _mp_str("area") + _mp_str("Moonlit Keep")
            + _mp_str("level") + bytes([24])
            + _mp_str("gold") + b"\xcd\x03\xe8"  # uint16 1000
        )
        fmt_mp, f_mp = save_radar.extract_fields(Path("meta_0.mp"), mp_payload)
        self.assertEqual(fmt_mp, "msgpack")
        self.assertEqual(f_mp["area"], "Moonlit Keep")
        self.assertEqual(f_mp["level"], 24)
        self.assertEqual(f_mp["gold"], 1000)

        # 3. Auto-reader emits slot_pattern + account_dir_wildcard and works across Steam accounts & future slots!
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            appid = 993344
            acct_a = "12345678901234561"
            slot_dir_a = ud / "11111" / str(appid) / "remote" / "RPG" / acct_a
            slot_dir_a.mkdir(parents=True)
            s1 = slot_dir_a / "SaveSlot1.json"
            s2 = slot_dir_a / "SaveSlot2.json"
            s1.write_text(json.dumps({"area": "Village", "level": 3, "gold": 80}), encoding="utf-8")
            s2.write_text(json.dumps({"area": "Citadel", "level": 8, "gold": 420}), encoding="utf-8")
            os.utime(s1, (1_760_000_000, 1_760_000_000))
            os.utime(s2, (1_760_005_000, 1_760_005_000))

            r = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=1_760_006_000)
            self.assertTrue(r["auto_reader_ready"])
            spec = save_radar.build_auto_reader_spec(data_dir, appid, for_share=True)
            self.assertIsNotNone(spec)
            self.assertEqual(spec.get("slot_pattern"), "SaveSlot*.json")
            self.assertTrue(spec.get("account_dir_wildcard"))
            self.assertIn("YOUR_STEAM_ID", spec["path"])
            self.assertNotIn(acct_a, json.dumps(spec))

            # Install that exact shared spec for a DIFFERENT user (different SteamID + newer SaveSlot9.json)!
            base_b = base / "user_b"
            data_b = base_b / "data"
            data_b.mkdir(parents=True)
            acct_b = "98765432109876542"
            slot_dir_b = base_b / "userdata" / "22222" / str(appid) / "remote" / "RPG" / acct_b
            slot_dir_b.mkdir(parents=True)
            s9 = slot_dir_b / "SaveSlot9.json"
            s9.write_text(json.dumps({"area": "Final Peak", "level": 42, "gold": 9999}), encoding="utf-8")
            os.utime(s9, (1_770_000_000, 1_770_000_000))

            imp = community_readers.import_reader_spec(data_b, appid, spec)
            self.assertTrue(imp["ok"])
            old_roots = _common.steam_roots
            try:
                _common.steam_roots = lambda: [base_b]
                card_b = community_readers.read(appid, data_dir=data_b)
            finally:
                _common.steam_roots = old_roots
            self.assertIsNotNone(card_b)
            self.assertEqual(card_b["place"], "Final Peak")
            fmap = {f["id"]: f["value"] for f in card_b["facts"]}
            self.assertEqual(fmap.get("level"), "42")
            self.assertEqual(fmap.get("gold"), "9999")

            # Also verify msgpack community reader end-to-end
            mp_appid = 993345
            mp_dir = base_b / "userdata" / "22222" / str(mp_appid) / "remote"
            mp_dir.mkdir(parents=True)
            (mp_dir / "meta_0.mp").write_bytes(mp_payload)
            mp_spec = {
                "version": 1,
                "format": "msgpack",
                "root": "remote",
                "path": "meta_0.mp",
                "place": {"path": "area"},
                "facts": [{"id": "level", "label": {"en": "Level"}, "path": "level"}],
            }
            self.assertTrue(community_readers.import_reader_spec(data_b, mp_appid, mp_spec)["ok"])
            old_roots = _common.steam_roots
            try:
                _common.steam_roots = lambda: [base_b]
                mp_card = community_readers.read(mp_appid, data_dir=data_b)
            finally:
                _common.steam_roots = old_roots
            self.assertIsNotNone(mp_card)
            self.assertEqual(mp_card["place"], "Moonlit Keep")
            self.assertEqual(mp_card["facts"][0]["value"], "24")

            # Reject unsafe slot_pattern & invalid account_dir_wildcard
            for bad_pat in ("*", "../a*.sav", "a*b*.sav", "foo/bar*.sav", "CON*.sav", "a*.sav."):
                with self.assertRaises(ValueError):
                    community_readers._schema({**mp_spec, "slot_pattern": bad_pat})
            with self.assertRaises(ValueError):
                community_readers._schema({**mp_spec, "account_dir_wildcard": "yes"})

            # 4. Non-Steam / Emulator Save Radar & Read-Only Backup ZIP
            emu_root = base / "emu_rpcs3"
            game_save = emu_root / "BLUS30001-AUTO"
            game_save.mkdir(parents=True)
            (game_save / "DATA.BIN").write_bytes(b"PS3_SAVE_DATA_MOCK")
            out_emu = base / "emu_exports"
            out_emu.mkdir()
            sc_info = {"emulator": "rpcs3", "title_id": "BLUS30001", "display_name": "Demon Game"}
            non_steam_id = 0x80001234
            with mock.patch.dict(os.environ, {"CONTINUE_EMU_RPCS3_DIR": str(emu_root)}):
                emu_radar = save_radar.observe_save_radar(
                    data_dir, non_steam_id, extra_userdata=[], game_name="Demon Game", shortcut_info=sc_info
                )
                self.assertEqual(emu_radar.get("save_files_count"), 1)
                self.assertTrue(emu_radar.get("backup_ready"))
                emu_bk = save_radar.export_save_backup(
                    data_dir, non_steam_id, extra_userdata=[], export_dir=out_emu,
                    game_name="Demon Game", shortcut_info=sc_info,
                )
                self.assertTrue(emu_bk["ok"], emu_bk)
                with zipfile.ZipFile(out_emu / emu_bk["filename"]) as zf:
                    self.assertIn("saves/emu_rpcs3/BLUS30001-AUTO/DATA.BIN", zf.namelist())

    def test_session_diff_seven_languages_and_store_privacy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            appid = 995511
            acct_seg = "12345678901234568"
            rem = ud / "12345678" / str(appid) / "remote" / "Game" / acct_seg
            rem.mkdir(parents=True)
            s = rem / "slot1.json"
            t1 = 1_761_000_000
            s.write_text(json.dumps({
                "chapter": 1,
                "location": "Ashwood",
                "level": 4,
                "PlayerStateRecord": {"Data": {"0": 11, "1": 22}, "CompTransform": {"Rotation": {"0": 1.0}}},
            }), encoding="utf-8")
            os.utime(s, (t1, t1))

            r1 = save_radar.observe_save_radar(
                data_dir, appid, extra_userdata=[ud], now=t1 + 100, playtime_minutes=120
            )
            self.assertEqual(r1["save_files_count"], 1)
            # Local save_radar.json MUST mask numeric account segment and drop raw Data.0/CompTransform noise
            store_raw = (data_dir / "save_radar.json").read_text(encoding="utf-8")
            self.assertNotIn(acct_seg, store_raw)
            self.assertIn("YOUR_STEAM_ID", store_raw)
            self.assertNotIn("Data.0", store_raw)
            self.assertNotIn("CompTransform", store_raw)

            # Advance session: chapter 1->2, location Ashwood->Citadel, level 4->7, playtime +45 min
            t2 = t1 + 3600
            s.write_text(json.dumps({
                "chapter": 2,
                "location": "Citadel",
                "level": 7,
            }), encoding="utf-8")
            os.utime(s, (t2, t2))

            r2 = save_radar.observe_save_radar(
                data_dir, appid, extra_userdata=[ud], now=t2 + 60, playtime_minutes=165
            )
            self.assertTrue(r2.get("session_diff_text"))
            labels = r2.get("session_diff_labels") or {}
            self.assertEqual(set(labels.keys()), set(community_readers.LANGS))
            self.assertIn("Since last session:", labels["en"])
            self.assertIn("1 → 2", labels["en"])
            self.assertIn("+45m", labels["en"])
            self.assertIn("С прошлой сессии:", labels["ru"])
            self.assertIn("+45 мин", labels["ru"])
            self.assertIn("З минулої сесії:", labels["uk"])
            self.assertIn("+45 хв", labels["uk"])
            self.assertIn("Seit letzter Sitzung:", labels["de"])
            self.assertIn("Desde la última sesión:", labels["es"])
            self.assertIn("Desde a última sessão:", labels["pt-br"])
            self.assertIn("自上次游玩以来：", labels["zh-cn"])
            self.assertNotIn(acct_seg, json.dumps(r2))

            # Auto-reader spec still sets account_dir_wildcard=True even though rel_path was persisted masked!
            spec = save_radar.build_auto_reader_spec(data_dir, appid)
            self.assertIsNotNone(spec)
            self.assertTrue(spec.get("account_dir_wildcard"))
            self.assertIn("YOUR_STEAM_ID", spec["path"])
            community_readers._schema(spec)

    def test_steam_cloud_conflict_detection_readonly_and_no_false_positives(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            appid = 995522
            app_dir = ud / "12345678" / str(appid)
            rem = app_dir / "remote"
            rem.mkdir(parents=True)

            save_file = rem / "save0.json"
            payload = json.dumps({"level": 10, "area": "Harbor"}).encode("utf-8")
            save_file.write_bytes(payload)
            sha1_hex = hashlib.sha1(payload).hexdigest()
            t0 = 1_762_000_000
            os.utime(save_file, (t0, t0))

            def write_vdf(localtime: int, remotetime: int, syncstate: int, size: int, sha: str, extra: str = "") -> None:
                vdf = (
                    f'"{appid}"\n{{\n'
                    f'    "save0.json"\n    {{\n'
                    f'        "root" "0"\n'
                    f'        "size" "{size}"\n'
                    f'        "localtime" "{localtime}"\n'
                    f'        "time" "{remotetime}"\n'
                    f'        "remotetime" "{remotetime}"\n'
                    f'        "sha" "{sha}"\n'
                    f'        "syncstate" "{syncstate}"\n'
                    f'    }}\n'
                    f'{extra}}}\n'
                )
                (app_dir / "remotecache.vdf").write_text(vdf, encoding="utf-8")

            # 1. Clean in-sync (15s upload latency like real Steam) -> NO conflict
            write_vdf(t0, t0 + 15, 1, len(payload), sha1_hex)
            st_before = (save_file.lstat().st_mtime_ns, save_file.lstat().st_size, hashlib.sha256(save_file.read_bytes()).hexdigest())
            r_sync = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t0 + 100)
            self.assertNotIn("cloud_conflict", r_sync)

            # 2. Timestamp-only touch with IDENTICAL SHA-1 -> NO false positive
            os.utime(save_file, (t0 + 900, t0 + 900))
            r_same_sha = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t0 + 1000)
            self.assertNotIn("cloud_conflict", r_same_sha)

            # 3. Local save modified offline (newer + different bytes) -> local_newer
            payload2 = json.dumps({"level": 12, "area": "Lighthouse"}).encode("utf-8")
            save_file.write_bytes(payload2)
            os.utime(save_file, (t0 + 1200, t0 + 1200))
            r_loc = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t0 + 1300)
            cc_loc = r_loc.get("cloud_conflict")
            self.assertIsNotNone(cc_loc)
            self.assertEqual(cc_loc["state"], "local_newer")
            self.assertEqual(set(cc_loc["texts"].keys()), set(community_readers.LANGS))

            # 4a. Steam Cloud placeholder stub (syncstate=2, size=0 or zero sha) -> NO false positive!
            os.utime(save_file, (t0, t0))
            save_file.write_bytes(payload)
            os.utime(save_file, (t0, t0))
            write_vdf(t0, t0 + 3600, 2, 0, "0" * 40)
            r_stub = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t0 + 3700)
            self.assertNotIn("cloud_conflict", r_stub)

            # 4b. Cloud newer with real non-zero sha + size (syncstate=2) -> cloud_newer
            write_vdf(t0, t0 + 3600, 2, len(payload), "a" * 40)
            r_cld = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t0 + 3700)
            self.assertEqual((r_cld.get("cloud_conflict") or {}).get("state"), "cloud_newer")

            # 5. Explicit Steam conflict (syncstate=4) -> conflict
            write_vdf(t0, t0 + 3600, 4, len(payload), "0" * 40)
            r_conf = save_radar.observe_save_radar(data_dir, appid, extra_userdata=[ud], now=t0 + 3700)
            self.assertEqual((r_conf.get("cloud_conflict") or {}).get("state"), "conflict")

            # Read-only invariant: save_file untouched after repeated conflict scans
            st_after = (save_file.lstat().st_mtime_ns, save_file.lstat().st_size, hashlib.sha256(save_file.read_bytes()).hexdigest())
            self.assertEqual(st_before, st_after)

    def test_opus_adversarial_regressions_h1_m1_m6_l1_l9(self) -> None:
        import base64
        import gzip
        import io
        import time as _time

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"

            # H1 + M2: SteamWorld Dig MUST NOT touch LocalAppData/Steam cookies; exact Documents/My Games keeps 'My Games/' prefix
            fake_docs = base / "Documents"
            (fake_docs / "My Games" / "SteamWorld Dig").mkdir(parents=True)
            (fake_docs / "My Games" / "SteamWorld Dig" / "slot1.sav").write_text('{"level": 3, "area": "Mine"}', encoding="utf-8")
            (fake_docs / "My Games" / "SteamWorld Dig" / "Cookies").write_text('{"secret": "nope"}', encoding="utf-8")
            fake_la = base / "LocalAppData"
            (fake_la / "Steam" / "config").mkdir(parents=True)
            (fake_la / "Steam" / "config" / "loginusers.json").write_text('{"token": "secret"}', encoding="utf-8")
            with mock.patch.object(_common, "documents_dirs", return_value=[fake_docs]), \
                 mock.patch.dict(os.environ, {"LOCALAPPDATA": str(fake_la), "APPDATA": str(fake_la)}):
                cands = save_radar.discover_save_files(996601, extra_userdata=[], game_name="SteamWorld Dig")
                rels = [c["rel_path"] for c in cands]
                self.assertEqual(rels, ["My Games/SteamWorld Dig/slot1.sav"])
                self.assertEqual(cands[0]["community_root"], "documents")

            # M1: base64 JSON, prefixed JSON, repeated XML tags, int-key msgpack agree between radar & reader; duplicate INI fails closed in BOTH!
            b64_payload = base64.b64encode(b'{"level": 11, "zone": "Crypt"}')
            pref_payload = b"\x01\x02\x03\x04\x00\x00\x00\x20" + b'{"level": 14, "zone": "Keep"}'
            dup_ini = b"[Player]\nLevel=5\nLevel=8\nArea=Town\n"
            self.assertEqual(save_radar.extract_fields(Path("dup.ini"), dup_ini)[1], {})
            rep_xml = b"<save><level>1</level><level>9</level><zone>Harbor</zone></save>"
            mp_int = b"\x82\xa5stats\x81\x05\x2a\xa4area\xa4Peak"
            # Verify XML first-wins parity
            _, xml_fields = save_radar.extract_fields(Path("s.xml"), rep_xml)
            self.assertEqual(xml_fields["save.level"], 1)
            for idx, (fmt, fname, raw_b, want_val, path_key) in enumerate([
                ("json", "b64.sav", b64_payload, "11", "level"),
                ("json", "pref.sav", pref_payload, "14", "level"),
                ("xml", "rep.xml", rep_xml, "1", "save/level"),
                ("msgpack", "mp.mpk", mp_int, "42", "stats.5"),
            ]):
                aid = 996610 + idx
                rem = ud / "12345678" / str(aid) / "remote"
                rem.mkdir(parents=True)
                (rem / fname).write_bytes(raw_b)
                spec = {
                    "version": 1, "format": fmt, "root": "remote", "path": fname,
                    "facts": [{"id": "val", "label": {"en": "Val"}, "path": path_key}],
                }
                self.assertTrue(community_readers.import_reader_spec(data_dir, aid, spec)["ok"])
                old_roots = _common.steam_roots
                try:
                    _common.steam_roots = lambda: [base]
                    card = community_readers.read(aid, data_dir=data_dir)
                finally:
                    _common.steam_roots = old_roots
                self.assertIsNotNone(card, f"M1 failed for {fmt}/{fname}")
                self.assertEqual(card["facts"][0]["value"], want_val)

            # M3 + L4: Filename with embedded numeric ID masked; 1.json/2.json NEVER infers '*.json'
            synth_id = "12345678901234567"
            self.assertNotIn(synth_id, save_radar._mask_rel_path(f"Game/{synth_id}.sav"))
            self.assertIsNone(save_radar._infer_slot_pattern(["1.json", "2.json"], "2.json"))
            self.assertIsNone(save_radar._infer_slot_pattern([f"{synth_id}_slot1.sav", f"{synth_id}_slot2.sav"], f"{synth_id}_slot2.sav"))
            self.assertFalse(save_radar._is_interesting_field(f"players.{synth_id}.level", 5))

            # M4: Corrupt newest gzip slot falls through to valid older slot
            aid_gz = 996620
            rem_gz = ud / "12345678" / str(aid_gz) / "remote"
            rem_gz.mkdir(parents=True)
            good_slot = rem_gz / "slot1.json"
            bad_slot = rem_gz / "slot2.json"
            good_slot.write_bytes(gzip.compress(b'{"level": 19, "area": "Summit"}'))
            bad_slot.write_bytes(b"\x1f\x8b\x08\x00CORRUPT_HALF_WRITTEN_GZIP")
            os.utime(good_slot, (1_760_000_000, 1_760_000_000))
            os.utime(bad_slot, (1_760_005_000, 1_760_005_000))
            gz_spec = {
                "version": 1, "format": "json", "root": "remote", "path": "slot1.json",
                "slot_pattern": "slot*.json", "place": {"path": "area"},
                "facts": [{"id": "level", "label": {"en": "Level"}, "path": "level"}],
            }
            self.assertTrue(community_readers.import_reader_spec(data_dir, aid_gz, gz_spec)["ok"])
            old_roots = _common.steam_roots
            try:
                _common.steam_roots = lambda: [base]
                card_gz = community_readers.read(aid_gz, data_dir=data_dir)
            finally:
                _common.steam_roots = old_roots
            self.assertIsNotNone(card_gz)
            self.assertEqual(card_gz["place"], "Summit")

            # M5: export_auto_reader_file ('continue-reader-<appid>.json') round-trips through import_reader_from_downloads()!
            dl_dir = base / "Downloads"
            dl_dir.mkdir()
            (dl_dir / "continue-reader-996621.json").write_text(json.dumps({
                "version": 1, "format": "json", "root": "remote", "path": "save.json",
                "facts": [{"id": "level", "label": {"en": "Level"}, "path": "level"}],
            }), encoding="utf-8")
            with mock.patch("profile_sync.default_exchange_dirs", return_value=[("Downloads", dl_dir)]):
                imp = community_readers.import_reader_from_downloads(data_dir, 996621)
                self.assertTrue(imp["ok"], imp)

            # M6: SQLite WAL live value read + recursive CTE view aborts in <1.5s
            aid_wal = 996622
            rem_wal = ud / "12345678" / str(aid_wal) / "remote"
            rem_wal.mkdir(parents=True)
            wal_db = rem_wal / "wal.db"
            c = sqlite3.connect(wal_db)
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("CREATE TABLE hero (zone TEXT, level INT)")
            c.execute("INSERT INTO hero VALUES ('WAL_LIVE', 33)")
            c.execute("CREATE VIEW hang AS WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt) SELECT x FROM cnt")
            c.commit()
            try:
                # Keep connection open so WAL has live uncommitted checkpoint data!
                _, sr_wal = save_radar.extract_fields(wal_db, wal_db.read_bytes())
                self.assertEqual(sr_wal.get("hero.zone"), "WAL_LIVE")
                t0 = _time.monotonic()
                vals_hang = community_readers._read_sqlite_fields(wal_db.read_bytes(), ["hang.x", "hero.zone"], source_path=wal_db)
                self.assertLess(_time.monotonic() - t0, 2.0)
                self.assertEqual(vals_hang.get("hero.zone"), "WAL_LIVE")
            finally:
                c.close()

            # L1: 400-digit integer inside JSON object or array NEVER crashes radar
            huge = "9" * 400
            raw_huge = f'{{"level": 7, "big": {huge}, "arr": [{huge}, 5]}}'.encode("utf-8")
            fmt_h, fields_h = save_radar.extract_fields(Path("huge.json"), raw_huge)
            self.assertEqual(fmt_h, "json")
            self.assertEqual(fields_h.get("level"), 7)
            self.assertEqual(save_radar._filter_interesting(fields_h).get("level"), 7)

            # L5: Nested ZIP inside ZIP stops at depth 1
            inner_buf = io.BytesIO()
            with zipfile.ZipFile(inner_buf, "w") as iz:
                iz.writestr("deep.json", '{"level": 99}')
            outer_buf = io.BytesIO()
            with zipfile.ZipFile(outer_buf, "w") as oz:
                oz.writestr("nested.json", inner_buf.getvalue())
            _, nested_fields = save_radar.extract_fields(Path("outer.zip"), outer_buf.getvalue())
            self.assertEqual(nested_fields, {})

            # L9: Same-second backups get unique filenames instead of overwriting
            bk_dir = base / "Backups"
            bk_dir.mkdir()
            b1 = save_radar.export_save_backup(data_dir, aid_gz, extra_userdata=[ud], export_dir=bk_dir, now=1_765_000_123)
            b2 = save_radar.export_save_backup(data_dir, aid_gz, extra_userdata=[ud], export_dir=bk_dir, now=1_765_000_123)
            self.assertTrue(b1["ok"] and b2["ok"])
            self.assertNotEqual(b1["filename"], b2["filename"])
            self.assertTrue((bk_dir / b1["filename"]).is_file() and (bk_dir / b2["filename"]).is_file())

    def test_claude_0600_review_unsaved_gap_localization_where_summary_and_files_more(self) -> None:
        """Regression test for Night-Watch 06:00 + 06:30 review items #1-#7."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"
            appid = 2947440  # SILENT HILL f — has proven silent_hill_f.json localization table!
            rem = ud / "12345678" / str(appid) / "remote"
            rem.mkdir(parents=True)

            # Create 10 save slots to verify save_files_more = 4 (10 - 6)
            t_save = 1_758_000_000  # ~15 months before t_now
            t_now = t_save + 15 * 30 * 86400
            for idx in range(8):
                p = rem / f"ExtraSlot{idx}.json"
                p.write_text(json.dumps({"LocationName": "EntranceHall", "GameProgressTag": "Progress.Story.Ch01"}), encoding="utf-8")
                os.utime(p, (t_save - 2000 + idx * 10, t_save - 2000 + idx * 10))
            s_old = rem / "SaveSlot1.json"
            s_old.write_text(json.dumps({"LocationName": "EntranceHall", "GameProgressTag": "Progress.Story.Ch01"}), encoding="utf-8")
            os.utime(s_old, (t_save - 500, t_save - 500))
            s_new = rem / "SaveSlot2.json"
            s_new.write_text(json.dumps({"LocationName": "OldDistrict", "GameProgressTag": "Progress.Story.Ch01"}), encoding="utf-8")
            os.utime(s_new, (t_save, t_save))

            # #1: Save is 15 months older than last_played_ts -> MUST NOT emit fake clamped 1440 min!
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                    r_old = save_radar.observe_save_radar(
                        data_dir, appid, extra_userdata=[ud], last_played_ts=int(t_now - 3600), now=t_now
                    )
                self.assertNotIn("unsaved_play_minutes", r_old)
                self.assertEqual(r_old["save_files_count"], 10)
                self.assertEqual(len(r_old["save_files_preview"]), 6)
                self.assertEqual(r_old["save_files_more"], 4)

                # #3 & #6: Proven SILENT HILL f Russian names in diff & discovered_preview, NO "Локация " prefix, NO raw CamelCase!
                self.assertEqual(r_old["session_diff_text"], "С прошлой сессии: Большой зал → Эбисугаока-хоммати")
                self.assertEqual(r_old["session_diff_labels"]["en"], "Since last session: Grand Hall → Ebisugaoka-honmachi")
                # Non-RU languages use official Konami Game.locres translations (strictly Cyrillic-free)
                expected_official = {
                    "en": "Grand Hall → Ebisugaoka-honmachi",
                    "de": "Große Halle → Ebisugaoka-honmachi",
                    "es": "Gran sala → Ebisugaoka-honmachi",
                    "pt-br": "Saguão de Entrada → Ebisugaoka-honmachi",
                    "zh-cn": "大厅 → 戎之丘本区",
                }
                for non_cyr, expected_phrase in expected_official.items():
                    self.assertIn(expected_phrase, r_old["session_diff_labels"][non_cyr])
                    self.assertFalse(any("\u0400" <= ch <= "\u04ff" for ch in r_old["session_diff_labels"][non_cyr]))
                prev0 = r_old["discovered_preview"][0]
                self.assertEqual(prev0["before"], "Большой зал")
                self.assertEqual(prev0["after"], "Эбисугаока-хоммати")

                # Header "Where you left off" summary includes localized place + chapter + relative save time
                self.assertIn("Эбисугаока-хоммати", r_old["where_summary"])
                self.assertIn("Глава 1", r_old["where_summary"])
                self.assertIn("15 мес. назад", r_old["where_summary"])
                self.assertIn("Ebisugaoka-honmachi", r_old["where_summary_labels"]["en"])
                self.assertIn("Chapter 1", r_old["where_summary_labels"]["en"])

                # #1 positive check: real 45-min single-session gap AFTER save -> emits exact 45 (not clamped!)
                r_real_gap = save_radar.observe_save_radar(
                    data_dir, appid, extra_userdata=[ud], last_played_ts=t_save + 45 * 60, now=t_save + 50 * 60
                )
                self.assertEqual(r_real_gap.get("unsaved_play_minutes"), 45)

                # #1 boundary check: 7-hour gap (>6h) -> suppressed (not clamped to 1440!)
                r_over_6h = save_radar.observe_save_radar(
                    data_dir, appid, extra_userdata=[ud], last_played_ts=t_save + 7 * 3600, now=t_save + 8 * 3600
                )
                self.assertNotIn("unsaved_play_minutes", r_over_6h)

            # Universal CamelCase / snake_case humanizer for unknown game (no bundled table)
            self.assertEqual(save_radar._humanize_value("EntranceHall", appid="9999999"), "Entrance Hall")
            self.assertEqual(save_radar._humanize_value("Map_OldDistrict", appid="9999999"), "Old District")
            self.assertEqual(save_radar._humanize_value("dark_shrine_02", appid="9999999"), "dark shrine 02")

    def test_opus_d772be4e_concurrency_roots_and_edge_cases(self) -> None:
        """Regression suite covering all 9 defects from Opus 5.5 Save Radar audit d772be4e."""
        import gzip
        from ddsaves import _engines

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"

            # #1: Truncated gzip stream rejected via dc.eof in BOTH save_radar and community_readers
            full_gz = gzip.compress(b'{"level": 12, "area": "OldDistrict"}')
            trunc_gz = full_gz[:-10]
            self.assertEqual(save_radar._unwrap_compressed(trunc_gz), b"")
            self.assertEqual(save_radar.extract_fields(Path("trunc.sav"), trunc_gz)[1], {})
            with self.assertRaises(ValueError):
                community_readers._decompress_bounded(trunc_gz, 1024 * 1024)

            # #4: Windows FILE_SHARE_DELETE allows rename-aside + replace (UE/Unity save pattern) & unlink while _open_regular holds handle!
            live_save = base / "live_save.json"
            bak_save = base / "live_save.json.bak"
            tmp_save = base / "live_save.tmp"
            live_save.write_text('{"level": 1}', encoding="utf-8")
            tmp_save.write_text('{"level": 2}', encoding="utf-8")
            with _engines._open_regular(live_save) as fd:
                os.rename(live_save, bak_save)
                os.replace(tmp_save, live_save)
                data_old = os.read(fd, 1024)
            self.assertEqual(data_old, b'{"level": 1}')
            self.assertEqual(live_save.read_text(encoding="utf-8"), '{"level": 2}')

            # #5: Timestamp in filename preserved; inline Steam64 masked & NOT falsely auto_reader_ready!
            self.assertEqual(save_radar._mask_rel_path("autosave_1733500000.json", "YOUR_STEAM_ID"), "autosave_1733500000.json")
            self.assertEqual(save_radar._mask_rel_path("76561198012345678_profile.json", "YOUR_STEAM_ID"), "YOUR_STEAM_ID_profile.json")
            aid_inline = 997701
            rem_in = ud / "12345678" / str(aid_inline) / "remote"
            rem_in.mkdir(parents=True)
            f_in = rem_in / "76561198012345678_profile.json"
            f_in.write_text('{"level": 1, "area": "Camp"}', encoding="utf-8")
            os.utime(f_in, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                save_radar.observe_save_radar(data_dir, aid_inline, extra_userdata=[ud], now=1_760_000_100)
                f_in.write_text('{"level": 2, "area": "Ruins"}', encoding="utf-8")
                os.utime(f_in, (1_760_000_500, 1_760_000_500))
                r_in = save_radar.observe_save_radar(data_dir, aid_inline, extra_userdata=[ud], now=1_760_000_600)
                self.assertFalse(r_in.get("auto_reader_ready"))
                self.assertIsNone(save_radar.build_auto_reader_spec(data_dir, aid_inline))

            # #3: Locked/unreadable newest slot MUST NOT fall back to older slot and roll back progress!
            aid_lock = 997702
            rem_lk = ud / "12345678" / str(aid_lock) / "remote"
            rem_lk.mkdir(parents=True)
            old_slot = rem_lk / "slot1.json"
            new_slot = rem_lk / "slot2.json"
            old_slot.write_text('{"level": 3, "area": "Swamp"}', encoding="utf-8")
            new_slot.write_text('{"level": 40, "area": "Citadel"}', encoding="utf-8")
            os.utime(old_slot, (1_760_001_000, 1_760_001_000))
            os.utime(new_slot, (1_760_002_000, 1_760_002_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r_ok = save_radar.observe_save_radar(data_dir, aid_lock, extra_userdata=[ud], now=1_760_002_100)
                self.assertIn("Citadel", r_ok.get("where_summary", ""))
                orig_stable = save_radar._read_stable_bytes
                def _deny_newest(p, **kw):
                    if Path(p).name == "slot2.json":
                        return None
                    return orig_stable(p, **kw)
                with mock.patch.object(save_radar, "_read_stable_bytes", side_effect=_deny_newest):
                    r_lk = save_radar.observe_save_radar(data_dir, aid_lock, extra_userdata=[ud], now=1_760_002_300)
                self.assertNotIn("Citadel → Swamp", r_lk.get("session_diff_text", ""))
                self.assertNotIn("40 → 3", r_lk.get("session_diff_text", ""))

            # #7: Cross-slot character mixup (newer slot has lower level than older slot) suppresses fake regression diff!
            aid_mix = 997703
            rem_mx = ud / "12345678" / str(aid_mix) / "remote"
            rem_mx.mkdir(parents=True)
            s_hi = rem_mx / "char_main.json"
            s_lo = rem_mx / "char_alt.json"
            s_hi.write_text('{"level": 40, "area": "Citadel"}', encoding="utf-8")
            s_lo.write_text('{"level": 2, "area": "TutorialCave"}', encoding="utf-8")
            os.utime(s_hi, (1_760_001_000, 1_760_001_000))
            os.utime(s_lo, (1_760_002_000, 1_760_002_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r_mx = save_radar.observe_save_radar(data_dir, aid_mix, extra_userdata=[ud], now=1_760_002_100)
                self.assertTrue(r_mx.get("auto_reader_ready"))
                self.assertNotIn("session_diff_text", r_mx)

            # #6: Valve ERemoteStorageFileRoot table maps 5->SteamUserBaseStorage, 10->ProgramData, 11->Documents, 14/15/16->Linux
            self.assertEqual(save_radar._STEAM_ROOT_TO_COMMUNITY.get(15), "linux_data")
            self.assertEqual(save_radar._STEAM_ROOT_TO_COMMUNITY.get(11), "documents")
            self.assertIsNone(save_radar._STEAM_ROOT_TO_COMMUNITY.get(5))
            uid_dir = ud / "12345678"
            (uid_dir / "997704").mkdir(parents=True)
            r5 = save_radar._resolve_root_dirs(5, "997704", uid_dir)
            self.assertEqual(r5, [uid_dir / "997704"])
            fake_home = base / "linux_home"
            (fake_home / ".local" / "share").mkdir(parents=True)
            (fake_home / ".config").mkdir(parents=True)
            with mock.patch.object(_common, "deck_home", return_value=fake_home), \
                 mock.patch.dict(os.environ, {"XDG_DATA_HOME": "", "XDG_CONFIG_HOME": ""}):
                self.assertIn(fake_home, save_radar._resolve_root_dirs(14, "997704", uid_dir))
                self.assertIn(fake_home / ".local" / "share", save_radar._resolve_root_dirs(15, "997704", uid_dir))
                self.assertIn(fake_home / ".config", save_radar._resolve_root_dirs(16, "997704", uid_dir))

            # #9: Playtime delta persists even for binary saves!
            aid_bin = 997705
            rem_bn = ud / "12345678" / str(aid_bin) / "remote"
            rem_bn.mkdir(parents=True)
            bf = rem_bn / "save.bin"
            bf.write_bytes(b"\x00\x01\x02\x03BINARY_ENCRYPTED_BLOB_1234567890")
            os.utime(bf, (1_760_005_000, 1_760_005_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r_b1 = save_radar.observe_save_radar(data_dir, aid_bin, extra_userdata=[ud], playtime_minutes=100, now=1_760_005_100)
                self.assertNotIn("session_diff_text", r_b1)
                r_b2 = save_radar.observe_save_radar(data_dir, aid_bin, extra_userdata=[ud], playtime_minutes=160, now=1_760_006_100)
                self.assertIn("+1h", (r_b2.get("session_diff_labels") or {}).get("en", ""))

    def test_universal_ue_locres_reader_seven_languages_and_fallback(self) -> None:
        """Universal read-only UE4/UE5 .locres parser resolves official strings for ANY GVAS game across all 7 langs."""
        import struct

        def _fstr(text: str) -> bytes:
            if not text:
                return struct.pack("<i", 0)
            if text.isascii():
                b = text.encode("utf-8") + b"\x00"
                return struct.pack("<i", len(b)) + b
            b = text.encode("utf-16-le") + b"\x00\x00"
            return struct.pack("<i", -(len(b) // 2)) + b

        def _build_locres(mapping: dict[str, str], version: int = 3) -> bytes:
            strings = list(mapping.values())
            keys = list(mapping.keys())
            body = bytearray()
            if version >= 2:
                body += struct.pack("<I", len(keys))
            body += struct.pack("<I", 1)  # 1 namespace
            if version >= 2:
                body += struct.pack("<I", 0)  # ns hash
            body += _fstr("GameLoc")
            body += struct.pack("<I", len(keys))
            for idx, k in enumerate(keys):
                if version >= 2:
                    body += struct.pack("<I", idx)  # key hash
                body += _fstr(k)
                body += struct.pack("<I", idx)  # src hash
                body += struct.pack("<I", idx)  # string table index
            header_prefix_len = 16 + 1 + 8
            string_offset = header_prefix_len + len(body)
            str_tbl = bytearray()
            str_tbl += struct.pack("<I", len(strings))
            for s in strings:
                str_tbl += _fstr(s)
                if version >= 2:
                    str_tbl += struct.pack("<I", 1)  # refcount
            return save_radar._LOCRES_MAGIC + bytes([version]) + struct.pack("<q", string_offset) + bytes(body) + bytes(str_tbl)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            aid = "998877"  # Arbitrary unknown UE5 game (no bundled ddsaves/data table!)
            game_dir = base / "GenericUE5Game"
            loc_base = game_dir / "MyUE5Proj" / "Content" / "Localization" / "Game"
            for folder, val_a, val_b in [
                ("en", "Sunken Vestibule", "Clockwork Tower"),
                ("ru", "Затонувший вестибюль", "Часовая башня"),
                ("uk", "Затонулий вестибюль", "Годинникова вежа"),
                ("de", "Versunkenes Foyer", "Uhrturm"),
                ("es", "Vestíbulo hundido", "Torre del reloj"),
                ("pt-BR", "Vestíbulo Submerso", "Torre do Relógio"),
                ("zh-Hans", "沉没前厅", "钟楼"),
            ]:
                ldir = loc_base / folder
                ldir.mkdir(parents=True)
                (ldir / "Game.locres").write_bytes(
                    _build_locres({"Str_Loc_Fog_SunkenHall": val_a, "ClockTower": val_b})
                )

            with mock.patch.object(save_radar, "_steam_install_dirs", return_value=[game_dir]):
                save_radar._UE_LOCRES_CACHE.clear()
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="en"), "Sunken Vestibule")
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="ru"), "Затонувший вестибюль")
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="uk"), "Затонулий вестибюль")
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="de"), "Versunkenes Foyer")
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="es"), "Vestíbulo hundido")
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="pt-br"), "Vestíbulo Submerso")
                self.assertEqual(save_radar._humanize_value("SunkenHall", appid=aid, lang_code="zh-cn"), "沉没前厅")
                self.assertEqual(save_radar._humanize_value("ClockTower", appid=aid, lang_code="ru"), "Часовая башня")
                # Missing token falls back cleanly to CamelCase humanization (never invents translation!)
                self.assertEqual(save_radar._humanize_value("HiddenSanctum", appid=aid, lang_code="ru"), "Hidden Sanctum")
                # Corrupt/truncated .locres fails closed safely
                self.assertEqual(save_radar._parse_ue_locres(save_radar._LOCRES_MAGIC + b"\x03\x00\x00"), {})

    def test_ultra_adversarial_1fddcffd_regressions(self) -> None:
        """Regression tests for all 8 HIGH/MEDIUM findings from adversarial diff audit 1fddcffd."""
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"

            # #1: export_save_backup skips files exceeding 64 MiB total cap without failing 'save_in_use'
            aid_cap = 998901
            rem_cap = ud / "12345678" / str(aid_cap) / "remote"
            rem_cap.mkdir(parents=True)
            for idx in range(5):
                (rem_cap / f"slot{idx}.bin").write_bytes(b"X" * (1024 * 64))
            bk_dir = base / "Backups"
            bk_dir.mkdir()
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(save_radar, "_MAX_BACKUP_TOTAL_BYTES", 200 * 1024):
                res_bk = save_radar.export_save_backup(data_dir, aid_cap, extra_userdata=[ud], export_dir=bk_dir)
                self.assertTrue(res_bk.get("ok"), res_bk)
                self.assertEqual(res_bk["file_count"], 3)  # 3 * 64 KiB = 192 KiB <= 200 KiB cap; 4th & 5th skipped cleanly!

            # #2: 'character.hp' MUST NOT match 'act' -> no hallucinated 'Chapter 85' & no false regression on HP drop
            where_txt, _ = save_radar._build_where_summary(
                {"character.hp": 85, "character.gold": 500, "location": "Citadel"},
                [], appid="998902", last_saved_ts=1_760_000_000, now_ts=1_760_000_100, lang_code="en"
            )
            self.assertIn("Citadel", where_txt)
            self.assertNotIn("Chapter", where_txt)

            # #3: Integer stats (1 -> 2) MUST NEVER be translated by .locres 'Chapter_1' stripped keys
            with mock.patch.object(save_radar, "_load_installed_ue_locres", return_value={"1": "The Awakening", "2": "Abyss"}):
                self.assertEqual(save_radar._humanize_value(1, appid="998902", lang_code="en"), "1")
                self.assertEqual(save_radar._humanize_value("2", appid="998902", lang_code="en"), "2")

            # #4: _build_session_diff returns safely (no KeyError: 'en') when 'en' collapses equal while 'ru' differs
            disc_collapse = [{
                "key": "LocationName", "role": "place", "label": "Location",
                "labels": {"en": "Location", "ru": "Локация"},
                "before": "ZoneA", "after": "ZoneB",
            }]
            fake_tbl = {"ZoneA": {"en": "Same Hall", "ru": "Зал А"}, "ZoneB": {"en": "Same Hall", "ru": "Зал Б"}}
            with mock.patch.object(save_radar, "_load_game_loc_table", return_value=fake_tbl), \
                 mock.patch.object(save_radar, "_load_installed_ue_locres", return_value={}):
                t_en, _, _ = save_radar._build_session_diff(disc_collapse, lang_code="en", appid="998903")
                self.assertEqual(t_en, "")
                t_ru, _, _ = save_radar._build_session_diff(disc_collapse, lang_code="ru", appid="998903")
                self.assertIn("Зал А → Зал Б", t_ru)

            # #5: newest_unreadable MUST honor persisted diff_reliable=False
            aid_unr = 998904
            rem_unr = ud / "12345678" / str(aid_unr) / "remote"
            rem_unr.mkdir(parents=True)
            f1 = rem_unr / "main.json"
            f2 = rem_unr / "alt.json"
            f1.write_text('{"level": 40, "area": "Citadel"}', encoding="utf-8")
            f2.write_text('{"level": 2, "area": "Cave"}', encoding="utf-8")
            os.utime(f1, (1_760_001_000, 1_760_001_000))
            os.utime(f2, (1_760_002_000, 1_760_002_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r1 = save_radar.observe_save_radar(data_dir, aid_unr, extra_userdata=[ud], now=1_760_002_100)
                self.assertNotIn("session_diff_text", r1)
                with mock.patch.object(save_radar, "_read_stable_bytes", return_value=None):
                    r2 = save_radar.observe_save_radar(data_dir, aid_unr, extra_userdata=[ud], now=1_760_002_300)
                self.assertNotIn("session_diff_text", r2)

            # #6: 6 identical synced (syncstate=1) files with remotetime skew NEVER trigger false conflict on file #5/#6
            aid_sync6 = 998905
            app6 = ud / "12345678" / str(aid_sync6)
            rem6 = app6 / "remote"
            rem6.mkdir(parents=True)
            t0 = 1_762_000_000
            entries_vdf = []
            for idx in range(6):
                p = rem6 / f"s{idx}.json"
                raw = f'{{"slot": {idx}, "level": 5}}'.encode("utf-8")
                p.write_bytes(raw)
                os.utime(p, (t0, t0))
                sha1 = hashlib.sha1(raw).hexdigest()
                entries_vdf.append(
                    f'    "s{idx}.json" {{ "root" "0" "size" "{len(raw)}" "localtime" "{t0}" "remotetime" "{t0 + 600}" "sha" "{sha1}" "syncstate" "1" }}'
                )
            (app6 / "remotecache.vdf").write_text(f'"{aid_sync6}" {{\n' + "\n".join(entries_vdf) + "\n}\n", encoding="utf-8")
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r6 = save_radar.observe_save_radar(data_dir, aid_sync6, extra_userdata=[ud], now=t0 + 700)
                self.assertNotIn("cloud_conflict", r6)

            # #7: _read_stable_bytes retries transient OSError when retries=2
            retry_file = base / "retry.json"
            retry_file.write_text('{"level": 9}', encoding="utf-8")
            calls = {"n": 0}
            orig_br = save_radar.bounded_read_bytes
            def _flaky_read(p, max_bytes=save_radar._MAX_SAVE_BYTES):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise PermissionError("transient lock")
                return orig_br(p, max_bytes=max_bytes)
            with mock.patch.object(save_radar, "bounded_read_bytes", side_effect=_flaky_read):
                got = save_radar._read_stable_bytes(retry_file, retries=2)
                self.assertIsNotNone(got)
                self.assertEqual(calls["n"], 2)

    def test_adversarial_81f6181b_zip_wal_bomb_sqlite_limit_utf16_xml(self) -> None:
        """Regression suite for adversarial audit 81f6181b (#2 ZIP->WAL read, #3 ZIP bomb, #4 SQLite limit, #5 UTF-16 XML)."""
        import io
        import sqlite3
        import tracemalloc
        import zipfile

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)

            # #2: Untrusted ZIP member with absolute host path + SQLite body MUST NOT read host -wal sidecar!
            secret_db = base / "secret.json"
            conn = sqlite3.connect(str(secret_db))
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("CREATE TABLE t (secret TEXT)")
            conn.execute("INSERT INTO t VALUES ('BASE_ONLY')")
            conn.commit()
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            base_db_bytes = secret_db.read_bytes()
            # Keep connection open so WAL stays on disk without checkpointing
            conn.execute("UPDATE t SET secret = 'LEAKED_FROM_HOST_WAL'")
            conn.commit()
            wal_path = base / "secret.json-wal"
            self.assertTrue(wal_path.is_file() and wal_path.stat().st_size > 0)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
                zf.writestr(str(secret_db), base_db_bytes)
            zip_bytes = buf.getvalue()
            try:
                out_zip = save_radar._extract_zip_container(zip_bytes)
                self.assertNotIn("LEAKED_FROM_HOST_WAL", json.dumps(out_zip))
                self.assertEqual(out_zip, {})
            finally:
                conn.close()

            # #3: ZIP bomb (spoofed ZipInfo.file_size=64 wrapping 32 MiB zeros) MUST NOT allocate unbounded RAM!
            bomb_buf = io.BytesIO()
            with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("slot.json", b" " * (32 * 1024 * 1024))
            raw_bomb = bytearray(bomb_buf.getvalue())
            # Patch uncompressed size (32 MiB = 0x02000000 LE) to spoofed 64 bytes in local + central headers
            target_sz = (32 * 1024 * 1024).to_bytes(4, "little")
            fake_sz = (64).to_bytes(4, "little")
            idx = 0
            while True:
                pos = raw_bomb.find(target_sz, idx)
                if pos < 0:
                    break
                raw_bomb[pos : pos + 4] = fake_sz
                idx = pos + 4
            tracemalloc.start()
            try:
                out_bomb = save_radar._extract_zip_container(bytes(raw_bomb))
                _cur, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertEqual(out_bomb, {})
            self.assertLess(peak, 40 * 1024 * 1024, f"ZIP bomb peak RAM too high: {peak}")

            # #4: SQLite generated column hex(zeroblob(30_000_000)) MUST be blocked by SQLITE_LIMIT_LENGTH!
            dos_db = base / "dos.sqlite"
            c2 = sqlite3.connect(str(dos_db))
            try:
                c2.execute("CREATE TABLE stats (id INT, level TEXT GENERATED ALWAYS AS (hex(zeroblob(30000000))) VIRTUAL)")
                c2.execute("INSERT INTO stats (id) VALUES (1)")
                c2.commit()
            finally:
                c2.close()
            dos_bytes = dos_db.read_bytes()
            tracemalloc.start()
            try:
                sr_res = save_radar._extract_sqlite(dos_bytes)
                cr_res = community_readers._read_sqlite_fields(dos_bytes, ["stats.level"], source_path=dos_db)
                _cur2, peak2 = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertNotIn("stats.level", sr_res)
            self.assertEqual(cr_res, {})
            self.assertLess(peak2, 16 * 1024 * 1024, f"SQLite limit peak RAM too high: {peak2}")

            # #5: UTF-16 XML with explicit encoding="utf-16" declaration parses cleanly in save_radar!
            xml_u16 = '<?xml version="1.0" encoding="utf-16"?><Save><Player><Level>42</Level><Area>Citadel</Area></Player></Save>'.encode("utf-16")
            fmt, fields = save_radar.extract_fields(Path("save.xml"), xml_u16)
            self.assertEqual(fmt, "xml")
            self.assertEqual(fields.get("Save.Player.Level"), 42)
            self.assertEqual(fields.get("Save.Player.Area"), "Citadel")

            # Audit 7ade5d4e #1: ZIP_BZIP2 / ZIP_LZMA bombs MUST be skipped (only STORED/DEFLATED allowed)!
            bz_buf = io.BytesIO()
            with zipfile.ZipFile(bz_buf, "w", compression=zipfile.ZIP_BZIP2) as zf:
                zf.writestr("slot.json", b'{"level": 99}')
            self.assertEqual(save_radar._extract_zip_container(bz_buf.getvalue()), {})

            # Audit 7ade5d4e #2: Wide virtual generated columns MUST NOT inflate RAM or misalign zip(cols, row)!
            wide_db = base / "wide.sqlite"
            cw = sqlite3.connect(str(wide_db))
            try:
                gen_cols = ", ".join(f"g{i} TEXT GENERATED ALWAYS AS (hex(zeroblob(32000))) VIRTUAL" for i in range(60))
                cw.execute(f"CREATE TABLE t ({gen_cols}, real_col TEXT)")
                cw.execute("INSERT INTO t (real_col) VALUES ('hello')")
                cw.commit()
            finally:
                cw.close()
            wide_res = save_radar._extract_sqlite(wide_db.read_bytes())
            self.assertEqual(wide_res.get("t.real_col"), "hello")
            self.assertFalse(any(k.startswith("t.g") for k in wide_res))
            # SQLite inside ZIP short-circuits immediately without invoking _extract_sqlite
            with mock.patch.object(save_radar, "_extract_sqlite", side_effect=AssertionError("must not run inside ZIP")):
                self.assertEqual(save_radar.extract_fields(Path("x.json"), wide_db.read_bytes(), _zip_depth=1), ("binary", {}))

            # Audit 7ade5d4e #7: BOM-less UTF-16LE & ISO-8859-1 XML preserve non-ASCII characters cleanly!
            xml_u16_nobom = '<?xml version="1.0" encoding="utf-16"?><Save><Area>Café</Area></Save>'.encode("utf-16-le")
            _, f_nobom = save_radar.extract_fields(Path("nb.xml"), xml_u16_nobom)
            self.assertEqual(f_nobom.get("Save.Area"), "Café")
            xml_latin1 = '<?xml version="1.0" encoding="iso-8859-1"?><Save><Area>Café</Area></Save>'.encode("iso-8859-1")
            _, f_l1 = save_radar.extract_fields(Path("l1.xml"), xml_latin1)
            self.assertEqual(f_l1.get("Save.Area"), "Café")

    def test_verify_r20_fixes_gzip_sqlite_ready_steam3_roots_and_deadlock(self) -> None:
        """Regression suite for VERIFY-R20 #2 (ABBA deadlock), #4 (gzip SQLite + auto_reader_ready), #5a (Steam3 UID), #6 (roots & hint labels)."""
        import concurrent.futures
        import gzip
        import sqlite3
        import zipfile

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"

            # #4a: Gzip-compressed SQLite save compiles AND reads back via community_readers.read()!
            aid_gz = 996101
            rem_gz = ud / "44448559" / str(aid_gz) / "remote"
            rem_gz.mkdir(parents=True)
            db_tmp = base / "state.sqlite"
            def _make_gz_db(area: str, lvl: int) -> bytes:
                if db_tmp.exists():
                    db_tmp.unlink()
                c = sqlite3.connect(str(db_tmp))
                try:
                    c.execute("CREATE TABLE stats (area TEXT, level INT)")
                    c.execute("INSERT INTO stats VALUES (?, ?)", (area, lvl))
                    c.commit()
                finally:
                    c.close()
                return gzip.compress(db_tmp.read_bytes())

            f_gz = rem_gz / "save.db.gz"
            f_gz.write_bytes(_make_gz_db("Forest", 1))
            os.utime(f_gz, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(community_readers._common, "steam_roots", return_value=[base]):
                save_radar.observe_save_radar(data_dir, aid_gz, extra_userdata=[ud], now=1_760_000_100)
                f_gz.write_bytes(_make_gz_db("Castle", 7))
                os.utime(f_gz, (1_760_000_500, 1_760_000_500))
                r_gz = save_radar.observe_save_radar(data_dir, aid_gz, extra_userdata=[ud], now=1_760_000_600)
                self.assertTrue(r_gz.get("auto_reader_ready"))
                app_res = save_radar.approve_auto_reader(data_dir, aid_gz, game_name="GzSql")
                self.assertTrue(app_res.get("ok"), app_res)
                card = community_readers.read(aid_gz, data_dir)
                self.assertIsNotNone(card)
                self.assertEqual(card.get("place"), "Castle")

            # #4b: XML @attr is now supported end-to-end; JSON keys with spaces & dotted INI sections MUST set auto_reader_ready=False!
            aid_attr = 996102
            rem_at = ud / "44448559" / str(aid_attr) / "remote"
            rem_at.mkdir(parents=True)
            fx = rem_at / "state.xml"
            fx.write_text('<Save level="1" area="Camp"/>', encoding="utf-8")
            os.utime(fx, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(community_readers._common, "steam_roots", return_value=[base]):
                save_radar.observe_save_radar(data_dir, aid_attr, extra_userdata=[ud], now=1_760_000_100)
                fx.write_text('<Save level="5" area="Ruins"/>', encoding="utf-8")
                os.utime(fx, (1_760_000_500, 1_760_000_500))
                r_at = save_radar.observe_save_radar(data_dir, aid_attr, extra_userdata=[ud], now=1_760_000_600)
                self.assertTrue(r_at.get("auto_reader_ready"))
                app_at = save_radar.approve_auto_reader(data_dir, aid_attr, game_name="XmlAttr")
                self.assertTrue(app_at.get("ok"), app_at)
                card_at = community_readers.read(aid_attr, data_dir)
                self.assertIsNotNone(card_at)
                self.assertEqual(card_at.get("place"), "Ruins")

            aid_sp = 996105
            rem_sp = ud / "44448559" / str(aid_sp) / "remote"
            rem_sp.mkdir(parents=True)
            fsp = rem_sp / "save.json"
            fsp.write_text('{"my level": 1, "my area": "Camp"}', encoding="utf-8")
            os.utime(fsp, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                save_radar.observe_save_radar(data_dir, aid_sp, extra_userdata=[ud], now=1_760_000_100)
                fsp.write_text('{"my level": 2, "my area": "Ruins"}', encoding="utf-8")
                os.utime(fsp, (1_760_000_500, 1_760_000_500))
                r_sp = save_radar.observe_save_radar(data_dir, aid_sp, extra_userdata=[ud], now=1_760_000_600)
                self.assertFalse(r_sp.get("auto_reader_ready"))

            # #5a: Steam3 AccountID (44448559) inside filename MUST be masked everywhere & auto-generate slot_pattern!
            aid_s3 = 996103
            rem_s3 = ud / "44448559" / str(aid_s3) / "remote"
            rem_s3.mkdir(parents=True)
            fs3 = rem_s3 / "user_44448559.json"
            fs3.write_text('{"level": 1, "area": "A"}', encoding="utf-8")
            os.utime(fs3, (1_760_000_000, 1_760_000_000))
            exp_dir = base / "exports"
            exp_dir.mkdir()
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(community_readers._common, "steam_roots", return_value=[base]):
                save_radar.observe_save_radar(data_dir, aid_s3, extra_userdata=[ud], now=1_760_000_100)
                fs3.write_text('{"level": 2, "area": "B"}', encoding="utf-8")
                os.utime(fs3, (1_760_000_500, 1_760_000_500))
                r_s3 = save_radar.observe_save_radar(data_dir, aid_s3, extra_userdata=[ud], now=1_760_000_600)
                self.assertNotIn("44448559", json.dumps(r_s3))
                self.assertTrue(r_s3.get("auto_reader_ready"))
                spec_s3 = save_radar.build_auto_reader_spec(data_dir, aid_s3, for_share=True)
                self.assertIsNotNone(spec_s3)
                self.assertNotIn("44448559", json.dumps(spec_s3))
                self.assertEqual(spec_s3.get("slot_pattern"), "user_*.json")
                bk = save_radar.export_save_backup(data_dir, aid_s3, extra_userdata=[ud], export_dir=exp_dir)
                self.assertTrue(bk.get("ok"), bk)
                with zipfile.ZipFile(exp_dir / bk["filename"]) as zf:
                    self.assertNotIn("44448559", " ".join(zf.namelist()))
                    self.assertNotIn("44448559", zf.read("backup-manifest.json").decode("utf-8"))

            # #6: roots 12 (locallow) & 16 (linux_config) + XDG env + where_summary_labels card_hint across all 7 langs
            self.assertEqual(save_radar._STEAM_ROOT_TO_COMMUNITY.get(12), "locallow")
            self.assertEqual(save_radar._STEAM_ROOT_TO_COMMUNITY.get(16), "linux_config")
            self.assertIn("locallow", community_readers.ROOTS)
            xdg_d = base / "xdg_data"
            xdg_c = base / "xdg_cfg"
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(xdg_d), "XDG_CONFIG_HOME": str(xdg_c)}):
                self.assertEqual(community_readers._roots("123", "linux_data")[0], xdg_d)
                self.assertEqual(community_readers._roots("123", "linux_config")[0], xdg_c)
            _, wl = save_radar._build_where_summary(
                {}, [], appid="996104", last_saved_ts=0, now_ts=1_760_000_000,
                lang_code="en", card_hint={"place": "Foggy Shrine", "chapter": "Chapter 3"},
            )
            self.assertEqual(len(wl), 7)
            for code in community_readers.LANGS:
                self.assertIn("Foggy Shrine", wl[code])

            # #2: 2-thread ABBA deadlock check (Backend.gate <-> self.loop) finishes well under 10s!
            pc_dir = str(ROOT / "pc")
            if pc_dir not in sys.path:
                sys.path.insert(0, pc_dir)
            import gamehub_bp
            rt_root = base / "pc_rt"
            rt_root.mkdir()
            orig_rj = gamehub_bp.read_json
            with mock.patch.object(
                gamehub_bp, "read_json",
                side_effect=lambda p, **kw: {"channel": "public", "version": "0.2.0"} if Path(p).name == "RELEASE.json" else orig_rj(p, **kw),
            ):
                cfg = gamehub_bp.Config(ROOT, root=rt_root, steam=base)
            be = gamehub_bp.Backend(cfg)
            try:
                def _loop_set_lang():
                    for i in range(12):
                        be.call("set_lang", ["en" if i % 2 == 0 else "ru"])
                def _loop_get_card():
                    for _ in range(12):
                        be.call("get_card", [413150, "Stardew Valley"])
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    f1 = pool.submit(_loop_set_lang)
                    f2 = pool.submit(_loop_get_card)
                    f1.result(timeout=15)
                    f2.result(timeout=15)
            finally:
                be.close()

    def test_verify_r21_sqlite_blob_thumbnail_ini_quotes_and_ue_pak_locres(self) -> None:
        """Regressions (VERIFY-R21 #2, #4, #6): SQLite >64 KiB BLOBs, INI outer quotes, and UE5 PAK v11 .locres."""
        import hashlib
        import sqlite3
        import struct
        import zlib
        import community_readers

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"

            # 1. SQLite save with 300 KiB thumbnail BLOB + 200 KiB TEXT + generated column DoS must still extract level & location!
            db_path = base / "thumb.db"
            conn = sqlite3.connect(str(db_path))
            try:
                conn.execute(
                    "CREATE TABLE saves (id INT, level INT, location TEXT, screenshot BLOB, bigtext TEXT, "
                    "evil TEXT GENERATED ALWAYS AS (hex(zeroblob(500000))) VIRTUAL)"
                )
                conn.execute(
                    "INSERT INTO saves (id, level, location, screenshot, bigtext) VALUES (?, ?, ?, ?, ?)",
                    (1, 25, "Dark Shrine", b"\x89PNG" + b"X" * 300_000, "Z" * 200_000),
                )
                conn.commit()
            finally:
                conn.close()
            fmt_s, fields_s = save_radar.extract_fields(db_path, db_path.read_bytes())
            self.assertEqual(fmt_s, "sqlite")
            self.assertEqual(fields_s.get("saves.level"), 25)
            self.assertEqual(fields_s.get("saves.location"), "Dark Shrine")
            self.assertNotIn("saves.evil", fields_s)

            # 2. INI outer quotes stripped consistently in community_readers
            aid_ini = 996201
            rem_ini = ud / "44448559" / str(aid_ini) / "remote"
            rem_ini.mkdir(parents=True)
            f_ini = rem_ini / "progress.ini"
            f_ini.write_text('[Player]\nlevel = "1"\narea = "Old Camp"\n', encoding="utf-8")
            os.utime(f_ini, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(community_readers._common, "steam_roots", return_value=[base]):
                save_radar.observe_save_radar(data_dir, aid_ini, extra_userdata=[ud], now=1_760_000_100)
                f_ini.write_text('[Player]\nlevel = "9"\narea = "Dark Shrine"\n', encoding="utf-8")
                os.utime(f_ini, (1_760_000_500, 1_760_000_500))
                r_ini = save_radar.observe_save_radar(data_dir, aid_ini, extra_userdata=[ud], now=1_760_000_600)
                self.assertTrue(r_ini.get("auto_reader_ready"))
                app_ini = save_radar.approve_auto_reader(data_dir, aid_ini, game_name="QuotedIni")
                self.assertTrue(app_ini.get("ok"), app_ini)
                card_ini = community_readers.read(aid_ini, data_dir)
                self.assertIsNotNone(card_ini)
                self.assertEqual(card_ini.get("place"), "Dark Shrine")

            # 3. Synthetic UE5 PAK v11 (Zlib-compressed .locres with (bits & 0x3F)==0x3F + encrypted PAK rejected)
            def _fstr(s: str) -> bytes:
                b = s.encode("utf-8") + b"\x00"
                return struct.pack("<i", len(b)) + b

            def _make_locres(entries: dict[str, str]) -> bytes:
                magic = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")
                strings = list(entries.values())
                body = bytearray()
                body += struct.pack("<II", len(entries), 1)  # total_entries, 1 namespace
                body += struct.pack("<I", 0) + _fstr("Game")
                body += struct.pack("<I", len(entries))
                for idx, k in enumerate(entries):
                    body += struct.pack("<I", 0) + _fstr(k) + struct.pack("<II", 0, idx)
                str_off = 16 + 1 + 8 + len(body)
                str_tab = bytearray(struct.pack("<I", len(strings)))
                for sv in strings:
                    str_tab += _fstr(sv) + struct.pack("<I", 1)
                return magic + bytes([2]) + struct.pack("<q", str_off) + bytes(body) + bytes(str_tab)

            def _make_pak_v11(pak_file: Path, loc_raw: bytes, *, encrypted: bool = False) -> None:
                comp = zlib.compress(loc_raw)
                # Entry header at offset 0: <QQQI (28) + sha1 (20) + count (4) + block(16) + flags(1) + block_size(4) = 73
                hdr_sz = 28 + 20 + 4 + 16 + 1 + 4
                blk_start = hdr_sz
                blk_end = hdr_sz + len(comp)
                entry_blob = (
                    struct.pack("<QQQI", 0, len(comp), len(loc_raw), 1)
                    + hashlib.sha1(comp).digest()
                    + struct.pack("<IQQBI", 1, blk_start, blk_end, 0, len(loc_raw))
                    + comp
                )
                # Encoded entry with (bits & 0x3F) == 0x3F (explicit block_size) + 32-bit offset bit
                bits = 0x80000000 | (1 << 23) | (1 << 6) | 0x3F
                enc = struct.pack("<III", bits, len(loc_raw), 0)
                dir_data = (
                    struct.pack("<I", 1)
                    + _fstr("MyGame/Content/Localization/Game/de/")
                    + struct.pack("<I", 1)
                    + _fstr("Game.locres")
                    + struct.pack("<i", 0)
                )
                dir_off = len(entry_blob)
                idx_data = (
                    _fstr("../../../")
                    + struct.pack("<IQII", 1, 0, 0, 1)
                    + struct.pack("<QQ", dir_off, len(dir_data))
                    + hashlib.sha1(dir_data).digest()
                    + struct.pack("<I", len(enc))
                    + enc
                )
                idx_off = dir_off + len(dir_data)
                methods_blob = b"Zlib".ljust(32, b"\x00") + b"\x00" * (4 * 32)
                footer = (
                    b"\x00" * 16
                    + bytes([1 if encrypted else 0])
                    + struct.pack("<IIQQ", 0x5A6F12E1, 11, idx_off, len(idx_data))
                    + hashlib.sha1(idx_data).digest()
                    + methods_blob
                )
                assert len(footer) == 221
                pak_file.write_bytes(entry_blob + dir_data + idx_data + footer)

            game_dir = base / "TestUEGame"
            paks_dir = game_dir / "MyGame" / "Content" / "Paks"
            paks_dir.mkdir(parents=True)
            loc_de = _make_locres({"Str_Loc_Dark_EntranceHall": "Große Halle", "Str_Loc_Fog_OldDistrict": "Altstadt"})
            _make_pak_v11(paks_dir / "MyGame-Windows.pak", loc_de, encrypted=False)
            _make_pak_v11(paks_dir / "Encrypted-Windows.pak", loc_de, encrypted=True)
            save_radar._UE_LOCRES_CACHE.clear()
            with mock.patch.object(save_radar, "_steam_install_dirs", return_value=[game_dir]):
                loaded_de = save_radar._load_installed_ue_locres("996202", "de")
                self.assertEqual(loaded_de.get("EntranceHall"), "Große Halle")
                self.assertEqual(loaded_de.get("OldDistrict"), "Altstadt")
            # Encrypted PAK alone MUST fail closed ({})
            enc_only = base / "EncGame"
            enc_paks = enc_only / "Content" / "Paks"
            enc_paks.mkdir(parents=True)
            _make_pak_v11(enc_paks / "Secret.pak", loc_de, encrypted=True)
            save_radar._UE_LOCRES_CACHE.clear()
            with mock.patch.object(save_radar, "_steam_install_dirs", return_value=[enc_only]):
                self.assertEqual(save_radar._load_installed_ue_locres("996203", "de"), {})

    def test_audit_99bdf731_pak_dos_xml_ini_sqlite_steam3_and_stale_recap(self) -> None:
        """Regressions for all 14 findings of audit 99bdf731 + 6-month stale-save recap across 7 languages."""
        import hashlib
        import sqlite3
        import struct
        import zlib
        import community_readers

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            ud = base / "userdata"

            # 1 & 2 & 3: Overlapping PAK blocks / trailing Zlib unused_data rejected; negative PAK cached without encoded bytes
            def _fstr(s: str) -> bytes:
                b = s.encode("utf-8") + b"\x00"
                return struct.pack("<i", len(b)) + b

            def _make_locres(entries: dict[str, str]) -> bytes:
                magic = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")
                strings = list(entries.values())
                body = bytearray(struct.pack("<II", len(entries), 1))
                body += struct.pack("<I", 0) + _fstr("Game") + struct.pack("<I", len(entries))
                for idx, k in enumerate(entries):
                    body += struct.pack("<I", 0) + _fstr(k) + struct.pack("<II", 0, idx)
                str_off = 16 + 1 + 8 + len(body)
                str_tab = bytearray(struct.pack("<I", len(strings)))
                for sv in strings:
                    str_tab += _fstr(sv) + struct.pack("<I", 1)
                return magic + bytes([2]) + struct.pack("<q", str_off) + bytes(body) + bytes(str_tab)

            loc_raw = _make_locres({"Str_Loc_Dark_Hall": "Große Halle"})
            padded_comp = zlib.compress(loc_raw) + b"TRAILING_GARBAGE"
            hdr_sz = 28 + 20 + 4 + 32 + 1 + 4
            # Two overlapping blocks pointing at identical offset (bstart < prev_bend) + trailing zlib data
            entry_overlap = (
                struct.pack("<QQQI", 0, len(padded_comp) * 2, len(loc_raw), 1)
                + hashlib.sha1(padded_comp * 2).digest()
                + struct.pack("<IQQQQBI", 2, hdr_sz, hdr_sz + len(padded_comp), hdr_sz, hdr_sz + len(padded_comp), 0, len(loc_raw))
                + padded_comp
            )
            bits = 0x80000000 | (1 << 23) | (1 << 6) | 0x3F
            enc = struct.pack("<III", bits, len(loc_raw), 0)
            dir_data = (
                struct.pack("<I", 1)
                + _fstr("Localization/Game/de/")
                + struct.pack("<I", 1)
                + _fstr("Game.locres")
                + struct.pack("<i", 0)
            )
            dir_off = len(entry_overlap)
            idx_data = (
                _fstr("")
                + struct.pack("<IQII", 1, 0, 0, 1)
                + struct.pack("<QQ", dir_off, len(dir_data))
                + hashlib.sha1(dir_data).digest()
                + struct.pack("<I", len(enc))
                + enc
            )
            idx_off = dir_off + len(dir_data)
            footer = (
                b"\x00" * 16 + b"\x00"
                + struct.pack("<IIQQ", 0x5A6F12E1, 11, idx_off, len(idx_data))
                + hashlib.sha1(idx_data).digest()
                + b"Zlib".ljust(32, b"\x00") + b"\x00" * (4 * 32)
            )
            bad_pak = base / "Overlap.pak"
            bad_pak.write_bytes(entry_overlap + dir_data + idx_data + footer)
            save_radar._PAK_LOCRES_INDEX_CACHE.clear()
            res_ov, saw_ov = save_radar._read_pak_ue_locres(bad_pak, base, {"de": 0})
            self.assertEqual(res_ov, {})
            self.assertFalse(saw_ov)
            # Cache entries store ONLY (methods_tuple, entries_tuple) — never raw encoded bytes
            for cval in save_radar._PAK_LOCRES_INDEX_CACHE.values():
                self.assertEqual(len(cval), 2)
                self.assertIsInstance(cval[0], tuple)
                self.assertIsInstance(cval[1], tuple)

            # Negative PAK cache: invalid pak cached as ((), ())
            junk_pak = base / "Junk.pak"
            junk_pak.write_bytes(b"\x00" * 300)
            self.assertEqual(save_radar._read_pak_ue_locres(junk_pak, base, {"de": 0}), ({}, False))
            self.assertTrue(any(v == ((), ()) for v in save_radar._PAK_LOCRES_INDEX_CACHE.values()))

            # 6: XML UTF-16 + empty first element/attr parity in community_readers
            aid_x = 996301
            rem_x = ud / "44448559" / str(aid_x) / "remote"
            rem_x.mkdir(parents=True)
            fx = rem_x / "utf16.xml"
            fx.write_bytes('<?xml version="1.0" encoding="utf-16"?><Save><Slot area=""/><Slot area="Old Camp" level="1"/></Save>'.encode("utf-16"))
            os.utime(fx, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(community_readers._common, "steam_roots", return_value=[base]):
                save_radar.observe_save_radar(data_dir, aid_x, extra_userdata=[ud], now=1_760_000_100)
                fx.write_bytes('<?xml version="1.0" encoding="utf-16"?><Save><Slot area=""/><Slot area="Citadel" level="7"/></Save>'.encode("utf-16"))
                os.utime(fx, (1_760_000_500, 1_760_000_500))
                rx = save_radar.observe_save_radar(data_dir, aid_x, extra_userdata=[ud], now=1_760_000_600)
                self.assertTrue(rx.get("auto_reader_ready"))
                app_x = save_radar.approve_auto_reader(data_dir, aid_x, game_name="Utf16Xml", extra_userdata=[ud])
                self.assertTrue(app_x.get("ok"), app_x)
                card_x = community_readers.read(aid_x, data_dir)
                self.assertIsNotNone(card_x)
                self.assertEqual(card_x.get("place"), "Citadel")
            # Bare @attr rejected in both _valid_cr_path and _schema
            self.assertIsNone(save_radar._valid_cr_path("xml", "@level"))
            with self.assertRaises(ValueError):
                community_readers._schema({
                    "version": 1, "format": "xml", "root": "remote", "path": "a.xml",
                    "facts": [{"id": "lvl", "label": "Lvl", "path": "@level"}],
                })

            # 10: INI case-sensitive duplicate keys (Level vs level) + empty "" value in community_readers
            aid_i = 996302
            rem_i = ud / "44448559" / str(aid_i) / "remote"
            rem_i.mkdir(parents=True)
            fi = rem_i / "mixed.ini"
            fi.write_bytes(b'[Player]\nLevel=1\nlevel=1\narea="Old"\nempty=""\n# non-utf8 \xff\xfe\n')
            os.utime(fi, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]), \
                 mock.patch.object(community_readers._common, "steam_roots", return_value=[base]):
                save_radar.observe_save_radar(data_dir, aid_i, extra_userdata=[ud], now=1_760_000_100)
                fi.write_bytes(b'[Player]\nLevel=8\nlevel=8\narea="New"\nempty=""\n# non-utf8 \xff\xfe\n')
                os.utime(fi, (1_760_000_500, 1_760_000_500))
                ri = save_radar.observe_save_radar(data_dir, aid_i, extra_userdata=[ud], now=1_760_000_600)
                self.assertTrue(ri.get("auto_reader_ready"))
                self.assertTrue(save_radar.approve_auto_reader(data_dir, aid_i, extra_userdata=[ud]).get("ok"))
                card_i = community_readers.read(aid_i, data_dir)
                self.assertIsNotNone(card_i)
                self.assertEqual(card_i.get("place"), "New")

            # 9: SQLite row 1 huge BLOB must NOT lose row 0 scalar
            db2 = base / "row1_blob.db"
            c2 = sqlite3.connect(str(db2))
            try:
                c2.execute("CREATE TABLE saves (val TEXT)")
                c2.execute("INSERT INTO saves VALUES (?)", ("KeepRow0",))
                c2.execute("INSERT INTO saves VALUES (?)", ("B" * 200_000,))
                c2.commit()
            finally:
                c2.close()
            _, f_db2 = save_radar.extract_fields(db2, db2.read_bytes())
            self.assertEqual(f_db2.get("saves.val"), "KeepRow0")

            # 7 & 13: Embedded ID in dir / pure-ID extensionless filename MUST NOT compile dead reader;
            # leading-zero profile_0000001.sav & epoch 1760000000.sav preserved, multi-ext 44448559.sav.gz masked!
            self.assertEqual(save_radar._mask_rel_path("profile_0000001.sav"), "profile_0000001.sav")
            self.assertEqual(save_radar._mask_rel_path("1760000000.sav"), "1760000000.sav")
            self.assertEqual(save_radar._mask_rel_path("44448559.sav.gz"), "user.sav.gz")

            aid_ed = 996303
            rem_ed = ud / "44448559" / str(aid_ed) / "remote" / "user_44448559"
            rem_ed.mkdir(parents=True)
            fed = rem_ed / "save.json"
            fed.write_text('{"level": 1, "area": "A"}', encoding="utf-8")
            os.utime(fed, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                save_radar.observe_save_radar(data_dir, aid_ed, extra_userdata=[ud], now=1_760_000_100)
                fed.write_text('{"level": 2, "area": "B"}', encoding="utf-8")
                os.utime(fed, (1_760_000_500, 1_760_000_500))
                red = save_radar.observe_save_radar(data_dir, aid_ed, extra_userdata=[ud], now=1_760_000_600)
                self.assertFalse(red.get("auto_reader_ready"))
                self.assertIsNone(save_radar.build_auto_reader_spec(data_dir, aid_ed, extra_userdata=[ud]))

            aid_ext = 996304
            rem_ext = ud / "44448559" / str(aid_ext) / "remote"
            rem_ext.mkdir(parents=True)
            fext = rem_ext / "44448559"
            fext.write_text('{"level": 1, "area": "A"}', encoding="utf-8")
            os.utime(fext, (1_760_000_000, 1_760_000_000))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                save_radar.observe_save_radar(data_dir, aid_ext, extra_userdata=[ud], now=1_760_000_100)
                fext.write_text('{"level": 2, "area": "B"}', encoding="utf-8")
                os.utime(fext, (1_760_000_500, 1_760_000_500))
                rext = save_radar.observe_save_radar(data_dir, aid_ext, extra_userdata=[ud], now=1_760_000_600)
                self.assertFalse(rext.get("auto_reader_ready"))
                self.assertIsNone(save_radar.build_auto_reader_spec(data_dir, aid_ext, extra_userdata=[ud]))

            # Idea B: Saves older than 6 months (>= 180 days) surface factual 7-lang stale_save_recap; fresh saves do not
            aid_old = 996305
            rem_old = ud / "44448559" / str(aid_old) / "remote"
            rem_old.mkdir(parents=True)
            fold = rem_old / "save.json"
            fold.write_text('{"chapter": 2, "area": "DarkShrine"}', encoding="utf-8")
            old_ts = 1_760_000_000 - 210 * 86400
            os.utime(fold, (old_ts, old_ts))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r_old = save_radar.observe_save_radar(data_dir, aid_old, extra_userdata=[ud], now=1_760_000_000)
            self.assertGreaterEqual(r_old.get("stale_save_days", 0), 210)
            self.assertTrue(r_old.get("stale_save_recap"))
            self.assertEqual(r_old.get("raw_place"), "DarkShrine")
            self.assertEqual(set(r_old.get("stale_save_recap_labels", {}).keys()), set(community_readers.LANGS))
            for code, txt in r_old["stale_save_recap_labels"].items():
                self.assertIn("Dark Shrine", txt, f"{code}: {txt!r}")
                self.assertNotIn("{", txt)
            # Fresh save (10 days old) MUST NOT show stale_save_recap
            fresh_ts = 1_760_000_000 - 10 * 86400
            os.utime(fold, (fresh_ts, fresh_ts))
            with mock.patch.object(save_radar.steam_local_facts, "_resolve_userdata_dirs", return_value=[ud]):
                r_fresh = save_radar.observe_save_radar(data_dir, aid_old, extra_userdata=[ud], now=1_760_000_000)
            self.assertNotIn("stale_save_recap", r_fresh)


if __name__ == "__main__":
    unittest.main()
