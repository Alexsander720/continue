"""Copies from Epic, GOG, Heroic and Lutris: their own prefix and folder are found and read, the Steam copy's are not.

Synthetic files only. unittest, so that it also runs on a plain Linux system together with the sandbox tests."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
sys.modules.setdefault("decky", types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR=tempfile.gettempdir(), logger=None))

import community_readers  # noqa: E402
import deck_saves  # noqa: E402
import reader_sandbox  # noqa: E402
import shortcut_places  # noqa: E402
from ddsaves import _common  # noqa: E402

STARDEW, CELESTE = 413150, 504230
SHORTCUT = 2900000001
FARM = ("<Farmer><yearForSaveGame>1</yearForSaveGame><seasonForSaveGame>0</seasonForSaveGame>"
        "<dayOfMonthForSaveGame>{day}</dayOfMonthForSaveGame><money>500</money>"
        "<millisecondsPlayed>60000</millisecondsPlayed><farmingLevel>0</farmingLevel><miningLevel>0</miningLevel>"
        "<foragingLevel>0</foragingLevel><fishingLevel>0</fishingLevel><combatLevel>0</combatLevel></Farmer>")
CELESTE_SAVE = ("<SaveData><TotalStrawberries>{n}</TotalStrawberries><TotalDeaths>3</TotalDeaths><Time>10000000</Time>"
                "</SaveData>")


def shortcuts_vdf(*rows):
    body = b"\x00shortcuts\x00"
    for index, row in enumerate(rows):
        body += b"\x00" + str(index).encode() + b"\x00\x02appid\x00" + row["appid"].to_bytes(4, "little")
        for key in ("AppName", "Exe", "StartDir", "LaunchOptions"):
            body += b"\x01" + key.encode() + b"\x00" + row.get(key, "").encode() + b"\x00"
        body += b"\x00tags\x00\x08\x08"
    return body + b"\x08\x08"


class Places(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.top = Path(holder.name).resolve()
        self.home = self.top / "home"
        self.steam = self.home / ".local/share/Steam"
        self.data = self.top / "data"
        self.userdata = self.steam / "userdata"
        (self.userdata / "123/config").mkdir(parents=True)
        (self.steam / "steamapps").mkdir()
        self.data.mkdir()
        env = {k: str(self.top / "nowhere") for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")}
        for patch in (mock.patch.dict(os.environ, {**env, "CONTINUE_HOME": str(self.home), "CONTINUE_LANG": "en"}),
                      mock.patch.object(_common, "steam_libraries", lambda: [self.steam]),
                      mock.patch.object(_common, "steam_roots", lambda: [self.steam]),
                      mock.patch.object(_common, "documents_dirs", lambda: [])):
            patch.start()
            self.addCleanup(patch.stop)

    def shortcut(self, exe, options="", name="Stardew Valley"):
        (self.userdata / "123/config/shortcuts.vdf").write_bytes(
            shortcuts_vdf({"appid": SHORTCUT, "AppName": name, "Exe": exe, "LaunchOptions": options}))
        return shortcut_places.find(SHORTCUT, [self.userdata])

    def farm(self, users, day):
        path = users / "AppData/Roaming/StardewValley/Saves/Me_1/SaveGameInfo"
        path.parent.mkdir(parents=True)
        path.write_text(FARM.format(day=day), encoding="utf-8")
        return users

    def compat(self, name):
        return self.steam / "steamapps/compatdata" / str(name) / "pfx/drive_c/users/steamuser"

    def day(self, places):
        result = deck_saves.read(STARDEW, self.data, places)
        return result and int(result["save"]["place"].split()[1])      # Day 5 of Spring, Year 1

    # ── finding ──────────────────────────────────────────────────────────

    def test_a_game_started_by_proton_has_the_prefix_of_its_shortcut(self):
        users = self.farm(self.compat(SHORTCUT), 5)
        self.farm(self.compat(STARDEW), 20)
        game = self.top / "Games/Stardew/Stardew Valley.exe"
        game.parent.mkdir(parents=True)
        game.touch()
        places = self.shortcut(f'"{game}"')
        self.assertEqual(places, {"users": [str(users)], "folders": [str(game.parent)]})
        self.assertEqual(self.day(places), 5)
        self.assertEqual(self.day(None), 20)   # the Steam copy still reads its own save

    def test_the_prefix_named_in_the_launch_options_wins(self):
        self.farm(self.compat(SHORTCUT), 5)
        shared = self.farm(self.compat("NonSteamLaunchers"), 9)
        folder = shared.parents[3]
        places = self.shortcut('"launcher.exe"', f'STEAM_COMPAT_DATA_PATH="{folder}/" WINEPREFIX="{folder}/pfx" %command% -x')
        self.assertEqual(self.day(places), 9)
        self.assertEqual(shortcut_places._assigned("STEAM_COMPAT_DATA_PATH", "A=1 STEAM_COMPAT_DATA_PATH='/a b' %command%"), "/a b")
        self.assertEqual(shortcut_places._assigned("WINEPREFIX", "WINEPREFIX=/p MY_WINEPREFIX=/q"), "/p")
        self.assertIsNone(shortcut_places._assigned("WINEPREFIX", "MY_WINEPREFIX=/q"))

    def heroic(self, base, app, prefix=None, explicit=True):
        folder = self.home / base
        (folder / "GamesConfig").mkdir(parents=True, exist_ok=True)
        game = {app: {"winePrefix": str(prefix)} if prefix else {}, "version": "v0", "explicit": explicit}
        (folder / f"GamesConfig/{app}.json").write_text(json.dumps(game), encoding="utf-8")
        return folder

    def test_heroic_with_proton_and_with_plain_wine(self):
        proton = self.top / "Prefixes/Stardew Proton"
        self.farm(proton / "pfx/drive_c/users/steamuser", 6)
        self.heroic(".config/heroic", "1453375253", proton)
        options = 'run com.heroicgameslauncher.hgl --no-gui --no-sandbox "heroic://launch?appName=1453375253&runner=gog"'
        self.assertEqual(self.day(self.shortcut('"flatpak"', options)), 6)

        wine = self.top / "Prefixes/Stardew Wine"
        for name in ("Public", "someone"):
            (wine / "drive_c/users" / name).mkdir(parents=True)
        self.farm(wine / "drive_c/users/someone", 7)
        self.heroic(".var/app/com.heroicgameslauncher.hgl/config/heroic", "abc123", wine)
        places = self.shortcut('"/opt/heroic"', '--no-gui "heroic://launch/legendary/abc123"')
        self.assertEqual([Path(p).name for p in places["users"]], ["someone"])
        self.assertEqual(self.day(places), 7)

    def test_heroic_game_that_follows_the_default_prefix(self):
        base = self.heroic(".config/heroic", "Sugar", explicit=False)
        self.farm(self.home / "Games/Heroic/Prefixes/shared/pfx/drive_c/users/steamuser", 8)
        url = '"heroic://launch?appName=Sugar&runner=legendary"'
        self.assertEqual(self.day(self.shortcut('"heroic"', url)), 8)
        self.farm(self.top / "common/pfx/drive_c/users/steamuser", 12)
        (base / "config.json").write_text(json.dumps({"defaultSettings": {"winePrefix": str(self.top / "common")}}), encoding="utf-8")
        self.assertEqual(self.day(self.shortcut('"heroic"', url)), 12)

    def test_heroic_names_the_folder_of_the_game(self):
        folder = self.top / "Games/Celeste"
        (folder / "Saves").mkdir(parents=True)
        (folder / "Saves/0.celeste").write_text(CELESTE_SAVE.format(n=17), encoding="utf-8")
        base = self.home / ".config/heroic"
        for relative, content in (("legendaryConfig/legendary/installed.json", {"Salt": {"install_path": str(folder)}}),
                                  ("gog_store/installed.json", {"installed": [{"appName": "77", "install_path": str(folder)}]})):
            (base / relative).parent.mkdir(parents=True)
            (base / relative).write_text(json.dumps(content), encoding="utf-8")
        for app, runner in (("Salt", "legendary"), ("77", "gog")):
            places = self.shortcut('"heroic"', f'"heroic://launch?appName={app}&runner={runner}"', name="Celeste")
            self.assertEqual(places, {"users": [], "folders": [str(folder)]})
            self.assertEqual(deck_saves.read(CELESTE, self.data, places)["save"]["progress"]["strawberries"], 17)

    def test_lutris_through_its_database_and_game_file(self):
        prefix = self.top / "Games/stardew"
        users = self.farm(prefix / "drive_c/users/steamuser", 14)
        game = prefix / "drive_c/GOG Games/Stardew Valley/Stardew Valley.exe"
        game.parent.mkdir(parents=True)
        game.touch()
        data, config = self.home / ".local/share/lutris", self.home / ".config/lutris/games"
        data.mkdir(parents=True)
        config.mkdir(parents=True)
        base = sqlite3.connect(data / "pga.db")
        base.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, configpath TEXT, directory TEXT)")
        base.execute("INSERT INTO games VALUES (12, 'Stardew Valley', 'stardew-valley-1700000000', ?)", (str(prefix),))
        base.commit()
        base.close()
        wanted = {"users": [str(users)], "folders": [str(game.parent)]}
        for text in (f"game:\n  arch: win64\n  exe: {game.as_posix()}\n  prefix: {prefix.as_posix()}\nwine:\n  prefix: /other\n",
                     f"wine: {{}}\ngame:\n  exe: '{game.as_posix()}'\n",
                     f"game:\n  exe: drive_c/GOG Games/Stardew Valley/Stardew Valley.exe\n  prefix: \"{prefix.as_posix()}\"\n"):
            (config / "stardew-valley-1700000000.yml").write_text(text, encoding="utf-8")
            for options in ("lutris:rungameid/12", "LC_ALL=C.UTF-8 %command% run net.lutris.Lutris lutris:rungameid/12"):
                self.assertEqual(self.shortcut('"lutris"', options), wanted, text)
        self.assertIsNone(self.shortcut('"lutris"', "lutris:rungameid/13"))

    def test_a_game_that_saves_into_its_own_folder(self):
        folder = self.top / "Epic Games/Celeste"
        (folder / "Saves").mkdir(parents=True)
        (folder / "Saves/0.celeste").write_text(CELESTE_SAVE.format(n=30), encoding="utf-8")
        (folder / "Celeste.exe").touch()
        places = self.shortcut(f'"{folder / "Celeste.exe"}"', name="Celeste")
        self.assertEqual(places, {"users": [], "folders": [str(folder)]})
        self.assertEqual(deck_saves.read(CELESTE, self.data, places)["save"]["progress"]["strawberries"], 30)
        self.assertIsNone(deck_saves.read(CELESTE, self.data))

    def test_shortcuts_that_say_nothing_about_the_game(self):
        common = self.steam / "steamapps/common/Stardew Valley/StardewModdingAPI.exe"
        common.parent.mkdir(parents=True)
        for path in (common, self.home / "run.sh", self.top / "x"):
            path.touch()
        for exe in (f'"{common}"', f'"{self.home / "run.sh"}"', '"com.epicgames.launcher://apps/x"', '""', "", '"missing.exe"'):
            self.assertIsNone(self.shortcut(exe), exe)
        self.assertIsNone(shortcut_places.find(1, [self.userdata]))
        self.assertIsNone(shortcut_places.find(SHORTCUT, []))

    def test_damaged_settings_of_a_launcher_are_skipped(self):
        users = self.farm(self.compat(SHORTCUT), 5)
        base = self.heroic(".config/heroic", "x")
        for text in ("", "[]", '{"x": 5}', '{"x": {"winePrefix": ["/a"]}}', "{" * 5000):
            (base / "GamesConfig/x.json").write_text(text, encoding="utf-8")
            (base / "config.json").write_text(text, encoding="utf-8")
            self.assertEqual(self.shortcut('"heroic"', '"heroic://launch?appName=x&runner=gog"')["users"], [str(users)], text[:20])
        for options in ('"heroic://launch?appName=../../x&runner=gog"', '"heroic://launch"', '"heroic://[bad"'):
            self.assertEqual(self.shortcut('"heroic"', options)["users"], [str(users)], options)
        (self.home / ".local/share/lutris").mkdir(parents=True)
        (self.home / ".local/share/lutris/pga.db").write_bytes(b"not a database, only some text")
        self.assertEqual(self.shortcut('"lutris"', "lutris:rungameid/12")["users"], [str(users)])

    # ── reading ──────────────────────────────────────────────────────────

    def test_an_own_prefix_without_a_save_does_not_show_the_steam_copy(self):
        self.farm(self.compat(STARDEW), 20)
        self.compat(SHORTCUT).mkdir(parents=True)
        self.assertIsNone(self.day(self.shortcut('"game.exe"')))

    def test_places_hold_for_one_read_and_one_thread(self):
        users = self.compat(SHORTCUT)
        seen = []
        with _common.own_places({"users": [str(users)], "folders": []}):
            self.assertEqual(_common.proton_user(STARDEW), [users])
            self.assertEqual(_common.game_dirs("Celeste"), [])
            other = threading.Thread(target=lambda: seen.append(_common.proton_user(STARDEW)[0]))
            other.start()
            other.join()
        self.assertEqual(seen, [self.compat(STARDEW)])
        self.assertEqual(_common.proton_user(STARDEW)[0], self.compat(STARDEW))

    def test_the_sandbox_gets_the_same_places(self):
        users, folder = self.compat(SHORTCUT), self.top / "Games/Celeste"
        users.mkdir(parents=True)
        folder.mkdir(parents=True)
        self.compat(CELESTE).mkdir(parents=True)
        seen = {}

        def run(argv, dirs, files, env, timeout=0):
            seen.update(dirs=dirs, env=env)
            return types.SimpleNamespace(stdout=b'{"facts": []}', stderr=b"", returncode=0)

        places = {"users": [str(users)], "folders": [str(folder)]}
        with mock.patch.object(reader_sandbox, "status", lambda: {"sandboxed": True, "python": "/usr/bin/python3"}), \
                mock.patch.object(reader_sandbox, "sandbox_exec", run):
            with _common.own_places(places):
                reader_sandbox.read_card("celeste")
            self.assertEqual(json.loads(seen["env"][_common.OWN_PLACES_ENV]), places)
            self.assertEqual(json.loads(seen["env"][_common.LIBRARIES_ENV]), [str(self.steam)])
            self.assertIn(users, seen["dirs"])
            self.assertIn(folder, seen["dirs"])
            self.assertNotIn(self.compat(CELESTE), seen["dirs"])
            reader_sandbox.read_card("celeste")
            self.assertNotIn(_common.OWN_PLACES_ENV, seen["env"])
            self.assertIn(self.compat(CELESTE), seen["dirs"])
        with mock.patch.dict(os.environ, {_common.OWN_PLACES_ENV: json.dumps(places)}):
            self.assertEqual(_common.proton_user(CELESTE), [users])
            self.assertEqual(_common.game_dirs("Celeste"), [folder])

    def test_community_definitions_read_the_same_places(self):
        definition = {"version": 1, "format": "json", "root": "documents", "path": "Indie/save.json", "place": {"path": "area"}}
        (self.data / "community_readers").mkdir()
        (self.data / "community_readers/999999.json").write_text(json.dumps(definition), encoding="utf-8")
        for appid, area in ((999999, "Steam"), (SHORTCUT, "GOG")):
            save = self.compat(appid) / "Documents/Indie/save.json"
            save.parent.mkdir(parents=True)
            save.write_text(json.dumps({"area": area}), encoding="utf-8")
        self.assertEqual(deck_saves.read(999999, self.data)["save"]["place"], "Steam")
        self.assertEqual(deck_saves.read(999999, self.data, self.shortcut('"game.exe"'))["save"]["place"], "GOG")
        with _common.own_places({"users": [str(self.compat(SHORTCUT))]}):
            self.assertEqual(community_readers._roots("999999", "remote"), [])
            self.assertEqual(community_readers._roots("999999", "proton"), [self.compat(SHORTCUT)])

    def test_the_page_of_the_copy_and_the_page_of_the_steam_game(self):
        self.farm(self.compat(SHORTCUT), 5)
        self.farm(self.compat(STARDEW), 20)
        self.shortcut('"game.exe"')
        decky = types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR=str(self.data), logger=logging.getLogger("places-offline"))
        with mock.patch.dict(sys.modules, {"decky": decky, "hltb": types.SimpleNamespace(HLTB=object)}):
            spec = importlib.util.spec_from_file_location("places_main", ROOT / "plugin/main.py")
            main = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(main)
        plugin = main.Plugin()
        plugin._is_standalone = lambda: True
        plugin._media = lambda: types.SimpleNamespace(media_for=lambda *_: {})
        plugin._adult_game = lambda *_: False
        plugin._sfw_hidden = lambda *_: False
        plugin._about_cache = lambda: {}
        plugin._apply_icons = lambda *_: None
        plugin._shortcut_userdata_dirs = lambda: [self.userdata]

        async def pages():
            return [await plugin.get_card(*page) for page in ((SHORTCUT, "Stardew Valley"), (STARDEW, "Stardew Valley"))]

        copy, steam = asyncio.run(pages())
        self.assertEqual([copy["block"]["title"], steam["block"]["title"]], ["Day 5 of Spring, Year 1", "Day 20 of Spring, Year 1"])
        self.assertNotIn(str(self.top), json.dumps(copy))   # paths never leave the backend
        self.assertEqual(len(plugin._known_card_saves), 2)


class LinkedFolders(unittest.TestCase):
    """Bazzite: /home is a link to /var/home; a microSD card is often reached through a link as well."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.top = Path(holder.name).resolve()

    @unittest.skipIf(os.name == "nt", "a Linux layout")
    def test_home_and_libraries_behind_system_links(self):
        real = self.top / "var/home/me"
        steam, card = real / ".local/share/Steam", self.top / "var/mnt/card"
        for lib in (steam, card):
            (lib / "steamapps").mkdir(parents=True)
        (self.top / "home").symlink_to("var/home")
        (self.top / "mnt").symlink_to("var/mnt")
        (real / ".steam").mkdir()
        (real / ".steam/steam").symlink_to(steam)
        (steam / "steamapps/libraryfolders.vdf").write_text(f'"path" "{self.top}/mnt/card"\n', encoding="utf-8")
        save = card / f"steamapps/compatdata/{STARDEW}/pfx/drive_c/users/steamuser/AppData/Roaming/StardewValley/Saves/Me_1/SaveGameInfo"
        save.parent.mkdir(parents=True)
        save.write_text(FARM.format(day=11), encoding="utf-8")
        (steam / "userdata/123/config").mkdir(parents=True)
        (steam / "userdata/123/config/shortcuts.vdf").write_bytes(shortcuts_vdf({"appid": SHORTCUT, "AppName": "Celeste"}))
        env = {k: v for k, v in os.environ.items() if k not in ("CONTINUE_HOME", "CONTINUE_STEAM_USERDATA_DIR")}
        with mock.patch.dict(os.environ, {**env, "DECKY_USER_HOME": str(self.top / "home/me"), "CONTINUE_LANG": "en"}, clear=True), \
                mock.patch.object(_common, "_STEAM_ROOTS_CACHE", None), mock.patch.object(_common, "_LIBS", None):
            if Path("/home/deck").is_dir():
                self.skipTest("a real Deck")
            self.assertEqual(_common.deck_home(), real)
            self.assertEqual(_common.steam_libraries()[:2], [steam, card])
            self.assertEqual(community_readers._libraries()[:2], [steam, card])
            import non_steam_resolver
            self.assertEqual([e["appname"] for e in non_steam_resolver.list_shortcuts()], ["Celeste"])
            self.assertEqual(deck_saves.read(STARDEW, self.top)["save"]["place"], "Day 11 of Spring, Year 1")

    def test_an_unplugged_library_does_not_hide_the_next_one(self):
        steam, second = self.top / "Steam", self.top / "Second"
        for lib in (steam, second):
            (lib / "steamapps").mkdir(parents=True)
        rows = "".join(f'"path" "{str(p)}"\n'.replace("\\", "\\\\") for p in (self.top / "Unplugged", second))
        (steam / "steamapps/libraryfolders.vdf").write_text(rows, encoding="utf-8")
        with mock.patch.object(_common, "steam_roots", lambda: [steam]):
            self.assertEqual(community_readers._libraries(), [steam, second])


if __name__ == "__main__":
    unittest.main()
