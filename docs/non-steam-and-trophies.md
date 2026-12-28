# Games outside Steam, emulators and trophies

**English** · [Українська](non-steam-and-trophies.uk.md) · [Русский](non-steam-and-trophies.ru.md)

Continue? also works with the games you add to Steam by hand. It only reads: neither the saves nor the emulators are changed.

## A copy from Epic, GOG, Heroic or Lutris

Add it to Steam as a non-Steam game. If it is one of the [38 supported games](supported-games.md), its page gets the same card as the Steam copy. Continue? recognises a game by the name of the shortcut, so if there is no card, give the shortcut the name the game has in the Steam store.

The card shows the save of that very copy:

- **On Windows** most games keep saves in one folder, no matter which store they come from.
- **On the Steam Deck and Linux** the copy has a Proton or Wine folder of its own. Continue? finds it through Steam, through the launch options (NonSteamLaunchers writes them too), through Heroic or Lutris, and reads only that folder. The progress of a Steam copy never ends up on this page.
- **Celeste, Dead Cells, Inscryption and Slay the Spire** save next to the game itself. They are found when the shortcut starts the game, Heroic or Lutris. A shortcut that only opens the Epic launcher does not say where the game is.

## Emulators

Shortcuts from EmuDeck, Steam ROM Manager or your own hands are recognised without any setup.

| Emulator | What the card shows |
|---|---|
| RPCS3, shadPS4, PPSSPP | The title and the description that the game wrote into its save, often a chapter or a place; the number of saves and the date |
| PCSX2, Dolphin, RetroArch | The number of saves and the date of the latest one |

If yours is not recognised, open the settings for this game, press **Non-Steam game or emulator**, choose the emulator and type the code of the game (TitleID). For any other emulator choose **Custom Emulator** and add the folder where it keeps saves.

## Trophies

Games in RPCS3 and shadPS4 get a **Trophies** button on their page. It opens the full list: platinum, gold, silver and bronze, earned and locked. Hidden trophies stay hidden until you ask to see them. A new trophy pops up right in the game.

The switches are in the settings under **Trophies in emulators and non-Steam games** (on the PC in **Connections**). **In-game trophy alerts** are on from the start, the sound is off. **Test trophy alert** shows what an alert looks like.

**RetroAchievements** is off until you turn it on. It needs your username and the Web API key from your account on that site, and in the settings of a game its number there (**RetroAchievements Game ID**). Your username and key are stored locally and sent only to RetroAchievements when enabled. If you enable SteamGridDB artwork, its key is stored locally and sent only to SteamGridDB.

## For people who make ports and tools

A port, a mod or a launcher can have trophies of its own. Put a description into `trophies/<appid>.json` in the data folder of Continue?, with icons in `trophies/<appid>/` if you have them:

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

To unlock a trophy, append a line `<id> <unix time>` to `trophies/<appid>.log`. The same can be done from the command line:

```bash
python tools/create_trophy_pack.py init 2900000105 --title "Example Adventure" --data-dir /path/to/data
python tools/create_trophy_pack.py validate /path/to/data/trophies/2900000105.json
python tools/create_trophy_pack.py unlock 2900000105 1 --data-dir /path/to/data
```

A portable emulator can be pointed at with an environment variable: `CONTINUE_EMU_RPCS3_DIR`, `CONTINUE_EMU_SHADPS4_DIR`, `CONTINUE_EMU_PPSSPP_DIR`, `CONTINUE_EMU_PCSX2_DIR`, `CONTINUE_EMU_DOLPHIN_DIR`, `CONTINUE_EMU_RETROARCH_DIR` or `CONTINUE_EMU_CUSTOM_DIR` for saves, `CONTINUE_RPCS3_TROPHY_DIR` and `CONTINUE_SHADPS4_TROPHY_DIR` for trophies.

What you choose in the settings of a game is kept in `non_steam_links.json` in the same folder. There a shortcut can also be tied to a supported game by its Steam number, whatever the shortcut is called:

```json
{"2900000001": {"reader_appid": 1091500}, "2900000105": {"emulator": "custom", "title_id": "A1B2C3D4E5F60001"}}
```

[Supported games](supported-games.md) · [Settings on the PC](pc-first-start.md) · [Report a problem](alpha-testers.md) · [README](../README.md)
