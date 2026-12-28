"""Every reader looks where the game really keeps its saves.

PLACES repeats, game by game, the folders Steam's own cloud takes the files from ("ufs" in Steam's description of the
game), for Windows and for the version for Linux. A folder that a reader does not know means a game without a card for
everybody, and nothing else would say so.
"""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_steam_account import ANN, FIRST, Device  # noqa: E402

import deck_saves  # noqa: E402
from ddsaves import _common, _supergiant, silent_hill_2  # noqa: E402

LONG, SHORT = str(FIRST + ANN), str(ANN)        # the two forms of the number of an account
WINDOWS = {"documents": "Documents", "saved": "Saved Games", "local": "AppData/Local", "low": "AppData/LocalLow", "roaming": "AppData/Roaming"}
PLACES = {
    "alan_wake": ["documents:Remedy/AlanWake/save.aws"],
    "balatro": ["roaming:Balatro/1/profile.jkr"],
    "celeste": ["game:Celeste/Saves/0.celeste", "linux:.local/share/Celeste/Saves/0.celeste"],
    "crash_bandicoot": ["roaming:Crash Bandicoot(TM) N. Sane Trilogy/SAVE_0.sav"],
    "cult_of_the_lamb": ["low:Massive Monster/Cult Of The Lamb/saves/meta_0.json", "low:Massive Monster/Cult Of The Lamb/saves/meta_0.mp"],
    "cyberpunk2077": ["saved:CD Projekt Red/Cyberpunk 2077/ManualSave-1/metadata.9.json"],
    "dead_cells": ["game:Dead Cells/save/user_0.dat"],
    "death_stranding_dc": [f"local:KojimaProductions/DeathStrandingDC/{SHORT}/manualsave0/checkpoint.dat"],
    "dispatch": ["local:Dispatch/Saved/SaveGames/SaveSlot0.sav"],
    "expedition_33": [f"local:Sandfall/Saved/SaveGames/{LONG}/EXPEDITION_0.sav"],
    "ghost_of_tsushima": [f"documents:Ghost of Tsushima DIRECTOR'S CUT/{LONG}/manual_0001.sav"],
    "god_of_war_ragnarok": [f"saved:God of War Ragnarök/{SHORT}/GOWRSAVE00"],
    "hades": ["documents:Saved Games/Hades/Profile1.sav"],
    "hades2": ["saved:Hades II/Profile1.sav"],
    "hogwarts_legacy": [f"local:Hogwarts Legacy/Saved/SaveGames/{SHORT}/HL-00-00.sav"],
    "hollow_knight": ["low:Team Cherry/Hollow Knight/user1.dat", "linux:.config/unity3d/Team Cherry/Hollow Knight/user1.dat"],
    "horizon_forbidden_west": [f"documents:Horizon Forbidden West Complete Edition/{LONG}/slot.dat"],
    "inscryption": ["game:Inscryption/SaveFile.gwsave"],
    "it_takes_two": ["local:ItTakesTwo/SaveData.Nuts"],
    "life_is_strange_2": [f"local:Dontnod/{LONG}/LIS2/Saved/SaveGames/GameSave_Slot0.sav", "game:Life is Strange 2/lis2/Saved/SaveGames/GameSave_Slot0.sav",
                          f"linux:.local/share/feral-interactive/Life is Strange 2/SaveData/Dontnod/{LONG}/LIS2/Saved/SaveGames/GameSave_Slot0.sav"],
    "life_is_strange_double_exposure": ["documents:My Games/LifeIsStrangeDoubleExposure/Steam/Saved/SaveSlot_0_header.sav"],
    "little_nightmares": ["game:Little Nightmares/Atlas/Saved/SaveGames/1_SaveSlot0_meta.sav"],
    "little_nightmares_enhanced": ["local:Little Nightmares Enhanced Edition/Saved/SaveGames/1_SaveSlot0_meta.sav"],
    "little_nightmares_2": ["local:Helios/Saved/SaveGames/ProgressionMetaData_0.sav", "game:Little Nightmares II/Helios/Saved/SaveGames/ProgressionMetaData_0.sav",
                            "game:Little Nightmares II/EnhancedEdition/Helios/Saved/SaveGames/ProgressionMetaData_0.sav"],
    "nier_automata": ["documents:My Games/NieR_Automata/SlotData_0.dat"],
    "nine_sols": ["low:RedCandleGames/NineSols/saveslot0/flags.sav"],
    "reanimal": [f"local:REANIMAL/Saved/SaveGames/{LONG}/UserMetaData.sav", f"local:Everholm/Saved/SaveGames/{LONG}/UserMetaData.sav",
                 "game:REANIMAL/Everholm/Saved/SaveGames/UserMetaData.sav"],
    "sally_face": ["low:Steve Gabry/Sally Face/SallyFaceGameSave_0.save", "linux:.config/unity3d/Steve Gabry/Sally Face/SallyFaceGameSave_0.save"],
    "silent_hill_2": [f"local:SilentHill2/Saved/SaveGames/{LONG}/SaveGameData_0.sav"],
    "silent_hill_f": [f"local:SHf/Saved/SaveGames/{LONG}/SaveGameData_0.sav"],
    "slay_the_spire": ["game:SlayTheSpire/saves/IRONCLAD.autosave"],
    "spider_man_2": [f"documents:Marvel's Spider-Man 2/{LONG}/slot0-s.save"],
    "stardew_valley": ["roaming:StardewValley/Saves/Farm_1/SaveGameInfo", "linux:.config/StardewValley/Saves/Farm_1/SaveGameInfo"],
    "the_last_of_us_part_ii": [f"documents:The Last of Us Part II/{LONG}/savedata/SAVEFILE00A/USR-DATA"],
    "uncharted_lot": [f"saved:Uncharted Legacy of Thieves Collection/users/{SHORT}/1/saves/a.save"],
    "undertale": ["local:UNDERTALE/file0", "linux:.config/UNDERTALE_linux_steamver/file0"],
    "until_dawn": [f"documents:My Games/Bates/Saved/SaveGames/{LONG}/SaveGame0.sav"],
}


