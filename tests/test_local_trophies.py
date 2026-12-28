"""Unit, integration, and security tests for Universal Local Trophies (RPCS3, shadPS4, local packs, RA, watcher)."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import struct
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))

_MINI_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_watcher_new_empty_log_after_pruning_delivers_first_and_second(tmp_path, monkeypatch):
    import trophy_watcher as mod
    watcher = mod.TrophyWatcher(tmp_path, sound_enabled=False, toast_enabled=False)
    stop = threading.Event()
    path = str(tmp_path / 'new.log')
    old = {str(tmp_path / f'{n}.log'): ('pack_log', 250, 1, str(tmp_path)) for n in range(65)}
    scans = [old, {}, {path: ('pack_log', 0, 1, str(tmp_path))},
             {path: ('pack_log', 50, 2, str(tmp_path))},
             {path: ('pack_log', 100, 3, str(tmp_path))}]
    at = [0]

    def scan():
        if at[0] == len(scans):
            stop.set()
            return {}
        result = scans[at[0]]
        at[0] += 1
        return result

    def read(p, *args, **kwargs):
        if p != path:
            return {'historical'}
        return {'first', 'second'} if at[0] == 5 else {'first'}

    class Wake:
        def wait(self, delay):
            frame = sys._getframe(1).f_locals
            assert len(frame['inactive']) <= 64
            assert len(frame['seen_ids']) <= 65
        def clear(self):
            pass

    delivered = []
    watcher._wake = Wake()
    monkeypatch.setattr(watcher, '_scan_files', scan)
    monkeypatch.setattr(watcher, '_read_unlocked_ids', read)
    monkeypatch.setattr(watcher, '_resolve_new_events', lambda p, k, r, delta: [{'id': i} for i in sorted(delta)])
    monkeypatch.setattr(watcher, '_is_event_sfw_hidden', lambda _: False)
    monkeypatch.setattr(watcher, '_enqueue_toast', lambda ev, **kw: delivered.append(ev['id']))
    watcher._loop(stop)
    assert delivered == ['first', 'second']


def test_watcher_deleted_history_bounded_and_evicted_return_reseeded(tmp_path, monkeypatch):
    import trophy_watcher as mod
    watcher = mod.TrophyWatcher(tmp_path, sound_enabled=False, toast_enabled=False)
    stop = threading.Event()
    info = lambda n, mt=1: {str(tmp_path / f'{n}.log'): ('pack_log', 250, mt, str(tmp_path))}
    # The last scans return an evicted log, then fail transiently, then add one unlock.
    scans = [info(n) for n in range(2001)] + [info(0), info(0, 2), info(0, 3), info(0, 4)]
    at = [0]
    retained = []
    def scan():
        i = at[0]
        at[0] += 1
        if i >= len(scans):
            stop.set()
            return {}
        return scans[i]
    baseline = {str(i) for i in range(250)}
    def read(*a, **kw):
        if at[0] == 2003:
            return None
        return baseline | ({'new'} if at[0] >= 2004 else set())
    class Wake:
        def wait(self, delay):
            frame = sys._getframe(1).f_locals
            retained.append((len(frame['seen_ids']), len(frame['seeded']), sum(map(len, frame['seen_ids'].values()))))
        def clear(self):
            pass
    watcher._wake = Wake()
    monkeypatch.setattr(watcher, '_scan_files', scan)
    monkeypatch.setattr(watcher, '_read_unlocked_ids', read)
    resolved = []
    monkeypatch.setattr(watcher, '_resolve_new_events', lambda p, k, r, delta: resolved.append((p, delta)) or [])
    watcher._loop(stop)
    print(f'WATCHER 2000 rotations: paths<={max(n for n, _, _ in retained)}, ids<={max(n for _, _, n in retained)}')
    assert max(n for n, _, _ in retained) <= 65
    assert max(n for _, n, _ in retained) <= 65
    returned = [delta for path, delta in resolved if path == str(tmp_path / '0.log')]
    assert returned == [{'new'}]


def test_trophy_ids_skip_non_ascii_and_oversized_values(tmp_path):
    import local_trophies as lt
    folder = tmp_path / 'ABCD12345'
    folder.mkdir()
    ids = ['²', '9' * 5000, '-1', '１２', '000']
    xml = '<trophyconf><title-name>Fixture</title-name>' + ''.join(
        f'<trophy id="{tid}"><name>Fixture</name></trophy>' for tid in ids) + '</trophyconf>'
    for name in ('TROPCONF.SFM', 'TROP.XML'):
        (folder / name).write_text(xml, encoding='utf-8')
    for scanner in (lt.read_rpcs3_trophies, lt.read_shadps4_trophies):
        card = scanner(title_id=folder.name, roots_override=[tmp_path])
        assert card['total'] == 1
        assert [item['id'] for item in card['items']] == ['0']


def test_trophy_directory_enumeration_stops_before_sorting(tmp_path, monkeypatch):
    import local_trophies as lt
    original = Path.iterdir
    for scanner in (lt.read_rpcs3_trophies, lt.read_shadps4_trophies):
        consumed = []

        def entries(path):
            if path != tmp_path:
                return original(path)

            def bounded_entries():
                for index in range(100000):
                    assert index < lt._MAX_DIR_SCAN, 'scanner exhausted its enumeration budget'
                    consumed.append(index)
                    yield tmp_path / f'missing_{index:06d}'
            return bounded_entries()

        monkeypatch.setattr(Path, 'iterdir', entries)
        assert scanner(roots_override=[tmp_path]) is None
        assert len(consumed) == lt._MAX_DIR_SCAN


def test_pack_flags_require_true_and_unlock_log_still_works(tmp_path):
    import local_trophies as lt

    folder = tmp_path / 'trophies'
    folder.mkdir()
    values = ['false', 'true', 1, 0, None, [], {}, False, True]
    (folder / '123.json').write_text(json.dumps({'items': [
        {'id': i, 'name': f'Trophy {i}', 'unlocked': value, 'hidden': value}
        for i, value in enumerate(values)]}), encoding='utf-8')
    result = lt.read_local_trophy_pack(tmp_path, 123)
    assert result['unlocked'] == 1
    assert [row['id'] for row in result['items'] if row['unlocked']] == ['8']
    assert [row['id'] for row in result['items'] if row['hidden']] == ['8']
    (folder / '123.log').write_text('0 1798410600\n', encoding='utf-8')
    assert lt.read_local_trophy_pack(tmp_path, 123)['unlocked'] == 2


def test_pack_iso_timestamps_preserve_offsets_and_latest_order(tmp_path):
    import local_trophies as lt

    folder = tmp_path / 'trophies'
    folder.mkdir()
    (folder / '123.json').write_text(json.dumps({'items': [
        {'id': 1, 'name': 'Earlier', 'unlocked': True, 'unlock_time': '2026-12-28T00:30:00+02:00'},
        {'id': 2, 'name': 'Later', 'unlocked': True, 'unlock_time': '2026-12-27T23:00:00Z'}]}), encoding='utf-8')
    for language in ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'):
        result = lt.read_local_trophy_pack(tmp_path, 123, language=language)
        assert next(row for row in result['items'] if row['id'] == '1')['unlock_time'] == 1798410600
        assert result['latest_ts'] == 1798412400
    for value in ('2026-12-27T22:30:00Z', '2026-12-27T22:30:00z', '2026-12-27 22:30:00',
                  '2026-12-27T17:30:00-05:00', '2026-12-27T22:30:00.999+00:00'):
        assert lt._parse_ps_timestamp(value) == 1798410600
    for value in ('2026-02-30T12:00:00Z', '2026-12-28T00:30:00+99:00',
                  '2026-12-28T00:30:00garbage', '1900-01-01T00:00:00Z', '2200-01-01T00:00:00Z'):
        assert lt._parse_ps_timestamp(value) == 0


def _build_tropusr(entries: list[tuple[int, bool, int]]) -> bytes:
    """Build a valid Sony PS3 TROPUSR.DAT with Record Type 6 unlock entries."""
    header = bytearray(64)
    header[0:4] = b"\x81\x8f\x54\xad"
    header[4:8] = struct.pack(">I", 1)
    body = bytearray()
    for seq, (tid, unlocked, unix_ts) in enumerate(entries):
        rec = bytearray(96)
        struct.pack_into(">I", rec, 0, tid)
        struct.pack_into(">I", rec, 16, 1 if unlocked else 0)
        greg_us = (unix_ts + 62135596800) * 1_000_000 if unlocked and unix_ts > 0 else 0
        struct.pack_into(">Q", rec, 24, greg_us)
        body.extend(struct.pack(">IIII", 6, 96, seq, 0))
        body.extend(rec)
    return bytes(header + body)


class LocalTrophiesTests(unittest.TestCase):
    def test_rpcs3_tropconf_localized_and_tropusr_binary(self):
        import local_trophies as lt

        # Corrupt / truncated TROPUSR fails closed
        for bad in (b"", b"BAD!" * 20, b"\x81\x8f\x54\xad" + b"\xff" * 80):
            self.assertEqual(lt.parse_rpcs3_tropusr(bad), {})
        # XML DOCTYPE / entity expansion bombs fail closed immediately
        bomb = b'<!DOCTYPE a [<!ENTITY x "aaaaaaaaaa"><!ENTITY y "&x;&x;&x;">]><trophyconf><title-name>&y;</title-name></trophyconf>'
        self.assertEqual(lt._parse_trophy_xml(bomb), ("", []))
        # RA fetch blocks redirects (source contract)
        lt_src = (PY_MODS / "local_trophies.py").read_text(encoding="utf-8")
        self.assertIn("HTTPRedirectHandler", lt_src)
        self.assertIn("Redirects blocked", lt_src)

        with tempfile.TemporaryDirectory(prefix="rpcs3_tr_") as td:
            root = Path(td)
            npwr = root / "NPWR00123_00"
            npwr.mkdir()
            (npwr / "TROPCONF.SFM").write_text(
                '<?xml version="1.0" encoding="utf-8"?>'
                '<trophyconf><title-name>Demon\'s Souls</title-name>'
                '<trophy id="000" hidden="no" ttype="P"><name>Toughest Soul</name><detail>All trophies</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G"><name>Phalanx\'s Trophy</name><detail>Slay Phalanx</detail></trophy>'
                '<trophy id="002" hidden="yes" ttype="B"><name>Secret Boss</name><detail>Hidden desc</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROP_08.SFM").write_text(
                '<?xml version="1.0" encoding="utf-8"?>'
                '<trophyconf><title-name>Demon\'s Souls</title-name>'
                '<trophy id="000" hidden="no" ttype="P"><name>Самая крепкая душа</name><detail>Все трофеи</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="G"><name>Трофей Фаланги</name><detail>Победить Фалангу</detail></trophy>'
                '<trophy id="002" hidden="yes" ttype="B"><name>Тайный босс</name><detail>Скрытое</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (npwr / "TROPUSR.DAT").write_bytes(_build_tropusr([
                (0, False, 0),
                (1, True, 1730000000),
                (2, False, 0),
            ]))
            (npwr / "TROP001.PNG").write_bytes(_MINI_PNG)

            res_en = lt.read_rpcs3_trophies(title_id="NPWR00123_00", language="en", roots_override=[root])
            self.assertIsNotNone(res_en)
            self.assertEqual(res_en["source"], "rpcs3")
            self.assertEqual(res_en["unlocked"], 1)
            self.assertEqual(res_en["total"], 3)
            self.assertTrue(res_en["graded"])
            self.assertEqual(res_en["grades"]["gold"], {"got": 1, "total": 1})
            self.assertEqual(res_en["latest_name"], "Phalanx's Trophy")
            self.assertEqual(res_en["latest_ts"], 1730000000)
            by_id = {x["id"]: x for x in res_en["items"]}
            self.assertTrue(by_id["1"]["icon_data_url"].startswith("data:image/png;base64,"))
            self.assertTrue(by_id["2"]["hidden"])
            self.assertNotIn(td, json.dumps(res_en))

            res_ru = lt.read_rpcs3_trophies(title_id="NPWR00123_00", language="ru", roots_override=[root])
            self.assertEqual(res_ru["latest_name"], "Трофей Фаланги")

    def test_shadps4_trop_xml_and_icons(self):
        import local_trophies as lt

        with tempfile.TemporaryDirectory(prefix="ps4_tr_") as td:
            root = Path(td)
            base = root / "CUSA02344" / "trophyfiles" / "trophy00"
            (base / "Xml").mkdir(parents=True)
            (base / "Icons").mkdir(parents=True)
            (base / "Xml" / "TROP.XML").write_text(
                '<trophyconf><title-name>Uncharted 2</title-name>'
                '<trophy id="000" hidden="no" ttype="P" unlocked="false"><name>Platinum</name><detail>Earn all</detail></trophy>'
                '<trophy id="001" hidden="no" ttype="B" unlocked="true" timestamp="1731000000"><name>First Treasure</name><detail>Find 1 treasure</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (base / "Icons" / "TROP001.PNG").write_bytes(_MINI_PNG)

            res = lt.read_shadps4_trophies(title_id="CUSA02344", roots_override=[root])
            self.assertIsNotNone(res)
            self.assertEqual(res["source"], "shadps4")
            self.assertEqual(res["unlocked"], 1)
            self.assertEqual(res["total"], 2)
            self.assertEqual(res["latest_ts"], 1731000000)
            self.assertTrue(res["items"][1]["icon_data_url"].startswith("data:image/png;base64,"))
            self.assertNotIn(td, json.dumps(res))

    def test_local_trophy_pack_json_log_and_icon_traversal_blocked(self):
        import local_trophies as lt

        with tempfile.TemporaryDirectory(prefix="pack_tr_") as td:
            data_dir = Path(td)
            tdir = data_dir / "trophies"
            icons_dir = tdir / "3989256847"
            icons_dir.mkdir(parents=True)
            (icons_dir / "TROP001.PNG").write_bytes(_MINI_PNG)
            (tdir / "3989256847.json").write_text(json.dumps({
                "title": {"en": "Uncharted: Drake's Fortune", "ru": "Uncharted: Судьба Дрейка"},
                "items": [
                    {"id": 0, "grade": "platinum", "hidden": False, "name": {"en": "Platinum", "ru": "Платина"}, "desc": "All", "icon": "../escape.png"},
                    {"id": 1, "grade": "bronze", "hidden": False, "name": {"en": "First Treasure", "ru": "Первое сокровище"}, "desc": "Find 1", "icon": "TROP001.PNG"},
                    {"id": 2, "grade": "silver", "hidden": True, "name": "Secret", "desc": "Spoiler"},
                ],
            }), encoding="utf-8")
            (tdir / "3989256847.log").write_text("1 1732000000\n", encoding="utf-8")

            res = lt.read_local_trophy_pack(data_dir, 3989256847, language="ru", include_items=True)
            self.assertIsNotNone(res)
            self.assertEqual(res["source"], "pack")
            self.assertEqual(res["title"], "Uncharted: Судьба Дрейка")
            self.assertEqual(res["unlocked"], 1)
            self.assertEqual(res["total"], 3)
            self.assertEqual(res["latest_name"], "Первое сокровище")
            self.assertNotIn("icon_data_url", res["items"][0])  # traversal blocked
            self.assertTrue(res["items"][1]["icon_data_url"].startswith("data:image/png;base64,"))
            self.assertNotIn(td, json.dumps(res))

    def test_retroachievements_strict_opt_in_cache_and_credentials(self):
        import local_trophies as lt

        with tempfile.TemporaryDirectory(prefix="ra_tr_") as td:
            data_dir = Path(td)
            called = []

            def fake_fetch(url: str) -> bytes:
                called.append(url)
                return json.dumps({
                    "Title": "Shadow of the Colossus",
                    "Achievements": {
                        "1": {"ID": 1, "Title": "Valley Wanderer", "Description": "Defeat first colossus", "Points": 10, "DateEarned": "2026-11-01 12:00:00"},
                        "2": {"ID": 2, "Title": "Speed Demon", "Description": "Finish fast", "Points": 25},
                    },
                }).encode("utf-8")

            # Disabled -> zero network calls
            self.assertIsNone(lt.read_retroachievements(data_dir, 500, enabled=False, fetcher=fake_fetch))
            self.assertEqual(called, [])

            # Invalid credentials rejected
            with self.assertRaises(ValueError):
                lt.save_ra_credentials(data_dir, "bad user!", "short")

            saved = lt.save_ra_credentials(data_dir, "PlayerOne", "ABCDEF1234567890ABCD")
            self.assertTrue(saved["configured"])
            res = lt.read_retroachievements(data_dir, 500, enabled=True, fetcher=fake_fetch)
            self.assertIsNotNone(res)
            self.assertEqual(len(called), 1)
            self.assertEqual(res["unlocked"], 1)
            self.assertEqual(res["total"], 2)

            # Second call hits fresh cache -> still 1 network call
            res2 = lt.read_retroachievements(data_dir, 500, enabled=True, fetcher=fake_fetch)
            self.assertEqual(res2["unlocked"], 1)
            self.assertEqual(len(called), 1)

            # Clear credentials
            cleared = lt.save_ra_credentials(data_dir, "", "")
            self.assertFalse(cleared["configured"])
            self.assertEqual(lt.load_ra_credentials(data_dir), ("", ""))

    def test_trophy_watcher_detects_log_append_and_stops_cleanly(self):
        import trophy_watcher as tw

        with tempfile.TemporaryDirectory(prefix="tw_test_") as td:
            data_dir = Path(td)
            tdir = data_dir / "trophies"
            tdir.mkdir()
            (data_dir / "trophy_sound.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")
            log_file = tdir / "3989256847.log"
            # Existing baseline log (0 B logs at startup are treated as unseeded O_TRUNC protection)
            log_file.write_text("0 1732000000\n", encoding="utf-8")

            ev = threading.Event()
            played: list[Path] = []
            unlocked: list[list[str]] = []

            watcher = tw.TrophyWatcher(
                data_dir,
                poll_interval=0.1,
                play_fn=lambda p: (played.append(p), True)[1],
                on_unlock=lambda names: (unlocked.append(names), ev.set()),
            )
            watcher.start()
            try:
                time.sleep(0.15)
                with open(log_file, "a", encoding="utf-8") as fh:
                    fh.write("1 1732000001\n")
                self.assertTrue(ev.wait(timeout=3.0), "TrophyWatcher did not detect trophy log growth")
                self.assertEqual(unlocked[0], ["3989256847.log"])
                self.assertEqual(len(played), 1)
            finally:
                watcher.stop()
            self.assertFalse(watcher.active)

    def test_plugin_get_card_and_get_trophies_rpc_and_sfw_guard(self):
        plugin_dir = ROOT / "plugin"
        if str(plugin_dir) not in sys.path:
            sys.path.insert(0, str(plugin_dir))

        with tempfile.TemporaryDirectory(prefix="tr_plugin_") as td:
            temporary = Path(td)
            tdir = temporary / "trophies"
            tdir.mkdir()
            (tdir / "3989256847.json").write_text(json.dumps({
                "title": "Uncharted",
                "items": [
                    {"id": 1, "grade": "gold", "name": "Explorer", "desc": "Find relics", "unlocked": True, "unlock_time": 1732000000},
                    {"id": 2, "grade": "bronze", "name": "Runner", "desc": "Finish Ch1", "unlocked": False},
                ],
            }), encoding="utf-8")

            decky = types.ModuleType("decky")
            decky.DECKY_PLUGIN_RUNTIME_DIR = str(temporary)
            decky.logger = logging.getLogger("test-tr-plugin")
            aiohttp = types.ModuleType("aiohttp")
            aiohttp.ClientSession = lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
            aiohttp.ClientTimeout = lambda *a, **k: None
            old_decky = sys.modules.get("decky")
            old_aiohttp = sys.modules.get("aiohttp")
            sys.modules["decky"] = decky
            sys.modules["aiohttp"] = aiohttp
            try:
                spec = importlib.util.spec_from_file_location("test_tr_main", plugin_dir / "main.py")
                main_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(main_mod)
                main_mod.DATA = str(temporary)
                plugin = main_mod.Plugin()

                async def _exercise():
                    await plugin._main()
                    card = await plugin.get_card(3989256847, "Uncharted")
                    self.assertIn("trophies_summary", card)
                    self.assertEqual(card["trophies_summary"]["unlocked"], 1)
                    self.assertEqual(card["trophies_summary"]["total"], 2)
                    self.assertNotIn("items", card["trophies_summary"])

                    full = await plugin.get_trophies(3989256847, "Uncharted")
                    self.assertTrue(full["ok"])
                    self.assertEqual(len(full["items"]), 2)
                    self.assertNotIn(td, json.dumps(full))

                    # SFW hides adult-marked game trophies too
                    await plugin.set_setting("sfw_hidden_appids", [3989256847])
                    await plugin.set_setting("sfw_mode", True)
                    hidden = await plugin.get_trophies(3989256847, "Uncharted")
                    self.assertFalse(hidden["ok"])
                    self.assertEqual(hidden["error"], "sfw_hidden")

                    # Secret RA key never leaks in get_settings
                    await plugin.set_ra_credentials("PlayerOne", "SECRETKEY1234567890")
                    st = await plugin.get_settings()
                    self.assertTrue(st["ra_configured"])
                    self.assertNotIn("SECRETKEY1234567890", json.dumps(st))
                    await plugin._unload()

                asyncio.run(_exercise())
            finally:
                if old_decky is None:
                    sys.modules.pop("decky", None)
                else:
                    sys.modules["decky"] = old_decky
                if old_aiohttp is None:
                    sys.modules.pop("aiohttp", None)
                else:
                    sys.modules["aiohttp"] = old_aiohttp

    def test_exact_first_trophy_matching_and_ssl_helper(self):
        import ssl
        import local_trophies as lt

        self.assertIsInstance(lt._ssl_context(), ssl.SSLContext)

        with tempfile.TemporaryDirectory(prefix="tr_match_") as td:
            root = Path(td)
            f1 = root / "NPWR00100_00"
            f2 = root / "NPWR00200_00"
            f1.mkdir()
            f2.mkdir()
            (f1 / "TROPCONF.SFM").write_text(
                '<?xml version="1.0"?><trophyconf><title-name>God of War</title-name>'
                '<trophy id="0" ttype="B" hidden="no"><name>First</name><detail>D</detail></trophy></trophyconf>',
                encoding="utf-8",
            )
            # Only GoW 1 present: GoW III must NOT steal GoW 1's trophies
            self.assertIsNone(lt.read_rpcs3_trophies(display_name="God of War III", roots_override=[root]))
            # Add GoW III folder after GoW 1 alphabetically: GoW III must match exact folder
            (f2 / "TROPCONF.SFM").write_text(
                '<?xml version="1.0"?><trophyconf><title-name>God of War III</title-name>'
                '<trophy id="0" ttype="G" hidden="no"><name>Olympus</name><detail>D3</detail></trophy></trophyconf>',
                encoding="utf-8",
            )
            got = lt.read_rpcs3_trophies(display_name="God of War III", roots_override=[root])
            self.assertIsNotNone(got)
            self.assertEqual(got["title"], "God of War III")
            self.assertEqual(got["items"][0]["name"], "Olympus")
            # Regression (VERIFY-R9 #1): unnumbered subtitle sequel MUST NOT steal GoW 1 trophies
            self.assertIsNone(lt.read_rpcs3_trophies(display_name="God of War: Ascension", roots_override=[root]))

            # Regression (VERIFY-R9 #8a): equal-rank folders (e.g. regional editions) prefer freshest TROPUSR.DAT mtime
            f3 = root / "NPWR00300_00"
            f3.mkdir()
            (f3 / "TROPCONF.SFM").write_text(
                '<?xml version="1.0"?><trophyconf><title-name>God of War III</title-name>'
                '<trophy id="0" ttype="P" hidden="no"><name>Newer Region</name><detail>D3B</detail></trophy></trophyconf>',
                encoding="utf-8",
            )
            (f2 / "TROPUSR.DAT").write_bytes(b"\x00" * 16)
            (f3 / "TROPUSR.DAT").write_bytes(b"\x00" * 16)
            os.utime(f2 / "TROPUSR.DAT", (1700000000, 1700000000))
            os.utime(f2 / "TROPCONF.SFM", (1700000000, 1700000000))
            os.utime(f3 / "TROPUSR.DAT", (1735000000, 1735000000))
            os.utime(f3 / "TROPCONF.SFM", (1735000000, 1735000000))
            freshest = lt.read_rpcs3_trophies(display_name="God of War III", roots_override=[root])
            self.assertIsNotNone(freshest)
            self.assertEqual(freshest["items"][0]["name"], "Newer Region")

            # Regression (VERIFY-R10 #4): 24 concurrent save_ra_credentials calls succeed with 0 PermissionError
            import concurrent.futures
            cred_dir = root / "ra_conc"
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                futs = [
                    pool.submit(lt.save_ra_credentials, cred_dir, f"Player{i}", f"KEY{i:02d}ABCDEFGHIJKLMNOP")
                    for i in range(24)
                ]
                for f in futs:
                    self.assertTrue(f.result()["ok"])
            user, key = lt.load_ra_credentials(cred_dir)
            self.assertTrue(user.startswith("Player"))
            self.assertTrue(key.startswith("KEY"))

    def test_r18_rpcs3_param_sfo_trophies_and_custom_steam_root_shortcut_resolution(self):
        """Regression (VERIFY-R17 #4): read_rpcs3_trophies resolves BLUS* PARAM.SFO TITLE and main.py wires custom --steam userdata."""
        import asyncio
        import importlib
        import struct
        import types
        import local_trophies as lt

        def _build_sfo(entries: dict[str, str]) -> bytes:
            items = sorted(entries.items())
            key_blob = b""
            data_blob = b""
            index_blob = b""
            for k, v in items:
                k_off = len(key_blob)
                key_blob += k.encode("utf-8") + b"\x00"
                v_raw = v.encode("utf-8") + b"\x00"
                d_off = len(data_blob)
                data_blob += v_raw
                index_blob += struct.pack("<HHIII", k_off, 0x0204, len(v_raw), len(v_raw), d_off)
            key_table_off = 20 + len(index_blob)
            data_table_off = key_table_off + len(key_blob)
            header = struct.pack("<4sIIII", b"\x00PSF", 0x00000101, key_table_off, data_table_off, len(items))
            return header + index_blob + key_blob + data_blob

        def _build_shortcuts_vdf(appid: int, appname: str, exe: str, launch_opts: str) -> bytes:
            # Minimal binary VDF shortcuts.vdf
            body = b"\x000\x00"
            body += b"\x02appid\x00" + struct.pack("<i", appid - (1 << 32) if appid >= (1 << 31) else appid)
            body += b"\x01AppName\x00" + appname.encode("utf-8") + b"\x00"
            body += b"\x01Exe\x00" + exe.encode("utf-8") + b"\x00"
            body += b"\x01LaunchOptions\x00" + launch_opts.encode("utf-8") + b"\x00"
            body += b"\x08"
            return b"\x00shortcuts\x00" + body + b"\x08\x08"

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. RPCS3 trophy pack NPWR00999_00 matched via savedata/BLUS30428_00/PARAM.SFO TITLE even with renamed shortcut
            rpcs3_profile = root / "rpcs3_profile"
            trop_dir = rpcs3_profile / "trophy" / "NPWR00999_00"
            save_dir = rpcs3_profile / "savedata" / "BLUS30428_00"
            trop_dir.mkdir(parents=True)
            save_dir.mkdir(parents=True)
            (trop_dir / "TROPCONF.SFM").write_text(
                '<?xml version="1.0"?><trophyconf><title-name>Demon Souls PS3</title-name>'
                '<trophy id="0" ttype="G" hidden="no"><name>Slayer of Demons</name><detail>Beat tutorial</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (save_dir / "PARAM.SFO").write_bytes(_build_sfo({"TITLE": "Demon Souls PS3", "TITLE_ID": "BLUS30428"}))

            got = lt.read_rpcs3_trophies(
                title_id="BLUS30428",
                display_name="Моя Локалізована Назва",
                roots_override=[rpcs3_profile / "trophy"],
            )
            self.assertIsNotNone(got)
            self.assertEqual(got["title"], "Demon Souls PS3")
            self.assertEqual(got["items"][0]["name"], "Slayer of Demons")

            # 2. Plugin.get_non_steam_link & get_trophies resolve shortcuts.vdf from custom _steam_root() without env var
            custom_steam = root / "custom_steam"
            sc_dir = custom_steam / "userdata" / "12345" / "config"
            sc_dir.mkdir(parents=True)
            target_aid = 2900000888
            (sc_dir / "shortcuts.vdf").write_bytes(
                _build_shortcuts_vdf(target_aid, "Моя Локалізована Назва", '"/opt/rpcs3/rpcs3"', "--no-gui BLUS30428")
            )
            data_dir = root / "data"
            data_dir.mkdir()
            old_decky = sys.modules.get("decky")
            old_env_ud = os.environ.pop("CONTINUE_STEAM_USERDATA_DIR", None)
            old_env_rpcs3 = os.environ.get("CONTINUE_RPCS3_TROPHY_DIR")
            os.environ["CONTINUE_RPCS3_TROPHY_DIR"] = str(rpcs3_profile / "trophy")
            try:
                fake_decky = types.ModuleType("decky")
                fake_decky.DECKY_PLUGIN_RUNTIME_DIR = str(data_dir)
                fake_decky.logger = types.SimpleNamespace(info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None)
                sys.modules["decky"] = fake_decky
                if str(ROOT / "plugin") not in sys.path:
                    sys.path.insert(0, str(ROOT / "plugin"))
                import main as plugin_main
                plugin_main = importlib.reload(plugin_main)
                plugin_main.DATA = str(data_dir)
                plugin = plugin_main.Plugin()
                plugin._is_standalone = lambda: True
                plugin._steam_root = lambda: str(custom_steam)

                async def _run():
                    link_res = await plugin.get_non_steam_link(target_aid, "Моя Локалізована Назва")
                    self.assertTrue(link_res["ok"])
                    self.assertEqual(link_res["resolved"]["emulator"], "rpcs3")
                    self.assertEqual(link_res["resolved"]["title_id"], "BLUS30428")
                    tr_res = await plugin.get_trophies(target_aid, "Моя Локалізована Назва")
                    self.assertTrue(tr_res["ok"])
                    self.assertEqual(tr_res["title"], "Demon Souls PS3")
                    self.assertEqual(tr_res["items"][0]["name"], "Slayer of Demons")

                asyncio.run(_run())
            finally:
                if old_env_ud is not None:
                    os.environ["CONTINUE_STEAM_USERDATA_DIR"] = old_env_ud
                if old_env_rpcs3 is None:
                    os.environ.pop("CONTINUE_RPCS3_TROPHY_DIR", None)
                else:
                    os.environ["CONTINUE_RPCS3_TROPHY_DIR"] = old_env_rpcs3
                if old_decky is None:
                    sys.modules.pop("decky", None)
                else:
                    sys.modules["decky"] = old_decky

    def test_r19_custom_emu_ps3_ps4_serials_and_custom_emu_roots(self):
        """Regression (VERIFY-R18 #4): emulator='custom' matches PS3/PS4 disc serials and custom_emu_roots.json."""
        import struct
        import emulator_saves as es
        import local_trophies as lt

        def _build_sfo(entries: dict[str, str]) -> bytes:
            items = sorted(entries.items())
            key_blob = b""
            data_blob = b""
            index_blob = b""
            for k, v in items:
                k_off = len(key_blob)
                key_blob += k.encode("utf-8") + b"\x00"
                v_raw = v.encode("utf-8") + b"\x00"
                d_off = len(data_blob)
                data_blob += v_raw
                index_blob += struct.pack("<HHIII", k_off, 0x0204, len(v_raw), len(v_raw), d_off)
            key_table_off = 20 + len(index_blob)
            data_table_off = key_table_off + len(key_blob)
            header = struct.pack("<4sIIII", b"\x00PSF", 0x00000101, key_table_off, data_table_off, len(items))
            return header + index_blob + key_blob + data_blob

        with tempfile.TemporaryDirectory(prefix="lt_r19_") as td:
            root = Path(td)
            data_dir = root / "data"
            data_dir.mkdir()
            empty_home = root / "empty_home"
            empty_home.mkdir()

            # Custom RPCS3 root (only listed in custom_emu_roots.json — no env var, no default OS path)
            custom_rpcs3 = root / "portable_rpcs3" / "dev_hdd0" / "home" / "00000001"
            trop_dir = custom_rpcs3 / "trophy" / "NPWR00123_00"
            save_dir = custom_rpcs3 / "savedata" / "BLUS30443-SLOT0"
            trop_dir.mkdir(parents=True)
            save_dir.mkdir(parents=True)
            (trop_dir / "TROPCONF.SFM").write_text(
                '<?xml version="1.0"?><trophyconf><title-name>Demon Souls Custom</title-name>'
                '<trophy id="0" ttype="P" hidden="no"><name>Toughest Soul</name><detail>All trophies</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )
            (save_dir / "PARAM.SFO").write_bytes(_build_sfo({"TITLE": "Demon Souls Custom", "TITLE_ID": "BLUS30443"}))

            # Custom shadPS4 root (only listed in custom_emu_roots.json) with PCJS disc serial
            custom_ps4 = root / "portable_shadps4"
            ps4_xml = custom_ps4 / "user" / "game_data" / "PCJS66019" / "trophyfiles" / "trophy00" / "Xml"
            ps4_xml.mkdir(parents=True)
            (ps4_xml / "TROP.XML").write_text(
                '<?xml version="1.0"?><trophyconf><title-name>Gravity Rush JP</title-name>'
                '<trophy id="0" ttype="G" hidden="no" unlocked="true" timestamp="1731000000"><name>Sky Queen</name><detail>Fly</detail></trophy>'
                '</trophyconf>',
                encoding="utf-8",
            )

            es.save_custom_emu_roots(data_dir, [str(custom_rpcs3 / "savedata"), str(custom_ps4)])

            old_rpcs3 = os.environ.pop("CONTINUE_RPCS3_TROPHY_DIR", None)
            old_ps4 = os.environ.pop("CONTINUE_SHADPS4_TROPHY_DIR", None)
            old_appdata = os.environ.get("APPDATA")
            old_local = os.environ.get("LOCALAPPDATA")
            os.environ["APPDATA"] = str(empty_home / "appdata")
            os.environ["LOCALAPPDATA"] = str(empty_home / "local")
            try:
                with mock.patch.object(lt, "_home_dir", return_value=empty_home), \
                     mock.patch.object(es, "_home_dir", return_value=empty_home):
                    # Direct SFO lookup honors data_dir -> custom_emu_roots.json
                    self.assertEqual(
                        lt.rpcs3_sfo_title_for_serial("BLUS30443", data_dir=data_dir),
                        "Demon Souls Custom",
                    )
                    # get_trophies with emulator='custom' + PS3 disc serial resolves via custom_emu_roots.json
                    ps3_res = lt.get_trophies(
                        data_dir,
                        2900001901,
                        shortcut_info={"emulator": "custom", "title_id": "BLUS30443"},
                        display_name="Несовпадающее Имя",
                    )
                    self.assertIsNotNone(ps3_res)
                    self.assertEqual(ps3_res["source"], "rpcs3")
                    self.assertEqual(ps3_res["title"], "Demon Souls Custom")

                    # get_trophies with emulator='custom' + PS4 non-CUSA serial (PCJS66019)
                    ps4_res = lt.get_trophies(
                        data_dir,
                        2900001902,
                        shortcut_info={"emulator": "custom", "title_id": "PCJS66019"},
                        display_name="Несовпадающее PS4",
                    )
                    self.assertIsNotNone(ps4_res)
                    self.assertEqual(ps4_res["source"], "shadps4")
                    self.assertEqual(ps4_res["unlocked"], 1)
            finally:
                if old_rpcs3 is not None:
                    os.environ["CONTINUE_RPCS3_TROPHY_DIR"] = old_rpcs3
                if old_ps4 is not None:
                    os.environ["CONTINUE_SHADPS4_TROPHY_DIR"] = old_ps4
                if old_appdata is None:
                    os.environ.pop("APPDATA", None)
                else:
                    os.environ["APPDATA"] = old_appdata
                if old_local is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = old_local


if __name__ == "__main__":
    unittest.main()


def test_stopping_blocked_watcher_retains_thread_and_never_revives_generation(tmp_path):
    import trophy_watcher as mod
    watcher = mod.TrophyWatcher(tmp_path, sound_enabled=False, toast_enabled=False)
    entered, release = threading.Event(), threading.Event()
    def scan():
        entered.set()
        assert release.wait(5)
        return {}
    watcher._scan_files = scan
    try:
        assert watcher.start()
        assert entered.wait(1)
        old, signal = watcher._thread, watcher._stop
        watcher.stop()
        assert old.is_alive() and watcher.active
        assert watcher._thread is old and signal.is_set()
        assert watcher.start() is False
        assert watcher._thread is old and signal.is_set()
        release.set()
        old.join(1)
        assert not watcher.active
        assert watcher.start()
        assert watcher._thread is not old and watcher._stop is not signal
        assert signal.is_set()
    finally:
        release.set()
        watcher.stop()
        old.join(1)
    assert not watcher.active


def test_linux_audio_is_bounded_reaped_and_stopped(tmp_path, monkeypatch):
    import gc
    import subprocess
    import warnings
    import trophy_watcher as mod
    # Controlled child processes, no audio or external programs.
    manager = mod._AudioPlayers()
    command = [sys.executable, '-B', '-c', 'import time; time.sleep(30)']
    options = {'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
    real_popen = subprocess.Popen
    children = []
    def spawn(*a, **kw):
        proc = real_popen(command, **kw, **options)
        children.append(proc)
        return proc
    monkeypatch.setattr(mod.subprocess, 'Popen', spawn)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always', ResourceWarning)
        try:
            for _ in range(4):
                assert manager.play(['fixture'])
            assert not manager.play(['fixture'])
            assert len(children) == 4
            children[0].terminate()
            children[0].wait(timeout=3)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                with manager._lock:
                    if len(manager._players) == 3:
                        break
                time.sleep(.02)
            with manager._lock:
                assert len(manager._players) == 3
            watcher = mod.TrophyWatcher(tmp_path)
            watcher._players = manager
            wav = tmp_path / 'fixture.wav'
            wav.write_bytes(b'RIFF' + bytes(40))
            monkeypatch.setattr(mod, 'sys', types.SimpleNamespace(platform='linux'))
            monkeypatch.setattr(mod.shutil, 'which', lambda name: 'fixture-player')
            assert watcher.play_fn(wav)
            assert len(children) == 5
            watcher.stop()
            assert manager.closed and not manager._players
            assert all(child.poll() is not None for child in children)
            reaper = manager._reaper
            if reaper is not None:
                reaper.join(1)
                assert not reaper.is_alive()
        finally:
            manager.close()
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=3)
        children.clear()
        gc.collect()
        assert not [w for w in caught if issubclass(w.category, ResourceWarning)]
