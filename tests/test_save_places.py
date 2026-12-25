"""Every reader looks where the game really keeps its saves.

PLACES repeats, game by game, the folders Steam's own cloud takes the files from ("ufs" in Steam's description of the
game), for Windows and for the version for Linux. A folder that a reader does not know means a game without a card for
everybody, and nothing else would say so.
"""
from __future__ import annotations

import importlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_steam_account import ANN, FIRST, Device  # noqa: E402

import deck_saves  # noqa: E402
from ddsaves import _supergiant, silent_hill_2  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