class Places(Device):
    maxDiff = None

    def found(self, slug):
        """What the reader finds. Where the newest slot is told by what is inside the files, the folders are enough."""
        module = importlib.import_module("ddsaves." + slug)
        search = {"god_of_war_ragnarok": "default_dirs", "death_stranding_dc": "_default_dirs", "silent_hill_f": "_default_dirs",
                  "dispatch": "_default_dirs", "crash_bandicoot": "_folders"}.get(slug, "find")
        documents = lambda: [Path(os.environ["USERPROFILE"]) / "Documents"]  # noqa: E731
        with mock.patch.object(module, "documents_dirs", documents, create=True), \
                mock.patch.object(_supergiant, "documents_dirs", documents), mock.patch.object(_supergiant, "_written", lambda path, version: 1), \
                mock.patch.object(silent_hill_2.reader, "_header", lambda raw: ({"ticks": 1}, None)):
            if slug.startswith("hades"):
                found = _supergiant.find(None, module.APPID, {"hades": "Hades", "hades2": "Hades II"}[slug], module.VERSION)
            else:
                found = getattr(module, search)()
        return [str(path) for path in (found if isinstance(found, list) else [found] if found else [])]

    def check(self, slug, place, windows):
        root, path = place.split(":")
        appid = next(appid for appid, reader in deck_saves.READERS.items() if getattr(reader, "slug", "") == slug)
        user = self.home if windows else self.prefix / str(appid) / "pfx/drive_c/users/steamuser"
        base = {"game": self.steam / "steamapps/common", "linux": self.home}.get(root) or user / WINDOWS[root]
        save = self.write(base / path)
        env = {"LOCALAPPDATA": str(self.home / "AppData/Local"), "APPDATA": str(self.home / "AppData/Roaming")} if windows else {}
        with mock.patch.dict(os.environ, env):
            found = self.found(slug)
        save.unlink()
        return any(str(save).startswith(one) for one in found)

    def test_every_folder_of_the_cloud(self):
        lost = []
        for slug, places in PLACES.items():
            for place in places:
                # God of War asks the registry of Windows for the folder, so its Windows half runs on Windows only.
                both = place.split(":")[0] in WINDOWS and (os.name == "nt" or slug != "god_of_war_ragnarok")
                for windows in ((True, False) if both else (False,)):
                    if not self.check(slug, place, windows):
                        lost.append((slug, place, "Windows" if windows else "Steam Deck"))
        self.assertEqual(lost, [])

    def test_every_game_has_its_line(self):
        """Fran Bow and Graveyard Keeper 2 tell Steam nothing about their folders; their own tests cover them."""
        public = {reader.slug for reader in deck_saves.READERS.values() if hasattr(reader, "slug")}
        self.assertEqual(public - set(PLACES), {"fran_bow", "graveyard_keeper_2"})

    def test_native_custom_xdg_and_relative_value_fallback(self):
        for slug, variable, subdir, filename, default in (
            ('stardew_valley', 'XDG_CONFIG_HOME', 'StardewValley/Saves', 'Farm_1/SaveGameInfo', '.config'),
            ('celeste', 'XDG_DATA_HOME', 'Celeste/Saves', '0.celeste', '.local/share'),
        ):
            module = importlib.import_module('ddsaves.' + slug)
            with self.subTest(slug=slug):
                custom = self.top / ('custom-' + slug)
                save = self.write(custom / subdir / filename)
                with mock.patch.dict(os.environ, {variable: str(custom), 'APPDATA': ''}):
                    self.assertEqual(module.find(), save)
                save.unlink()
                fallback = self.write(self.home / default / subdir / filename)
                for value in ('', 'relative-xdg'):
                    with mock.patch.dict(os.environ, {variable: value, 'APPDATA': ''}):
                        self.assertEqual(module.find(), fallback)
                fallback.unlink()


