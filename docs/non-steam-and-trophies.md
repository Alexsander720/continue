# Non-Steam Games, Emulators & Universal Local Trophies

Continue? works beyond official Steam AppIDs — supporting Non-Steam PC store copies (Epic Games, GOG, Heroic, Lutris), classic console emulators (RPCS3, shadPS4, PPSSPP, PCSX2, Dolphin, RetroArch), and a full gamepad-navigable **Local Trophies / Achievements** system on both **Steam Deck** and **Windows/Linux PC Big Picture**.

All discovery is **read-only and 100% offline by default**. Filesystem paths, OS usernames, SteamIDs, and launch command lines are never exposed in cards, API replies, or diagnostic reports.

---

## 1. Non-Steam PC Games (Epic / GOG / Heroic / Lutris)

When you add a PC game from Epic Games Store, GOG, Heroic, or Lutris as a Non-Steam shortcut in Steam, Steam assigns a random 32-bit shortcut AppID. Continue? reads your local `userdata/<uid>/config/shortcuts.vdf` (strictly read-only, bounded) and automatically matches the shortcut title to any of the **38 built-in Continue? save readers** — giving your Non-Steam copy the full save card and white silhouette icons automatically.

**Whose save the page shows.** On the Steam Deck and Linux a copy that is not from Steam runs in a Proton or Wine prefix of its own. Continue? finds it through the shortcut: the prefix Steam made for it, the one named in the launch options (`STEAM_COMPAT_DATA_PATH` or `WINEPREFIX`, which is what NonSteamLaunchers writes), or the one set in Heroic (native or Flatpak) or Lutris. When the copy has its own prefix, only that prefix is read, so its page never shows the progress of a Steam copy of the same game. On Windows most games keep saves in one folder for every store, and there is nothing to find.

Celeste, Dead Cells, Inscryption and Slay the Spire save next to the game itself. Their copies are found when the shortcut starts the game's own program, or starts it through Heroic or Lutris. A shortcut that only opens the Epic launcher does not say where the game is installed.

You can also override or link any shortcut explicitly via `DATA/non_steam_links.json` (or the `set_non_steam_link` RPC):

```json
{
  "2900000001": {
    "reader_appid": 1091500
  }
}
```

---

## 2. Emulator Save Metadata Readers

When a Non-Steam shortcut launches an emulator (for example via EmuDeck / Steam ROM Manager or manual PC shortcuts), Continue? detects the emulator and extracts strict console serials (`BLUS30443`, `CUSA02344`, `ULUS10566`, `SLUS-21287`, `[ID6]`) without exposing ROM paths:

| Emulator | Save Metadata Read |
| --- | --- |
| **RPCS3 (PS3)** | Sony `PARAM.SFO` binary parser (`TITLE`, `SUB_TITLE`, `DETAIL`, slot count, save date) |
| **shadPS4 (PS4)** | Sony `param.sfo` under `user/savedata/1/<CUSA*>/` (`SUB_TITLE`, `DETAIL`, slot count, save date) |
| **PPSSPP (PSP)** | Sony `PARAM.SFO` under `PSP/SAVEDATA/<GAMEID*>/` (`SAVEDATA_TITLE`, `DETAIL`, slot count, save date) |
| **PCSX2 (PS2) · Dolphin · RetroArch** | Latest save / savestate timestamp and slot count |
| **Custom Emulator (`"custom"`)** | User-configured local save folder(s) in `DATA/custom_emu_roots.json` (or `CONTINUE_EMU_CUSTOM_DIR`) matched by alphanumeric / 16-hex TitleID or game name |

Override paths for portable installations via environment variables: `CONTINUE_EMU_RPCS3_DIR`, `CONTINUE_EMU_SHADPS4_DIR`, `CONTINUE_EMU_PPSSPP_DIR`, `CONTINUE_EMU_PCSX2_DIR`, `CONTINUE_EMU_DOLPHIN_DIR`, `CONTINUE_EMU_RETROARCH_DIR`, `CONTINUE_EMU_CUSTOM_DIR`.

For any other emulator, place your save root folder(s) in `DATA/custom_emu_roots.json` and link the shortcut in `DATA/non_steam_links.json`:

```json
{ "roots": ["/path/to/your/emulator/saves"] }
```

```json
{
  "2900000105": {
    "emulator": "custom",
    "title_id": "A1B2C3D4E5F60001"
  }
}
```

