"""Unit, integration, and security tests for Non-Steam shortcut resolver and emulator save readers."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import pytest


@pytest.mark.parametrize('sfo', [False, True], ids=['timestamp', 'sfo'])
@pytest.mark.parametrize('nested', [False, True], ids=['root', 'nested'])
def test_security_directory_bound_is_applied_before_sorting(tmp_path, monkeypatch, sfo, nested):
    import emulator_saves as emu
    consumed = []
    original = Path.iterdir
    target = tmp_path / 'ABCD12345' if nested else tmp_path
    target.mkdir(exist_ok=True)
    cap = 64 if nested else emu._MAX_DIR_SCAN
    def entries(path):
        if path != target:
            yield from original(path)
            return
        for i in range(cap + 100):
            consumed.append(i)
            yield path / f'absent_{i}'
    monkeypatch.setattr(Path, 'iterdir', entries)
    reader = emu._read_sfo_emulator if sfo else emu._read_timestamp_emulator
    assert reader('shadps4' if sfo else 'pcsx2', [tmp_path], 'ABCD12345', 'Fixture') is None
    assert len(consumed) == cap

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))


def _build_bvdf_shortcuts(items: list[dict]) -> bytes:
    """Construct a valid Steam binary shortcuts.vdf payload."""
    out = bytearray()
    out.append(0x00)
    out.extend(b"shortcuts\x00")
    for idx, item in enumerate(items):
        out.append(0x00)
        out.extend(str(idx).encode("ascii") + b"\x00")
        for k, v in item.items():
            if isinstance(v, int):
                out.append(0x02)
                out.extend(k.encode("utf-8") + b"\x00")
                out.extend(struct.pack("<I", v & 0xFFFFFFFF))
            elif isinstance(v, str):
                out.append(0x01)
                out.extend(k.encode("utf-8") + b"\x00")
                out.extend(v.encode("utf-8") + b"\x00")
            elif isinstance(v, list):
                out.append(0x00)
                out.extend(k.encode("utf-8") + b"\x00")
                for ti, tv in enumerate(v):
                    out.append(0x01)
                    out.extend(str(ti).encode("ascii") + b"\x00")
                    out.extend(tv.encode("utf-8") + b"\x00")
                out.append(0x08)
        out.append(0x08)
    out.append(0x08)
    out.append(0x08)
    return bytes(out)


@pytest.mark.parametrize('name', ['A' * 121, ' Test ', '\t Test\n ', '日本語 "Title"'])
@pytest.mark.parametrize('explicit_id', [None, 3123456789])
def test_shortcut_crc_uses_raw_name_while_display_is_clean(name, explicit_id):
    import zlib
    import non_steam_resolver as resolver

    exe = '"/fixture/Games/Test Game/game.exe"'
    item = {'AppName': name, 'Exe': exe}
    if explicit_id is not None:
        item['appid'] = explicit_id
    [parsed] = resolver.parse_shortcuts_vdf(_build_bvdf_shortcuts([item]))
    expected = (zlib.crc32((exe + name).encode('utf-8')) | 0x80000000) & 0xFFFFFFFF
    assert parsed['appid'] == (explicit_id if explicit_id is not None else expected)
    assert parsed['computed_appid'] == expected
    assert parsed['appname'] == resolver.clean_display_name(name)
    assert len(parsed['appname']) <= 120


def _build_param_sfo(fields: dict[str, str | int]) -> bytes:
    """Construct a valid Sony PARAM.SFO binary buffer."""
    items = sorted(fields.items())
    header_size = 20
    index_size = len(items) * 16
    keys_buf = bytearray()
    data_buf = bytearray()
    index_entries = []
    for key, val in items:
        k_off = len(keys_buf)
        keys_buf.extend(key.encode("ascii") + b"\x00")
        d_off = len(data_buf)
        if isinstance(val, int):
            d_fmt = 0x0404
            raw = struct.pack("<I", val & 0xFFFFFFFF)
            d_len = 4
            d_max = 4
        else:
            d_fmt = 0x0204
            raw = val.encode("utf-8") + b"\x00"
            d_len = len(raw)
            d_max = ((d_len + 3) // 4) * 4
            raw = raw.ljust(d_max, b"\x00")
        data_buf.extend(raw)
        index_entries.append((k_off, d_fmt, d_len, d_max, d_off))
    key_table_start = header_size + index_size
    while (key_table_start + len(keys_buf)) % 4 != 0:
        keys_buf.append(0)
    data_table_start = key_table_start + len(keys_buf)
    out = bytearray()
    out.extend(b"\x00PSF")
    out.extend(struct.pack("<IIII", 0x00000101, key_table_start, data_table_start, len(items)))
    for entry in index_entries:
        out.extend(struct.pack("<HHIII", *entry))
    out.extend(keys_buf)
    out.extend(data_buf)
    return bytes(out)


class NonSteamAndEmulatorsTests(unittest.TestCase):
    def test_shortcuts_vdf_parser_and_malformed_guards(self):
        import non_steam_resolver as nsr

        raw = _build_bvdf_shortcuts([
            {
                "appid": 2167188643,
                "AppName": "DEATH STRANDING DIRECTOR'S CUT (Epic)",
                "Exe": '"/fake/secret_user/EpicGamesLauncher.exe"',
                "LaunchOptions": "com.epicgames.launcher://apps/test",
                "tags": ["Epic"],
            },
            {
                "appid": 3100000001,
                "AppName": "Demon's Souls",
                "Exe": '"/opt/rpcs3/rpcs3.AppImage"',
                "LaunchOptions": "--no-gui /roms/ps3/BLUS30443/PS3_GAME/USRDIR/EBOOT.BIN",
                "tags": ["PS3"],
            },
        ])
        entries = nsr.parse_shortcuts_vdf(raw)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["appid"], 2167188643)
        self.assertEqual(entries[1]["appid"], 3100000001)

        # Malformed / truncated / oversized inputs fail closed cleanly
        for bad in (b"", b"\x00\x01", b"\xff" * 64, b"\x00a\x00" * 50, b"x" * (5 * 1024 * 1024)):
            self.assertEqual(nsr.parse_shortcuts_vdf(bad), [])

    def test_resolve_non_steam_epic_gog_and_emulators_no_path_leak(self):
        import non_steam_resolver as nsr

        with tempfile.TemporaryDirectory(prefix="nsr_test_") as td:
            ud = Path(td) / "userdata"
            cfg = ud / "12345678" / "config"
            cfg.mkdir(parents=True)
            vdf = _build_bvdf_shortcuts([
                {
                    "appid": 2900000001,
                    "AppName": "Cyberpunk 2077 (GOG)",
                    "Exe": '"/opt/secret_alice/GOG/Cyberpunk/bin/Cyberpunk2077.exe"',
                    "LaunchOptions": "--gog-galaxy",
                    "tags": ["GOG"],
                },
                {
                    "appid": 2900000002,
                    "AppName": "Uncharted: Drake's Fortune",
                    "Exe": '"/opt/secret_alice/emulators/shadPS4.exe"',
                    "LaunchOptions": "/opt/secret_alice/roms/CUSA02344/eboot.bin",
                    "tags": ["PS4"],
                },
                {
                    "appid": 2900000003,
                    "AppName": "Shadow of the Colossus",
                    "Exe": '"/opt/secret_alice/PCSX2/pcsx2-qt.exe"',
                    "LaunchOptions": "/roms/SLUS-21287.iso",
                    "tags": ["PS2"],
                },
            ])
            (cfg / "shortcuts.vdf").write_bytes(vdf)

            known = {1091500, 1850570, 367520}
            cp = nsr.resolve_shortcut(2900000001, userdata_dirs=[ud], known_reader_appids=known)
            self.assertTrue(cp["is_non_steam"])
            self.assertEqual(cp["matched_reader_appid"], 1091500)
            self.assertEqual(cp["store"], "gog")
            self.assertIsNone(cp["emulator"])
            self.assertNotIn("secret_alice", json.dumps(cp))
            self.assertNotIn("12345678", json.dumps(cp))

            ps4 = nsr.resolve_shortcut(2900000002, userdata_dirs=[ud], known_reader_appids=known)
            self.assertTrue(ps4["is_non_steam"])
            self.assertEqual(ps4["emulator"], "shadps4")
            self.assertEqual(ps4["title_id"], "CUSA02344")
            self.assertIsNone(ps4["matched_reader_appid"])
            self.assertNotIn("secret_alice", json.dumps(ps4))

            ps2 = nsr.resolve_shortcut(2900000003, userdata_dirs=[ud], known_reader_appids=known)
            self.assertEqual(ps2["emulator"], "pcsx2")
            self.assertEqual(ps2["title_id"], "SLUS-21287")
            self.assertNotIn("secret_alice", json.dumps(ps2))

    def test_user_links_atomic_persistence_and_validation(self):
        import non_steam_resolver as nsr

        with tempfile.TemporaryDirectory(prefix="nsr_links_") as td:
            data_dir = Path(td)
            res = nsr.set_user_link(
                data_dir, 2167188643,
                {"reader_appid": 1850570, "emulator": "rpcs3", "title_id": "BLUS30443", "ra_game_id": 1234},
            )
            self.assertTrue(res["ok"])
            loaded = nsr.load_user_links(data_dir)
            self.assertEqual(loaded["2167188643"]["title_id"], "BLUS30443")
            self.assertEqual(loaded["2167188643"]["ra_game_id"], 1234)

            # Invalid inputs rejected
            with self.assertRaises(ValueError):
                nsr.set_user_link(data_dir, 2167188643, {"emulator": "../evil"})
            with self.assertRaises(ValueError):
                nsr.set_user_link(data_dir, 2167188643, {"title_id": "../../etc/passwd"})
            with self.assertRaises(ValueError):
                nsr.set_user_link(data_dir, -1, {"emulator": "rpcs3"})

            # Clear removes entry cleanly
            nsr.set_user_link(data_dir, 2167188643, None)
            self.assertEqual(nsr.load_user_links(data_dir), {})

    def test_param_sfo_and_emulator_save_readers(self):
        import emulator_saves as es

        # Corrupt inputs fail closed
        for bad in (b"", b"NOPE" * 10, b"\x00PSF" + b"\xff" * 40):
            self.assertEqual(es.parse_param_sfo(bad), {})

        sfo = _build_param_sfo({
            "TITLE": "Demon's Souls",
            "SUB_TITLE": "Boletarian Palace 1-2",
            "DETAIL": "Soul Level 24 · Playtime 08:15",
            "PARENTAL_LEVEL": 7,
        })
        parsed = es.parse_param_sfo(sfo)
        self.assertEqual(parsed["TITLE"], "Demon's Souls")
        self.assertEqual(parsed["SUB_TITLE"], "Boletarian Palace 1-2")
        self.assertEqual(parsed["PARENTAL_LEVEL"], 7)

        with tempfile.TemporaryDirectory(prefix="emu_saves_") as td:
            root = Path(td)
            # RPCS3 save slot
            rpcs3_dir = root / "rpcs3"
            slot = rpcs3_dir / "BLUS30443-AUTOSAVE"
            slot.mkdir(parents=True)
            (slot / "PARAM.SFO").write_bytes(sfo)

            res = es.read_emulator_save("rpcs3", title_id="BLUS30443", roots_override={"rpcs3": [rpcs3_dir]})
            self.assertIsNotNone(res)
            self.assertEqual(res["save"]["place"], "Boletarian Palace 1-2")
            self.assertEqual(res["sub"], "RPCS3 (PS3)")
            self.assertNotIn(td, json.dumps(res))

            # shadPS4 nested sce_sys/param.sfo
            ps4_dir = root / "shadps4"
            ps4_slot = ps4_dir / "CUSA02344" / "save01" / "sce_sys"
            ps4_slot.mkdir(parents=True)
            (ps4_slot / "param.sfo").write_bytes(_build_param_sfo({
                "TITLE": "Uncharted 2",
                "SUB_TITLE": "Chapter 6: Desperate Times",
                "DETAIL": "Treasures: 18/100",
            }))
            res_ps4 = es.read_emulator_save("shadps4", title_id="CUSA02344", roots_override={"shadps4": [ps4_dir]})
            self.assertIsNotNone(res_ps4)
            self.assertEqual(res_ps4["save"]["place"], "Chapter 6: Desperate Times")
            self.assertNotIn(td, json.dumps(res_ps4))

            # PCSX2 savestate by PS2 serial
            ps2_dir = root / "pcsx2"
            ps2_dir.mkdir(parents=True)
            (ps2_dir / "SLUS-21287 (01234567).01.p2s").write_bytes(b"PCSX2STATE")
            res_ps2 = es.read_emulator_save("pcsx2", title_id="SLUS-21287", roots_override={"pcsx2": [ps2_dir]})
            self.assertIsNotNone(res_ps2)
            self.assertEqual(res_ps2["save"]["progress"]["slot_count"], 1)
            self.assertNotIn(td, json.dumps(res_ps2))

            # PPSSPP PARAM.SFO
            psp_dir = root / "ppsspp" / "ULUS105660000"
            psp_dir.mkdir(parents=True)
            (psp_dir / "PARAM.SFO").write_bytes(_build_param_sfo({
                "TITLE": "Persona 3 Portable",
                "SAVEDATA_TITLE": "Tartarus Floor 42",
                "DETAIL": "Day 06/18",
            }))
            res_psp = es.read_emulator_save("ppsspp", title_id="ULUS10566", roots_override={"ppsspp": [root / "ppsspp"]})
            self.assertIsNotNone(res_psp)
            self.assertEqual(res_psp["save"]["place"], "Tartarus Floor 42")
            self.assertNotIn(td, json.dumps(res_psp))

            # Universal custom emulator root via DATA/custom_emu_roots.json and 16-hex TitleID extraction
            import non_steam_resolver as nsr
            self.assertEqual(nsr.extract_title_id("Game [A1B2C3D4E5F60001]", emulator="custom"), "A1B2C3D4E5F60001")
            self.assertIsNone(nsr.extract_title_id("0000000000000000", emulator="custom"))
            custom_data = root / "custom_data"
            custom_data.mkdir()
            custom_saves = root / "custom_root"
            (custom_saves / "A1B2C3D4E5F60001" / "0").mkdir(parents=True)
            (custom_saves / "A1B2C3D4E5F60001" / "0" / "slot1.bin").write_bytes(b"DATA")
            (custom_data / "custom_emu_roots.json").write_text(json.dumps([str(custom_saves)]), encoding="utf-8")
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                res_custom = es.read_emulator_save("custom", title_id="A1B2C3D4E5F60001", data_dir=custom_data)
            self.assertIsNotNone(res_custom)
            self.assertEqual(res_custom["sub"], "Custom Emulator")
            self.assertEqual(res_custom["save"]["progress"]["slot_count"], 1)
            self.assertNotIn(td, json.dumps(res_custom))
            # Regression (VERIFY-R10 #7): custom emulator label & sub localize in all 7 languages
            for lg, expected_lbl in (
                ("ru", "Свой эмулятор"),
                ("uk", "Власний емулятор"),
                ("de", "Eigener Emulator"),
                ("es", "Emulador personalizado"),
                ("pt-br", "Emulador personalizado"),
                ("zh-cn", "自定义模拟器"),
                ("en", "Custom Emulator"),
            ):
                with mock.patch.dict(os.environ, {"CONTINUE_LANG": lg}):
                    res_lg = es.read_emulator_save("custom", title_id="A1B2C3D4E5F60001", data_dir=custom_data)
                self.assertEqual(res_lg["sub"], expected_lbl)
                self.assertEqual(res_lg["facts"][0]["value"], expected_lbl)
            # Corrupt custom_emu_roots.json fails closed
            (custom_data / "custom_emu_roots.json").write_text("{bad json", encoding="utf-8")
            self.assertEqual(es.load_custom_emu_roots(custom_data), [])

            # Regression (VERIFY #1): short/unrelated saves & numbered sequels must NEVER false-match
            ra_dir = root / "retroarch_fp"
            ra_dir.mkdir()
            (ra_dir / "a.srm").write_bytes(b"SRAM")
            self.assertIsNone(es.read_emulator_save("retroarch", display_name="Castlevania", roots_override={"retroarch": [ra_dir]}))
            (ra_dir / "Castlevania (USA).srm").write_bytes(b"SRAM")
            res_ra = es.read_emulator_save("retroarch", display_name="Castlevania", roots_override={"retroarch": [ra_dir]})
            self.assertIsNotNone(res_ra)
            self.assertEqual(res_ra["save"]["progress"]["slot_count"], 1)

            rpcs3_fp = root / "rpcs3_fp"
            (rpcs3_fp / "1").mkdir(parents=True)
            (rpcs3_fp / "1" / "PARAM.SFO").write_bytes(_build_param_sfo({"TITLE": "Z", "SUB_TITLE": "Junk"}))
            self.assertIsNone(es.read_emulator_save("rpcs3", display_name="Resident Evil 1", roots_override={"rpcs3": [rpcs3_fp]}))
            (rpcs3_fp / "BLUS30001").mkdir(parents=True)
            (rpcs3_fp / "BLUS30001" / "PARAM.SFO").write_bytes(_build_param_sfo({"TITLE": "God of War", "SUB_TITLE": "Athens"}))
            self.assertIsNone(es.read_emulator_save("rpcs3", display_name="God of War III", roots_override={"rpcs3": [rpcs3_fp]}))
            (rpcs3_fp / "BCUS98111").mkdir(parents=True)
            (rpcs3_fp / "BCUS98111" / "PARAM.SFO").write_bytes(_build_param_sfo({"TITLE": "God of War III", "SUB_TITLE": "Mount Olympus"}))
            res_gow3 = es.read_emulator_save("rpcs3", display_name="God of War III", roots_override={"rpcs3": [rpcs3_fp]})
            self.assertIsNotNone(res_gow3)
            self.assertEqual(res_gow3["save"]["place"], "Mount Olympus")

            # Regression (VERIFY-R9 #1 & VERIFY-R10 #3): unnumbered subtitle sequels and
            # standalone 'world'/'ultimate'/'game'/'of'/'the'/'year' titles MUST NOT cross-match,
            # while legitimate trailing edition/remaster/region qualifiers DO match.
            self.assertIsNone(es.read_emulator_save("rpcs3", display_name="God of War: Ascension", roots_override={"rpcs3": [rpcs3_fp]}))
            for a, b in (
                ("God of War", "God of War: Chains of Olympus"),
                ("Hollow Knight", "Hollow Knight: Silksong"),
                ("Ratchet & Clank", "Ratchet & Clank: Going Commando"),
                ("Batman", "LEGO Batman"),
                ("Souls", "Dark Souls"),
                ("Monster Hunter", "Monster Hunter: World"),
                ("Super Mario", "Super Mario World"),
                ("Super Mario World (USA)", "Super Mario"),
                ("Digimon", "Digimon World"),
                ("Pac-Man", "Pac-Man World"),
                ("Super Smash Bros.", "Super Smash Bros. Ultimate"),
                ("Warcraft", "World of Warcraft"),
                ("Thrones", "Game of Thrones"),
                ("X", "X (World)"),
                ("It", "It (World)"),
                ("Street Fighter", "Street Fighter Collection"),
                ("Final Fantasy", "Final Fantasy Collection"),
                ("Sonic", "Sonic Collection"),
                ("Wreck", "Wreck-It"),
                ("God of War", "God of War (2018)"),
                ("Doom", "Doom II (USA)"),
                ("Doom", "Doom Eternal"),
            ):
                self.assertEqual(nsr.title_match_rank(a, b), 0, f"False match: {a!r} vs {b!r}")
                self.assertEqual(nsr.title_match_rank(b, a), 0, f"False match: {b!r} vs {a!r}")
            for a, b in (
                ("God of War III Remastered", "God of War III"),
                ("Bloodborne Game of the Year Edition", "Bloodborne"),
                ("Super Mario World (USA)", "Super Mario World"),
                ("Super Mario World (USA) (Rev 1) [!]", "Super Mario World"),
                ("Final Fantasy VII (USA) (Disc 1)", "Final Fantasy VII"),
                ("Super Mario Bros. (World)", "Super Mario Bros."),
                ("Castlevania (En,Fr,De,Es,It)", "Castlevania"),
                ("Super Smash Bros. Ultimate Edition", "Super Smash Bros."),
                ("Death Stranding Director's Cut", "Death Stranding"),
                ("Hollow Knight (Epic)", "Hollow Knight"),
                # Regression (VERIFY-R12 #2): 3-4 char game titles with bracketed ROM/No-Intro tags match cleanly
                ("Halo (World)", "Halo"),
                ("Doom (USA)", "Doom"),
                ("Myst (USA) (Rev A)", "Myst"),
                ("ICO (USA)", "ICO"),
                ("Gris (En,Fr,De)", "Gris"),
                ("Fez [Europe]", "Fez"),
                ("Rez (Japan)", "Rez"),
                ("Gex (USA) (v1.02)", "Gex"),
                # Regression (VERIFY-R13 #8a): No-Intro hyphenated/2-letter region & script tags
                ("Celeste (En,Fr,De,Es,It,Pt-BR,Ru,Ja,Zh-Hans)", "Celeste"),
                ("Doom (US)", "Doom"),
                ("Rez (EU)", "Rez"),
                ("Myst (AU)", "Myst"),
                # Regression (VERIFY-R14 #8d): Redump/GoodTools region codes
                ("Chrono Trigger (NTSC-U)", "Chrono Trigger"),
                ("Chrono Trigger (NTSC-J)", "Chrono Trigger"),
                ("Chrono Trigger (PAL-M)", "Chrono Trigger"),
                ("Super Metroid (JU) [!]", "Super Metroid"),
                ("Super Metroid (U)", "Super Metroid"),
                ("Super Metroid (E)", "Super Metroid"),
                ("Super Metroid (J)", "Super Metroid"),
                ("Super Metroid (UE) (Rev 1)", "Super Metroid"),
            ):
                self.assertEqual(nsr.title_match_rank(a, b), 1, f"Expected edition match: {a!r} vs {b!r}")
            # End-to-end custom emulator save lookup for 4-char ROM filename "Doom (USA).srm" & ".state.auto" (VERIFY-R12 #2 & R13 #8a)
            # plus Regression (VERIFY-R14 #1): RetroArch/EmuDeck .state.png thumbnails & ROM/artwork files MUST NOT count as saves.
            doom_dir = root / "doom_roms"
            doom_dir.mkdir()
            (doom_dir / "Doom (USA).srm").write_bytes(b"DOOMSAVE")
            (doom_dir / "Doom (USA).state.auto").write_bytes(b"DOOMSTATE")
            (doom_dir / "Doom (USA).state.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (doom_dir / "Doom (USA).state.auto.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (doom_dir / "Doom (USA).sfc").write_bytes(b"ROMBYTES")
            (doom_dir / "Doom (USA).sfc.bak").write_bytes(b"ROMBAK")
            doom_res = es.read_emulator_save("custom", display_name="Doom", roots_override={"custom": [doom_dir]})
            self.assertIsNotNone(doom_res)
            self.assertEqual(doom_res["save"]["progress"]["slot_count"], 2)

            ra_states = root / "ra_states_thumbs"
            ra_states.mkdir()
            (ra_states / "Doom (USA).state").write_bytes(b"STATE1")
            (ra_states / "Doom (USA).state.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (ra_states / "Doom (USA).state.auto").write_bytes(b"STATE2")
            (ra_states / "Doom (USA).state.auto.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            ra_res = es.read_emulator_save("retroarch", display_name="Doom", roots_override={"retroarch": [ra_states]})
            self.assertIsNotNone(ra_res)
            self.assertEqual(ra_res["save"]["progress"]["slot_count"], 2)

            rom_only = root / "rom_only_dir"
            rom_only.mkdir()
            (rom_only / "Doom (USA).sfc").write_bytes(b"ROM")
            (rom_only / "Doom (USA).png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (rom_only / "SLUS-21287.iso").write_bytes(b"ISO")
            (rom_only / "SLUS-21287.iso.zst").write_bytes(b"ZSTISO")
            self.assertIsNone(es.read_emulator_save("custom", display_name="Doom", roots_override={"custom": [rom_only]}))
            self.assertIsNone(es.read_emulator_save("pcsx2", title_id="SLUS-21287", roots_override={"pcsx2": [rom_only]}))
            # Regression (VERIFY-R15 #6): TitleID folder with only ROM/cover/config/.iso.zst returns None; real ZSNES .zst works
            tid_rom_dir = root / "tid_roms" / "SLUS-21287"
            tid_rom_dir.mkdir(parents=True)
            (tid_rom_dir / "SLUS-21287.iso").write_bytes(b"ISO")
            (tid_rom_dir / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (tid_rom_dir / "game.state.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (tid_rom_dir / "settings.ini").write_text("[cfg]\n", encoding="utf-8")
            (tid_rom_dir / "SLUS-21287.iso.zst").write_bytes(b"ZSTISO")
            self.assertIsNone(es.read_emulator_save("pcsx2", title_id="SLUS-21287", roots_override={"pcsx2": [root / "tid_roms"]}))
            zsnes_dir = root / "zsnes_states"
            zsnes_dir.mkdir()
            (zsnes_dir / "Chrono Trigger (USA).zst").write_bytes(b"ZSNESSTATE")
            zsnes_res = es.read_emulator_save("custom", display_name="Chrono Trigger", roots_override={"custom": [zsnes_dir]})
            self.assertIsNotNone(zsnes_res)
            self.assertEqual(zsnes_res["save"]["progress"]["slot_count"], 1)

            # Regression (VERIFY-R9 #2 & VERIFY-R10 #1): real Dolphin GC/Wii roots WITHOUT roots_override,
            # deep Wii/title/00010000/<hex_tid>/data/banner.bin, StateSaves 4-char stem & AB_C rejection.
            fake_home = root / "dolphin_home"
            gc_real = fake_home / "Documents" / "Dolphin Emulator" / "GC" / "USA" / "Card A"
            gc_real.mkdir(parents=True)
            (gc_real / "01-GALE-SuperSmashBros0110290334.gci").write_bytes(b"GCISAVE")
            wii_hex_real = fake_home / "Documents" / "Dolphin Emulator" / "Wii" / "title" / "00010000" / "524d4745" / "data"
            wii_hex_real.mkdir(parents=True)
            (wii_hex_real / "banner.bin").write_bytes(b"WIIHEX")
            # Also add content/title.tmd under RMGE and an unplayed WAD under 00010001/<WR9E>/content/ with NO data/
            wii_rmge_content = fake_home / "Documents" / "Dolphin Emulator" / "Wii" / "title" / "00010000" / "524d4745" / "content"
            wii_rmge_content.mkdir(parents=True)
            (wii_rmge_content / "title.tmd").write_bytes(b"TMD")
            wii_unplayed_wad = fake_home / "Documents" / "Dolphin Emulator" / "Wii" / "title" / "00010001" / "57523945" / "content"
            wii_unplayed_wad.mkdir(parents=True)
            for fname in ("title.tmd", "00000000.app", "00000001.app"):
                (wii_unplayed_wad / fname).write_bytes(b"WAD")
            # Populate 75 GC .gci files before GALE so 01-GALE-* sits beyond index 64 (VERIFY-R11 #3)
            for idx in range(70):
                (gc_real / f"00-A{idx:03d}-DummyGame.gci").write_bytes(b"DUMMY")
            # Populate noisy Dolphin Wii system dirs (shared1/shared2/sys/ticket > 256 files) to ensure
            # Wii/title/00010000 priority still finds RMGE and never double-counts across nested roots.
            for noisy in ("shared1", "shared2", "sys", "ticket", "meta"):
                nd = fake_home / "Documents" / "Dolphin Emulator" / "Wii" / noisy
                nd.mkdir(parents=True, exist_ok=True)
                for idx in range(60):
                    (nd / f"sys_{idx:03d}.app").write_bytes(b"0")
            emu_wii_real = fake_home / "Emulation" / "saves" / "dolphin" / "Wii" / "RMCJ"
            emu_wii_real.mkdir(parents=True)
            (emu_wii_real / "GameData.bin").write_bytes(b"WIISAVE")
            states_real = fake_home / "Emulation" / "saves" / "dolphin" / "states"
            states_real.mkdir(parents=True)
            (states_real / "GZLE01.s01").write_bytes(b"SAVESTATE")
            if sys.platform != "win32":
                lin_gc = fake_home / ".local" / "share" / "dolphin-emu" / "GC" / "USA" / "Card A"
                lin_gc.mkdir(parents=True)
                for idx in range(70):
                    (lin_gc / f"00-A{idx:03d}-DummyGame.gci").write_bytes(b"DUMMY")
                (lin_gc / "01-GALE-SuperSmashBros0110290334.gci").write_bytes(b"GCISAVE")
                lin_wii = fake_home / ".local" / "share" / "dolphin-emu" / "Wii" / "title" / "00010000" / "524d4745" / "data"
                lin_wii.mkdir(parents=True)
                (lin_wii / "banner.bin").write_bytes(b"WIIHEX")
                lin_wad = fake_home / ".local" / "share" / "dolphin-emu" / "Wii" / "title" / "00010001" / "57523945" / "content"
                lin_wad.mkdir(parents=True)
                (lin_wad / "title.tmd").write_bytes(b"TMD")
            clean_env = {"APPDATA": str(root / "no_appdata"), "LOCALAPPDATA": str(root / "no_local")}
            with mock.patch.object(es, "_home_dir", return_value=fake_home), \
                 mock.patch.dict(os.environ, clean_env, clear=False):
                os.environ.pop("CONTINUE_EMU_DOLPHIN_DIR", None)
                real_roots = es._emu_save_roots("dolphin")
                self.assertTrue(any(p.name == "GC" for p in real_roots), f"Missing GC root: {real_roots}")
                self.assertTrue(any(p.name == "Wii" for p in real_roots), f"Missing Wii root: {real_roots}")
                self.assertIsNotNone(es.read_emulator_save("dolphin", title_id="GALE"))
                self.assertIsNotNone(es.read_emulator_save("dolphin", title_id="GALE01"))
                res_rmge = es.read_emulator_save("dolphin", title_id="RMGE")
                self.assertIsNotNone(res_rmge)
                self.assertEqual(res_rmge["save"]["progress"]["slot_count"], 1)
                # Installed WiiWare WAD with only content/title.tmd + .app and NO data/ MUST return None
                self.assertIsNone(es.read_emulator_save("dolphin", title_id="WR9E"))
                self.assertIsNotNone(es.read_emulator_save("dolphin", title_id="RMCJ"))
                self.assertIsNotNone(es.read_emulator_save("dolphin", title_id="GZLE"))
            self.assertTrue(nsr.title_id_matches("GALE01.s01", "GALE", is_file=True))
            self.assertTrue(nsr.title_id_matches("GALE01.state.auto", "GALE", is_file=True))
            self.assertTrue(nsr.title_id_matches("GALE01.state.bak", "GALE", is_file=True))
            self.assertFalse(nsr.title_id_matches("GALE01.state.png", "GALE", is_file=True))
            self.assertFalse(nsr.title_id_matches("GALEFOO.s01", "GALE", is_file=True))
            self.assertTrue(nsr.title_id_matches("SLUS_21287.01.p2s", "SLUS_21287", is_file=True))
            self.assertTrue(nsr.title_id_matches("SLUS-21287 (01234567).01.p2s", "SLUS_21287", is_file=True))
            self.assertFalse(nsr.title_id_matches("RMGEFOO", "RMGE", is_file=False))
            with self.assertRaises(ValueError):
                nsr.set_user_link(custom_data, 2900000199, {"emulator": "dolphin", "title_id": "AB_C"})

            # Regression (VERIFY-R9 #4): save_custom_emu_roots rejects non-existent dirs, supports append & 24 concurrent writes
            import concurrent.futures
            with self.assertRaises(ValueError):
                es.save_custom_emu_roots(custom_data, [str(root / "does_not_exist_dir")])
            extra_dir = root / "custom_root_2"
            extra_dir.mkdir()
            es.save_custom_emu_roots(custom_data, [str(custom_saves)])
            appended = es.save_custom_emu_roots(custom_data, [str(extra_dir)], append=True)
            self.assertEqual(appended["count"], 2)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                futs = [pool.submit(es.save_custom_emu_roots, custom_data, [str(custom_saves)]) for _ in range(24)]
                for f in futs:
                    self.assertTrue(f.result()["ok"])

            # Regression (VERIFY-R10 #4): 24 concurrent set_user_link calls for 24 distinct AppIDs
            # must succeed with 0 PermissionError and preserve ALL 24 links without lost updates.
            conc_links_dir = root / "conc_links"
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                link_futs = [
                    pool.submit(nsr.set_user_link, conc_links_dir, 2900001000 + i, {"emulator": "rpcs3", "title_id": f"BLUS3{i:04d}"})
                    for i in range(24)
                ]
                for f in link_futs:
                    self.assertTrue(f.result()["ok"])
            all_saved = nsr.load_user_links(conc_links_dir)
            self.assertEqual(len(all_saved), 24, f"Lost concurrent user links: {len(all_saved)}/24")

            # Regression (VERIFY-R10 #5 & #6b): 17th custom root raises ValueError (no silent drop),
            # case-insensitive Windows path deduplication avoids doubled slot counts, and UNC share
            # roots never leak server/share names in safe_root_label().
            lim_data = root / "custom_limit_data"
            lim_dirs = []
            for idx in range(17):
                d = root / f"croot_{idx:02d}"
                d.mkdir()
                lim_dirs.append(str(d))
            with self.assertRaises(ValueError):
                es.save_custom_emu_roots(lim_data, lim_dirs)
            saved16 = es.save_custom_emu_roots(lim_data, lim_dirs[:16])
            self.assertEqual(saved16["count"], 16)
            # Re-appending an existing folder is an idempotent no-op, while a 17th distinct folder raises
            idem16 = es.save_custom_emu_roots(lim_data, [lim_dirs[0]], append=True)
            self.assertEqual(idem16["count"], 16)
            with self.assertRaises(ValueError):
                es.save_custom_emu_roots(lim_data, [lim_dirs[16]], append=True)

            if sys.platform == "win32":
                case_data = root / "case_dedupe_data"
                case_dir = root / "CaseSaveDir"
                slot_dir = case_dir / "F1E2D3C4B5A60001"
                slot_dir.mkdir(parents=True)
                (slot_dir / "save0.bin").write_bytes(b"DATA")
                low_p = str(case_dir).lower()
                up_p = str(case_dir).upper()
                deduped = es.save_custom_emu_roots(case_data, [low_p, up_p])
                self.assertEqual(deduped["count"], 1)
                deduped_app = es.save_custom_emu_roots(case_data, [up_p], append=True)
                self.assertEqual(deduped_app["count"], 1)
                res_case = es.read_emulator_save("custom", title_id="F1E2D3C4B5A60001", data_dir=case_data)
                self.assertIsNotNone(res_case)
                self.assertEqual(res_case["save"]["progress"]["slot_count"], 1)

            for raw_unc in (
                r"\\NAS-PRIVATE\JohnSmith_Saves",
                "//NAS-PRIVATE/JohnSmith_Saves",
                r"\\?\UNC\NAS-PRIVATE\JohnSmith_Saves",
                r"\\.\UNC\NAS-PRIVATE\JohnSmith_Saves",
                "file://NAS-PRIVATE/JohnSmith_Saves",
                "file://NAS-PRIVATE/Users/AliceSmith",
                "\\\\NAS-PRIVATE\\Users\\AliceSmith",
                "\\\\NAS-PRIVATE\\home\\alicesmith",
                "smb://NAS-PRIVATE/JohnSmith_Saves",
                "smb://NAS-PRIVATE/Share?path=" + "/".join(["", "Users", "AliceSmith"]),
                "sftp://alice@nas-private/JohnSmith_Saves",
                "/".join(["sftp://alice@nas-private", "home", "alice"]),
                "/run/user/1000/gvfs/smb-share:server=nas-private,share=johnsmith_saves",
                "/".join(["", "run", "user", "1000", "gvfs", "sftp:host=nas-private,user=alicesmith", "home", "alicesmith"]),
                "/run/user/1000/kio-fuse-a1b2c3/smb/nas-private/johnsmith_saves",
                "/".join(["", "run", "user", "1000", "kio-fuse-a1b2c3", "sftp", "alicesmith@nas-private", "home", "alicesmith"]),
            ):
                unc_lbl = es.safe_root_label(raw_unc)
                self.assertEqual(unc_lbl, "network-share", f"Unexpected label for {raw_unc!r}: {unc_lbl!r}")
                self.assertNotIn("NAS-PRIVATE", unc_lbl)
                self.assertNotIn("nas-private", unc_lbl)
                self.assertNotIn("JohnSmith", unc_lbl)
                self.assertNotIn("johnsmith", unc_lbl)
                self.assertNotIn("alice", unc_lbl.lower())
            self.assertEqual(es.safe_root_label("smb://NAS-PRIVATE/Share/Saves?user=AliceSmith"), "Saves")
            self.assertEqual(es.safe_root_label("smb://NAS-PRIVATE/Share/Saves#AliceSmith"), "Saves")
            self.assertEqual(es.safe_root_label("C:" + os.sep + "Users" + os.sep + "AliceSmith"), "user-home")
            self.assertEqual(es.safe_root_label("/".join(["", "home", "alicesmith"])), "user-home")
            self.assertEqual(es.safe_root_label("/".join(["", "mnt", "c", "Users", "AliceSmith"])), "user-home")
            self.assertEqual(es.safe_root_label("\\\\wsl.localhost\\Ubuntu\\" + "home\\alicesmith"), "user-home")
            self.assertEqual(es.safe_root_label("\\\\wsl.localhost\\Ubuntu\\" + "home\\alicesmith\\Emulation"), "Emulation")
            self.assertEqual(es.safe_root_label("/".join(["", "media", "alicesmith"])), "media")
            self.assertEqual(es.safe_root_label("/".join(["", "run", "media", "alicesmith"])), "media")
            self.assertEqual(
                es.safe_root_label("/".join(["", "run", "user", "1000", "gvfs", "sftp:host=nas-private,user=alicesmith", "home", "alicesmith", "Emulation"])),
                "Emulation",
            )
            self.assertEqual(es.safe_root_label(r"\\NAS-PRIVATE\JohnSmith_Saves\EmuFolder"), "EmuFolder")
            self.assertEqual(es.safe_root_label(r"\\?\UNC\NAS-PRIVATE\JohnSmith_Saves\EmuFolder"), "EmuFolder")
            self.assertEqual(es.safe_root_label("smb://NAS-PRIVATE/JohnSmith_Saves/EmuFolder"), "EmuFolder")
            self.assertEqual(es.safe_root_label("/".join(["sftp://alice@nas-private", "home", "alice", "EmuFolder"])), "EmuFolder")
            self.assertEqual(es.safe_root_label("file://NAS-PRIVATE/JohnSmith_Saves/EmuFolder"), "EmuFolder")
            self.assertEqual(
                es.safe_root_label("/run/user/1000/gvfs/smb-share:server=nas-private,share=johnsmith_saves/EmuFolder"),
                "EmuFolder",
            )
            self.assertEqual(
                es.safe_root_label("/run/user/1000/kio-fuse-a1b2c3/smb/nas-private/johnsmith_saves/EmuFolder"),
                "EmuFolder",
            )
            self.assertEqual(es.safe_root_label(r"\\?\C:\\"), "C:")
            self.assertEqual(es.safe_root_label(r"\\?\C:\Games\Sample\MyEmu"), "MyEmu")
            self.assertEqual(es.safe_root_label(r"\\?\Volume{01234567-89ab-cdef-0123-456789abcdef}\\"), "volume")
            self.assertEqual(es.safe_root_label(r"\\?\Volume{01234567-89ab-cdef-0123-456789abcdef}\MySaves"), "MySaves")

            # Regression (VERIFY-R12 #4, R13 #4 & R14 #7): drive roots, OS system trees, bare user homes,
            # Volume GUID Windows, admin shares, WSL /mnt/c/Windows, udisks2 disk roots and bare gvfs/kio-fuse homes rejected.
            win_users_bare = "C:" + os.sep + "Users"
            win_user_home = "C:" + os.sep + "Users" + os.sep + "AliceSmith"
            posix_user_home = "/".join(["", "home", "alicesmith"])
            gvfs_sftp_home = "/".join(["", "run", "user", "1000", "gvfs", "sftp:host=nas-private,user=alicesmith", "home", "alicesmith"])
            kio_sftp_home = "/".join(["", "run", "user", "1000", "kio-fuse-a1b2c3", "sftp", "alicesmith@nas-private", "home", "alicesmith"])
            for bad_root in (
                "C:\\",
                r"\\?\C:\\",
                r"\\?\C:\Windows\System32",
                r"\\?\Volume{01234567-89ab-cdef-0123-456789abcdef}\Windows\System32",
                r"\\?\Volume{01234567-89ab-cdef-0123-456789abcdef}\Program Files",
                r"\\127.0.0.1\C$\Windows\System32",
                r"\\127.0.0.1\ADMIN$\System32",
                r"C:\Windows",
                r"C:\Program Files",
                win_users_bare,
                win_user_home,
                "/",
                "/etc",
                "/proc",
                "/home",
                posix_user_home,
                "/mnt",
                "/mnt/c",
                "/mnt/usb",
                "/mnt/c/Windows/System32",
                "/media",
                "/".join(["", "media", "alicesmith"]),
                "/".join(["", "media", "alicesmith", "SDCardRoot"]),
                "/media/deck/WinDrive/Windows/System32",
                "\\\\NAS-PRIVATE\\Users\\AliceSmith",
                "\\\\NAS-PRIVATE\\home\\alicesmith",
                "\\\\wsl.localhost\\Ubuntu\\" + "home\\alicesmith",
                "\\\\wsl.localhost\\Ubuntu\\etc",
                "/run",
                "/tmp",
                "/run/media/mmcblk0p1",
                "/run/media/deck/SDCardRoot",
                "/run/user/1000/gvfs/smb-share:server=nas,share=saves",
                gvfs_sftp_home,
                "/run/user/1000/kio-fuse-a1b2c3/smb/nas-private/johnsmith_saves",
                kio_sftp_home,
                "/var",
                "/var/log",
                r"\\NAS-PRIVATE\ShareOnly",
            ):
                self.assertTrue(es._is_forbidden_custom_root(bad_root), f"Must forbid {bad_root!r}")
            for ok_root in (
                r"C:\Games\MyEmuSaves",
                win_user_home + os.sep + "Emulation",
                posix_user_home + "/Emulation",
                "/run/media/mmcblk0p1/Emulation",
                "/run/media/deck/SDCardRoot/Emulation",
                "/".join(["", "media", "alicesmith", "SDCardRoot", "Emulation"]),
                "/mnt/usb/MyEmu",
                "\\\\NAS-PRIVATE\\Users\\AliceSmith\\Emulation",
                "\\\\wsl.localhost\\Ubuntu\\" + "home\\alicesmith\\Emulation",
                "/tmp/my_saves",
                "/run/user/1000/gvfs/smb-share:server=nas,share=saves/MyEmu",
                gvfs_sftp_home + "/Emulation",
                "/run/user/1000/kio-fuse-a1b2c3/smb/nas-private/johnsmith_saves/MyEmu",
                kio_sftp_home + "/Emulation",
            ):
                self.assertFalse(es._is_forbidden_custom_root(ok_root), f"Must allow {ok_root!r}")
            forbid_data = root / "forbid_roots_data"
            if sys.platform == "win32":
                for real_bad in ("C:\\", r"\\?\C:\Windows\System32", r"C:\Windows", win_users_bare):
                    if Path(real_bad).is_dir():
                        with self.assertRaises(ValueError, msg=f"save_custom_emu_roots must reject {real_bad!r}"):
                            es.save_custom_emu_roots(forbid_data, [real_bad])
            else:
                for real_bad in ("/", "/etc", "/proc"):
                    if Path(real_bad).is_dir():
                        with self.assertRaises(ValueError, msg=f"save_custom_emu_roots must reject {real_bad!r}"):
                            es.save_custom_emu_roots(forbid_data, [real_bad])
            # Also verify load_custom_emu_roots filters tampered system/root entries out of JSON
            forbid_data.mkdir(parents=True, exist_ok=True)
            valid_sub = root / "allowed_emu_sub"
            valid_sub.mkdir()
            (forbid_data / "custom_emu_roots.json").write_text(
                json.dumps({"roots": ["C:\\", r"C:\Windows\System32", "/etc", str(valid_sub)]}),
                encoding="utf-8",
            )
            loaded_filtered = es.load_custom_emu_roots(forbid_data)
            self.assertEqual(loaded_filtered, [valid_sub])

    def test_plugin_rpc_and_get_card_non_steam_routing(self):
        plugin_dir = ROOT / "plugin"
        if str(plugin_dir) not in sys.path:
            sys.path.insert(0, str(plugin_dir))

        with tempfile.TemporaryDirectory(prefix="nsr_plugin_") as td:
            temporary = Path(td)
            decky = types.ModuleType("decky")
            decky.DECKY_PLUGIN_RUNTIME_DIR = str(temporary)
            decky.logger = logging.getLogger("test-nsr-plugin")
            aiohttp = types.ModuleType("aiohttp")
            aiohttp.ClientSession = lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
            aiohttp.ClientTimeout = lambda *a, **k: None
            old_decky = sys.modules.get("decky")
            old_aiohttp = sys.modules.get("aiohttp")
            sys.modules["decky"] = decky
            sys.modules["aiohttp"] = aiohttp
            try:
                spec = importlib.util.spec_from_file_location("test_nsr_main", plugin_dir / "main.py")
                main_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(main_mod)
                main_mod.DATA = str(temporary)
                plugin = main_mod.Plugin()

                async def _exercise():
                    await plugin._main()
                    bad = await plugin.set_non_steam_link("bad", {"emulator": "rpcs3"})
                    self.assertFalse(bad["ok"])
                    saved = await plugin.set_non_steam_link(2900000099, {"emulator": "rpcs3", "title_id": "BLUS30443"})
                    self.assertTrue(saved["ok"])
                    got = await plugin.get_non_steam_link(2900000099, "Demon's Souls")
                    self.assertTrue(got["ok"])
                    self.assertEqual(got["resolved"]["emulator"], "rpcs3")
                    self.assertEqual(got["resolved"]["title_id"], "BLUS30443")

                    rpcs3_dir = temporary / "rpcs3_saves"
                    slot = rpcs3_dir / "BLUS30443-SLOT0"
                    slot.mkdir(parents=True)
                    (slot / "PARAM.SFO").write_bytes(_build_param_sfo({
                        "TITLE": "Demon's Souls",
                        "SUB_TITLE": "Shrine of Storms 4-1",
                        "DETAIL": "SL 35",
                    }))
                    with mock.patch.dict(os.environ, {"CONTINUE_EMU_RPCS3_DIR": str(rpcs3_dir)}):
                        card = await plugin.get_card(2900000099, "Demon's Souls")
                    self.assertEqual(card["progress_state"], "ready")
                    self.assertEqual(card["block"]["title"], "Shrine of Storms 4-1")
                    self.assertNotIn(td, json.dumps(card))

                    # Universal "custom" emulator slot via set_custom_emu_roots / get_custom_emu_roots RPCs + 16-hex TitleID
                    custom_root = temporary / "custom_emu_saves"
                    nested_save = custom_root / "user" / "A1B2C3D4E5F60001" / "slot0"
                    nested_save.mkdir(parents=True)
                    (nested_save / "progress.sav").write_bytes(b"SAVEDATA")
                    bad_roots = await plugin.set_custom_emu_roots(["relative/bad"])
                    self.assertFalse(bad_roots["ok"])
                    set_roots = await plugin.set_custom_emu_roots([str(custom_root)])
                    self.assertTrue(set_roots["ok"])
                    self.assertEqual(set_roots["count"], 1)
                    self.assertEqual(set_roots["names"], ["custom_emu_saves"])
                    self.assertNotIn(td, json.dumps(set_roots))
                    got_roots = await plugin.get_custom_emu_roots()
                    self.assertTrue(got_roots["ok"])
                    self.assertEqual(got_roots["count"], 1)
                    self.assertNotIn(td, json.dumps(got_roots))
                    # NUL bytes, newlines, and parent traversal rejected by set_custom_emu_roots
                    for bad_root in ([str(custom_root) + "\x00evil"], [str(custom_root) + "\nevil"], [str(custom_root / ".." / "other")]):
                        bad_res = await plugin.set_custom_emu_roots(bad_root)
                        self.assertFalse(bad_res["ok"], f"Expected rejection for {bad_root!r}")
                    saved_c = await plugin.set_non_steam_link(
                        2900000105, {"emulator": "custom", "title_id": "A1B2C3D4E5F60001"}
                    )
                    self.assertTrue(saved_c["ok"])
                    with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                        card_c = await plugin.get_card(2900000105, "Custom Title")
                    self.assertEqual(card_c["progress_state"], "ready")
                    self.assertEqual(card_c["block"]["sub"], "Custom Emulator")
                    self.assertNotIn(td, json.dumps(card_c))
                    with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}):
                        card_c_ru = await plugin.get_card(2900000105, "Custom Title")
                    self.assertEqual(card_c_ru["block"]["sub"], "Свой эмулятор")
                    # Limit exceeded returns explicit error='limit_reached'
                    many_dirs = []
                    for i in range(17):
                        md = temporary / f"rpc_croot_{i:02d}"
                        md.mkdir()
                        many_dirs.append(str(md))
                    lim_rpc = await plugin.set_custom_emu_roots(many_dirs)
                    self.assertFalse(lim_rpc["ok"])
                    self.assertEqual(lim_rpc["error"], "limit_reached")

                    # Regression (VERIFY-R11 #4): built-in reader AppID (367520 Hollow Knight) honors
                    # user-configured custom emulator & ra_game_id link in get_card() when PC save is absent.
                    # Credential changes invalidate old caches; seed the current user's envelope afterwards.
                    self.assertTrue((await plugin.set_ra_credentials("TestUser", "TESTKEY1234567890ABCD"))["ok"])
                    ra_cache = temporary / "ra_cache"
                    ra_cache.mkdir(parents=True, exist_ok=True)
                    (ra_cache / "9911.json").write_text(json.dumps({
                        "username": "testuser",
                        "payload": {
                            "Title": "Hollow Knight Custom",
                            "Achievements": {
                                "1": {"Title": "First Boss", "Description": "Win", "Points": 10, "DateEarned": "2026-12-01 10:00:00"},
                                "2": {"Title": "Second Boss", "Description": "Win", "Points": 25},
                            },
                        },
                    }), encoding="utf-8")
                    await plugin.set_setting("ra_enabled", True)
                    await plugin.set_non_steam_link(
                        367520, {"emulator": "custom", "title_id": "A1B2C3D4E5F60001", "ra_game_id": 9911}
                    )
                    with mock.patch.object(main_mod.deck_saves, "read", return_value=None), \
                         mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}):
                        card_builtin = await plugin.get_card(367520, "Hollow Knight")
                    self.assertEqual(card_builtin["progress_state"], "ready")
                    self.assertEqual(card_builtin["block"]["sub"], "Custom Emulator")
                    self.assertIsNotNone(card_builtin.get("trophies_summary"))
                    self.assertEqual(card_builtin["trophies_summary"]["source"], "retroachievements")
                    self.assertEqual(card_builtin["trophies_summary"]["unlocked"], 1)

                    # Frontend UI wiring & zero innerHTML guard for NonSteamAndCommunityControls
                    idx_src = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")
                    ns_seg = idx_src[idx_src.index("function NonSteamAndCommunityControls("):idx_src.index("const SH2_ECG_CSS")]
                    self.assertNotIn("innerHTML", ns_seg)
                    self.assertNotIn("eval(", ns_seg)
                    self.assertIn("set_non_steam_link", ns_seg)
                    self.assertIn("import_community_reader", ns_seg)
                    self.assertIn("get_custom_emu_roots", ns_seg)
                    self.assertIn("set_custom_emu_roots", ns_seg)
                    self.assertIn("non_steam_emu_custom", idx_src)
                    bp_js = (ROOT / "pc" / "bp_public_settings.js").read_text(encoding="utf-8")
                    self.assertIn("NonSteamAndCommunityControls", bp_js)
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

    def test_r17_bazzite_var_home_file_localhost_and_iso_zst_backups(self):
        """Regression (VERIFY-R16 #7): Bazzite /var/home/<user>, file://localhost privacy, and .iso.zst.bak/.auto filtering."""
        import emulator_saves as es

        user_tok = "alice" + "smith"
        bazzite_home = "/".join(["", "var", "home", user_tok])
        bazzite_sub = "/".join(["", "var", "home", user_tok, "Emulation", "saves"])
        wsl_bazzite = "\\\\" + "\\".join(["wsl.localhost", "Bazzite", "var", "home", user_tok])
        file_mnt = "file://localhost/" + "/".join(["mnt", "c", "Users", "Alice" + "Smith"])
        file_media = "file://localhost/" + "/".join(["media", user_tok])
        file_run_media = "file://localhost/" + "/".join(["run", "media", user_tok])

        self.assertTrue(es._is_forbidden_custom_root(bazzite_home))
        self.assertTrue(es._is_forbidden_custom_root("/var/home"))
        self.assertTrue(es._is_forbidden_custom_root(wsl_bazzite))
        self.assertFalse(es._is_forbidden_custom_root(bazzite_sub))

        self.assertEqual(es.safe_root_label(bazzite_home), "user-home")
        self.assertEqual(es.safe_root_label(wsl_bazzite), "user-home")
        self.assertEqual(es.safe_root_label(file_mnt), "user-home")
        self.assertEqual(es.safe_root_label(file_media), "media")
        self.assertEqual(es.safe_root_label(file_run_media), "media")
        for sample in (bazzite_home, wsl_bazzite, file_mnt, file_media, file_run_media):
            self.assertNotIn("alice", es.safe_root_label(sample).lower(), sample)

        # .iso.zst.bak / .iso.zst.auto rejected as compressed disk backups; ZSNES .zst.bak stays valid
        for bad_name in ("SLUS-21287.iso.zst.bak", "SLUS-21287.iso.zst.auto", "game.chd.zst.bak", "disk.tar.zst.auto"):
            self.assertFalse(es._is_save_file_candidate(Path(bad_name)), bad_name)
            self.assertTrue(es._is_title_dir_non_save(Path(bad_name)), bad_name)
        for good_name in ("SuperMetroid.zst.bak", "SuperMetroid.zst.auto", "slot1.srm.bak", "GALE01.state.auto"):
            self.assertTrue(es._is_save_file_candidate(Path(good_name)), good_name)
            self.assertFalse(es._is_title_dir_non_save(Path(good_name)), good_name)

    def test_r18_wsl_file_uri_percent_encoding_and_ostree_var_mnt_roothome(self):
        """Regression (VERIFY-R17 #6): file://wsl.localhost, percent-encoded file:///, /var/roothome, and /var/mnt."""
        import emulator_saves as es

        user_tok = "alice" + "smith"
        file_wsl_bazzite = "file://wsl.localhost/" + "/".join(["Bazzite", "var", "home", user_tok])
        file_wsl_mnt = "file://wsl.localhost/" + "/".join(["Ubuntu", "mnt", "c", "Users", user_tok])
        file_wsl_sub = "file://wsl.localhost/" + "/".join(["Bazzite", "var", "home", user_tok, "Emulation", "saves"])
        file_127 = "file://127.0.0.1/" + "/".join(["mnt", "c", "Users", user_tok])
        file_pct = "file:///Users%2F" + user_tok
        sftp_pct = "sftp://nas.local/home%2F" + user_tok

        self.assertEqual(es.safe_root_label(file_wsl_bazzite), "user-home")
        self.assertEqual(es.safe_root_label(file_wsl_mnt), "user-home")
        self.assertEqual(es.safe_root_label(file_wsl_sub), "saves")
        self.assertEqual(es.safe_root_label(file_127), "user-home")
        self.assertEqual(es.safe_root_label(file_pct), "user-home")
        self.assertEqual(es.safe_root_label(sftp_pct), "network-share")
        for sample in (file_wsl_bazzite, file_wsl_mnt, file_127, file_pct, sftp_pct):
            self.assertNotIn("alice", es.safe_root_label(sample).lower(), sample)

        # OSTree / Bazzite /var/roothome and /var/mnt[/<disk>] blocked; nested save dir allowed
        self.assertTrue(es._is_forbidden_custom_root("/var/roothome"))
        self.assertTrue(es._is_forbidden_custom_root("/var/roothome/saves"))
        self.assertTrue(es._is_forbidden_custom_root("/var/mnt"))
        self.assertTrue(es._is_forbidden_custom_root("/var/mnt/disk1"))
        self.assertTrue(es._is_forbidden_custom_root("/var/mnt/c/Windows"))
        self.assertTrue(es._is_forbidden_custom_root("/var/mnt/c/Users/" + user_tok))
        self.assertFalse(es._is_forbidden_custom_root("/var/mnt/disk1/Emulation/saves"))

    def test_r19_block_dev_media_trailing_dot_nested_network_and_dot_collapse(self):
        """Regression (VERIFY-R18 #5): 7 username leak paths + . / .. normalization in forbidden checks and safe_root_label."""
        import emulator_saves as es

        user_tok = "alice" + "smith"
        # All 7 confirmed leak cases + IPv6/port file:// + gvfs share=home
        leak_samples = (
            "/".join(["", "run", "media", "mmcblk0p1", "Users", user_tok]),
            "/".join(["", "media", "nvme0n1p1", "Users", user_tok]),
            "/".join(["", "home", user_tok, "."]),
            "/".join(["", "var", "home", user_tok, "."]),
            "file://" + "/".join(["", "Users", user_tok, "."]),
            "file://[::1]" + "/".join(["", "Users", user_tok, "."]),
            "file://localhost:8080" + "/".join(["", "Users", user_tok, "."]),
            "smb://nas.local/" + "/".join(["mnt", "c", "Users", user_tok]),
            "\\\\" + "\\".join(["nas.local", "mnt", "c", "Users", user_tok]),
            "/".join(["", "run", "user", "1000", "gvfs", "smb-share:server=nas,share=home", user_tok]),
        )
        for sample in leak_samples:
            lbl = es.safe_root_label(sample)
            self.assertNotIn("alice", lbl.lower(), f"Username leaked for {sample!r}: {lbl!r}")
            self.assertIn(lbl, ("user-home", "network-share"), f"Unexpected label for {sample!r}: {lbl!r}")

        # Dot / parent-segment collapse prevents bypassing _is_forbidden_posix_parts / _is_forbidden_unc_parts / _is_forbidden_custom_root
        self.assertTrue(es._is_forbidden_posix_parts(["home", user_tok, "."]))
        self.assertTrue(es._is_forbidden_posix_parts(["var", "home", user_tok, "."]))
        self.assertTrue(es._is_forbidden_posix_parts(["home", user_tok, "saves", ".."]))
        self.assertTrue(es._is_forbidden_unc_parts(["server", "Users", user_tok, "."]))
        self.assertTrue(es._is_forbidden_unc_parts(["nas.local", "mnt", "c", "Users", user_tok]))
        self.assertTrue(es._is_forbidden_custom_root("/".join(["", "run", "media", "mmcblk0p1", "Users", user_tok])))
        self.assertTrue(es._is_forbidden_custom_root("/".join(["", "media", "nvme0n1p1", "Users", user_tok])))
        self.assertTrue(es._is_forbidden_custom_root("/".join(["", "home", user_tok, "."])))
        self.assertTrue(es._is_forbidden_custom_root("/".join(["", "var", "home", user_tok, "."])))
        self.assertTrue(es._is_forbidden_custom_root("\\\\" + "\\".join(["nas.local", "mnt", "c", "Users", user_tok])))
        self.assertTrue(es._is_forbidden_custom_root("/".join(["", "run", "user", "1000", "gvfs", "smb-share:server=nas,share=home", user_tok])))

        # Valid nested game save directories under the same mounts remain allowed and return their clean basename
        ok_block = "/".join(["", "run", "media", "mmcblk0p1", "Users", user_tok, "Emulation"])
        ok_net = "\\\\" + "\\".join(["nas.local", "mnt", "c", "Users", user_tok, "Emulation"])
        self.assertFalse(es._is_forbidden_custom_root(ok_block))
        self.assertFalse(es._is_forbidden_custom_root(ok_net))
        self.assertEqual(es.safe_root_label(ok_block), "Emulation")
        self.assertEqual(es.safe_root_label(ok_net), "Emulation")


if __name__ == "__main__":
    unittest.main()
