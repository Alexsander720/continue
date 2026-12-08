"""Drive resolution for the desktop Steam library drive filter (pc/public_drives.py). Temp dirs only."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "pc", ROOT / "plugin" / "py_modules"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import non_steam_resolver  # noqa: E402
import public_drives  # noqa: E402
import pytest


def _bvdf_shortcuts(items: list[dict]) -> bytes:
    def s(tag: int, key: str) -> bytes:
        return bytes([tag]) + key.encode() + b"\0"

    out = s(0x00, "shortcuts")
    for i, item in enumerate(items):
        out += s(0x00, str(i))
        for key, value in item.items():
            if isinstance(value, int):
                out += s(0x02, key) + struct.pack("<I", value & 0xFFFFFFFF)
            else:
                out += s(0x01, key) + str(value).encode() + b"\0"
        out += b"\x08"
    return out + b"\x08\x08"


class ResolveShortcutDriveTests(unittest.TestCase):
    def test_direct_exe_uses_exe_drive(self):
        sc = {"exe": '"D:\\Games\\Hades\\Hades.exe"', "startdir": '"D:\\Games\\Hades"', "launch_options": ""}
        self.assertEqual(public_drives.resolve_shortcut_drive(sc), "D:")

    def test_emulator_game_file_in_launch_options_wins_over_exe(self):
        sc = {"exe": '"C:\\Emu\\console\\emu.exe"', "startdir": '"C:\\Emu\\console"',
              "launch_options": '-f -g "E:\\Games\\Switch\\Odyssey [0100000000010000].nsp"'}
        self.assertEqual(public_drives.resolve_shortcut_drive(sc), "E:")

    def test_wrapper_game_icon(self):
        sc = {"exe": '"C:\\Python\\pythonw.exe"', "startdir": '"C:\\Tools"', "launch_options": "run.pyw",
              "icon": "E:\\Games\\TMNT\\tmnt.ico"}
        self.assertEqual(public_drives.resolve_shortcut_drive(sc), "E:")

    def test_wrapper_ignores_steam_grid_icon(self):
        sc = {"exe": '"C:\\Windows\\System32\\cmd.exe"', "startdir": '"C:\\Tools"', "launch_options": "",
              "icon": "C:\\Program Files (x86)\\Steam\\userdata\\1\\config\\grid\\games\\x.png"}
        self.assertEqual(public_drives.resolve_shortcut_drive(sc), "C:")

    def test_wrapper_script_header_points_to_game(self):
        with tempfile.TemporaryDirectory(prefix="drv_") as td:
            script = Path(td) / "launch_game.pyw"
            script.write_text('import subprocess\nGAME = r"E:\\Games\\Uncharted\\u4.exe"\nsubprocess.run([GAME])\n',
                              encoding="utf-8")
            sc = {"exe": '"C:\\Python\\pythonw.exe"', "startdir": '"%s"' % td, "launch_options": '"%s"' % script}
            self.assertEqual(public_drives.resolve_shortcut_drive(sc), "E:")
            # relative script name resolved against StartDir
            sc2 = {"exe": "C:\\Python\\pythonw.exe", "startdir": td, "launch_options": "launch_game.pyw"}
            self.assertEqual(public_drives.resolve_shortcut_drive(sc2), "E:")

    def test_wrapper_script_too_big_is_not_read(self):
        with tempfile.TemporaryDirectory(prefix="drv_") as td:
            script = Path(td) / "big.ps1"
            script.write_bytes(b"E:\\Games\\x.exe\n" + b"#" * (public_drives.SCRIPT_MAX_BYTES + 10))
            sc = {"exe": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe", "startdir": "D:\\Launch",
                  "launch_options": '-File "%s"' % script}
            self.assertEqual(public_drives.resolve_shortcut_drive(sc), "D:")

    def test_appdata_paths_are_not_games(self):
        sc = {"exe": "C:\\Python\\pythonw.exe", "startdir": "",
              "launch_options": '"D:\\Profiles\\x\\AppData\\Local\\launcher\\a.exe"'}
        self.assertEqual(public_drives.resolve_shortcut_drive(sc), "C:")

    def test_garbage_never_raises(self):
        for sc in ({}, {"exe": None}, {"exe": 5, "launch_options": None}, {"exe": "relative\\a.exe"}):
            public_drives.resolve_shortcut_drive(sc)


class DriveFilterDataTests(unittest.TestCase):
    def test_libraries_and_shortcuts_map(self):
        with tempfile.TemporaryDirectory(prefix="drv_steam_") as td:
            steam = Path(td) / "Steam"
            (steam / "steamapps").mkdir(parents=True)
            (steam / "steamapps" / "libraryfolders.vdf").write_text(
                '"libraryfolders"\n{\n "0" { "path" "C:\\\\Program Files (x86)\\\\Steam" }\n'
                ' "1" { "path" "F:\\\\SteamLibrary" }\n}\n', encoding="utf-8")
            shortcuts = [
                {"appid": 0x80000001, "exe": "E:\\Games\\A\\a.exe", "launch_options": ""},
                {"appid": 0, "exe": "E:\\Games\\B\\b.exe"},           # no appid -> skipped
                {"appid": "bad", "exe": "E:\\Games\\C\\c.exe"},       # broken appid -> skipped
            ]
            fake_usage = lambda d: {"drive": d, "label": "L" + d[0], "total": 100, "free": 40}
            with mock.patch.object(public_drives, "drive_usage", side_effect=fake_usage):
                data = public_drives.get_drive_filter_data(steam, shortcuts)
        self.assertEqual(data["shortcuts"], {str(0x80000001): "E:"})
        self.assertEqual(sorted(data["drives"]), ["C:", "E:", "F:"])
        self.assertEqual(data["drives"]["F:"]["label"], "LF")

    def test_missing_drives_are_dropped(self):
        with mock.patch.object(public_drives, "drive_usage", return_value=None):
            data = public_drives.get_drive_filter_data(Path("Q:/nowhere/Steam"), [{"appid": 7, "exe": "Q:\\g.exe"}])
        self.assertEqual(data["drives"], {})
        self.assertEqual(data["shortcuts"], {"7": "Q:"})

    def test_parse_shortcuts_vdf_keeps_startdir_and_icon(self):
        raw = _bvdf_shortcuts([{"appid": 0x80001234, "AppName": "Game", "Exe": '"E:\\G\\g.exe"',
                                "StartDir": '"E:\\G"', "icon": "E:\\G\\g.ico", "LaunchOptions": "-x"}])
        entries = non_steam_resolver.parse_shortcuts_vdf(raw)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["startdir"], '"E:\\G"')
        self.assertEqual(entries[0]["icon"], "E:\\G\\g.ico")
        self.assertEqual(public_drives.resolve_shortcut_drive(entries[0]), "E:")


if __name__ == "__main__":
    unittest.main()


@pytest.mark.parametrize('shortcut,expected', [
    ({'exe':r'\\server\share\game.exe','startdir':r'\\server\share'},None),
    ({'exe':r'\\server\share\game.exe','startdir':r'C:\Launch'},None),
    ({'exe':r'"e:\Game Folder\game.exe"'},'E:'),
    ({'exe':r'e:\Game Folder\game.exe'},'E:'),
    ({'exe':r'game.exe','startdir':r'"f:\Game Folder"'},'F:'),
    ({'exe':r'C:\Tools\runner.exe','launch_options':r'--config "D:\Config\prefs.json" -g "E:\Games\A B\disk.iso" --log "F:\Logs\x.log"'},'E:'),
    ({'exe':r'C:\Tools\runner.exe','launch_options':r'--config D:\Config\prefs.json -g E:\Games\disk.iso'},'E:'),
    ({'exe':r'%FIXTURE_GAME_ROOT%\game.exe'},'F:'),
    ({'exe':r'C:\Tools\runner.exe','launch_options':r'-g "%FIXTURE_GAME_ROOT%\disk.iso"'},'F:'),
    ({'exe':r'%MISSING_FIXTURE_VAR%\game.exe'},None),
    ({'exe':'nonsense','launch_options':'x'*1000000},None),
])
def test_harden_resolver_paths(monkeypatch, shortcut, expected):
    monkeypatch.setenv('FIXTURE_GAME_ROOT', r'F:\Games\Sample')
    monkeypatch.delenv('MISSING_FIXTURE_VAR', raising=False)
    assert public_drives.resolve_shortcut_drive(shortcut) == expected


def test_harden_non_utf8_shortcuts_and_read_errors(tmp_path, monkeypatch):
    raw=_bvdf_shortcuts([{'appid':0x80000001,'AppName':'Sample','Exe':r'e:\Games\sample.exe'}])
    raw=raw.replace(b'Sample', b'Sam\xffle')
    entries=non_steam_resolver.parse_shortcuts_vdf(raw)
    assert public_drives.resolve_shortcut_drive(entries[0]) == 'E:'
    userdata=tmp_path/'userdata'
    config=userdata/'1'/'config'
    config.mkdir(parents=True)
    vdf=config/'shortcuts.vdf'
    vdf.write_bytes(raw)
    assert non_steam_resolver.list_shortcuts([userdata])[0]['appid']==0x80000001
    monkeypatch.setattr(non_steam_resolver, 'bounded_read_bytes', lambda *a,**k: (_ for _ in ()).throw(PermissionError('fixture')))
    assert non_steam_resolver.list_shortcuts([userdata]) == []


def test_harden_single_quoted_wrapper_path_with_spaces(tmp_path):
    script=tmp_path/'launch.pyw'
    script.write_text("GAME = r'D:\\Installed Titles\\Sample\\sample.exe'\n",encoding='utf-8')
    shortcut={'exe':r'C:\Python\pythonw.exe','startdir':r'C:\Launch','launch_options':f'"{script}"'}
    assert public_drives.resolve_shortcut_drive(shortcut)=='D:'