---

## 3. Universal Local Trophies / Achievements & Gamepad Modal

Any game with local trophies/achievements gets a clickable **Trophies** chip on its game page. Clicking or pressing **A** opens a full-screen, gamepad-navigable **Trophies Modal** (in all 7 UI languages) featuring:
- Total progress bar (`unlocked / total · %`)
- Platinum / Gold / Silver / Bronze grade breakdown (when graded)
- **Earned** (newest first with unlock dates) & **Locked** tabs
- **Show / Hide Hidden** spoiler toggle for hidden trophies

### Supported Trophy Sources (Priority Order)

1. **Declarative Local Trophy Pack (`DATA/trophies/<appid>.json` + optional `<appid>.log`):**
   Drop a UTF-8 JSON file into `<data_dir>/trophies/<appid>.json` (and optional icons in `<data_dir>/trophies/<appid>/TROP000.PNG`). Any external port, mod, or launcher bridge can record live unlocks simply by appending `<id> <unix_timestamp>` lines to `<data_dir>/trophies/<appid>.log`:

   ```json
   {
     "title": {"en": "Example Adventure", "ru": "Пример приключения"},
     "items": [
       {"id": 0, "grade": "platinum", "hidden": false, "name": "Platinum", "desc": "Unlock every trophy"},
       {"id": 1, "grade": "bronze", "hidden": false, "name": "First Step", "desc": "Finish Chapter 1", "icon": "TROP001.PNG"},
       {"id": 2, "grade": "silver", "hidden": true, "name": "Secret Boss", "desc": "Defeat the hidden boss"}
     ]
   }
   ```

   You can scaffold, validate, and test live unlocks from the command line with `tools/create_trophy_pack.py`:

   ```bash
   python tools/create_trophy_pack.py init 2900000105 --title "Example Adventure" --data-dir /path/to/data
   python tools/create_trophy_pack.py validate /path/to/data/trophies/2900000105.json
   python tools/create_trophy_pack.py unlock 2900000105 1 --data-dir /path/to/data
   ```

2. **RPCS3 (PS3) Native Trophies:** reads localized `TROP_XX.SFM` / `TROPCONF.SFM`, binary `TROPUSR.DAT` unlock records & timestamps, and `TROP*.PNG` icons (`CONTINUE_RPCS3_TROPHY_DIR` override supported).
3. **shadPS4 (PS4) Native Trophies:** reads `Xml/TROP.XML` (grades, hidden flags, unlock timestamps) and `Icons/TROP*.PNG` (`CONTINUE_SHADPS4_TROPHY_DIR` override supported).
4. **RetroAchievements (Strict Opt-In, OFF by default):** requires explicit `ra_enabled: true`, local credentials via `set_ra_credentials(username, api_key)` (stored locally in `DATA/ra_secret.json`, never exported in profile sync or LAN sync), and `ra_game_id` in `non_steam_links.json`. Cached locally for 15 minutes with failure backoff.

### Live In-Game Trophy Alerts & Settings (Deck + Windows PC)

Continue? monitors local trophy unlock sources in the background during gameplay — **Declarative Trophy Packs** (`DATA/trophies/<appid>.log` + `.json`), **RPCS3** (`TROPUSR.DAT` + localized `TROP_XX.SFM`), and **shadPS4** (`TROP.XML`) — and computes a real per-trophy diff so every newly earned trophy pops up automatically:

- **Steam Deck (Game Mode):** uses Decky's native Gamescope toaster (floats above fullscreen games) with a dark-glass corner fallback in Steam UI.
- **Windows PC:** uses a pure-stdlib Win32 click-through topmost non-focus-stealing overlay (`pc/trophy_toast_win.py`, never steals keyboard/gamepad/mouse focus) plus Steam UI fallback in Big Picture.
- **Trophy Unlock Sound (OFF by default):** plays Steam's own local `deck_ui_achievement_toast.wav` (or an optional user-placed `DATA/trophy_sound.wav`). Continue? bundles zero copyrighted audio files.
- **Settings UI (all 7 languages):** available directly in Steam Deck Quick Access Menu and PC Big Picture Settings (*Connections* tab) — toggle live trophy alerts (`trophy_toast_enabled`), toggle unlock sound (`trophy_sound_enabled`), click **Test trophy alert**, or configure opt-in RetroAchievements credentials (`ra_enabled`).