class SteamLayouts(unittest.TestCase):
    def test_packaged_steam_roots_libraries_prefixes_userdata_and_pc_detection(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pc'))
        import gamehub_bp
        import steam_account
        for base in ('.var/app/com.valvesoftware.Steam', 'snap/steam/common'):
            for suffix in ('.local/share/Steam', '.steam/steam'):
                with self.subTest(base=base, suffix=suffix), tempfile.TemporaryDirectory() as directory:
                    home = Path(directory).resolve() / 'home'
                    root = home / base / suffix
                    library = Path(directory).resolve() / 'external-library'
                    (root / 'steamapps').mkdir(parents=True)
                    (library / 'steamapps').mkdir(parents=True)
                    (root / 'steamapps/libraryfolders.vdf').write_text(
                        '"libraryfolders" { "1" { "path" "' + library.as_posix() + '" } }')
                    prefix = library / 'steamapps/compatdata/391540/pfx/drive_c/users/steamuser'
                    prefix.mkdir(parents=True)
                    cloud = root / 'userdata' / str(ANN) / '391540/remote'
                    cloud.mkdir(parents=True)
                    host = types.SimpleNamespace(**{**vars(os), 'name': 'posix'})
                    with mock.patch.dict(os.environ, {}, clear=True), \
                            mock.patch.object(_common, 'os', host), \
                            mock.patch.object(_common, 'deck_home', return_value=home), \
                            mock.patch.object(_common, '_STEAM_ROOTS_CACHE', None), \
                            mock.patch.object(_common, '_LIBS', None), \
                            mock.patch.object(gamehub_bp, 'is_windows', return_value=False), \
                            mock.patch.object(gamehub_bp.Path, 'home', return_value=home), \
                            mock.patch.object(steam_account, '_running_account', return_value=0):
                        self.assertEqual(_common.steam_roots(), [root])
                        self.assertEqual(_common.steam_libraries(), [root, library])
                        self.assertIn(prefix, _common.proton_user(391540))
                        self.assertEqual(_common.steam_userdata(391540, 'remote'), [cloud])
                        self.assertEqual(gamehub_bp.steam_registry_path(), root)

    @unittest.skipIf(os.name == 'nt', 'POSIX Steam root canonicalization')
    def test_packaged_root_alias_is_canonical_but_links_below_it_are_unsafe(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pc'))
        import gamehub_bp
        for base in ('.var/app/com.valvesoftware.Steam', 'snap/steam/common'):
            with self.subTest(base=base), tempfile.TemporaryDirectory() as directory:
                home = Path(directory).resolve()
                actual = home / 'actual-steam'
                (actual / 'steamapps').mkdir(parents=True)
                alias = home / base / '.steam/steam'
                alias.parent.mkdir(parents=True)
                alias.symlink_to(actual, target_is_directory=True)
                outside = home / 'outside'
                outside.mkdir()
                linked = actual / 'steamapps/linked-save'
                linked.symlink_to(outside, target_is_directory=True)
                with mock.patch.dict(os.environ, {}, clear=True), \
                        mock.patch.object(_common, 'deck_home', return_value=home), \
                        mock.patch.object(_common, '_STEAM_ROOTS_CACHE', None), \
                        mock.patch.object(gamehub_bp.Path, 'home', return_value=home):
                    self.assertEqual(_common.steam_roots(), [actual])
                    self.assertEqual(gamehub_bp.steam_registry_path(), actual)
                    self.assertTrue(_common.is_unsafe_path(linked))


@pytest.mark.parametrize('slug,filename', [('life_is_strange_2', 'GameSave_Slot1.sav'), ('nier_automata', 'SlotData_0.dat')])
@pytest.mark.parametrize('reverse', [False, True])
def test_latest_save_across_default_directories(tmp_path, monkeypatch, slug, filename, reverse):
    reader = importlib.import_module('ddsaves.' + slug)
    old = tmp_path / 'Documents' / 'old'
    new = tmp_path / 'Redirected Documents' / 'new'
    old.mkdir(parents=True)
    new.mkdir(parents=True)
    for directory, mtime in ((old, 100), (new, 200)):
        (directory / filename).write_bytes(b'fixture')
        os.utime(directory / filename, (mtime, mtime))
    monkeypatch.setattr(reader, 'default_dirs', lambda: [new, old] if reverse else [old, new])
    monkeypatch.setattr(reader.reader, 'dump', lambda path: {
        'has_save': True, 'episode_num': 1, 'episode_title': path.parent.name, 'location_name': path.parent.name})
    assert reader.find() == [new / filename, old / filename]
    assert reader.read()['place'] == 'new'


if __name__ == "__main__":
    unittest.main()
