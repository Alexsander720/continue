# Roadmap

What is being worked on, what people asked for and what will not happen. What already came out is in the [changelog](../CHANGELOG.md).

## Next

- **More games.** The God of War Ragnarök card is the measure for a new one: the place, the current quest, and the counters that matter in this game with totals taken from the game itself. The fastest way to the game you miss is [two to four saves of one playthrough](add-a-game.md) or a [JSON definition](community-readers.md).
- **Linux desktop without Decky.** The installer passes its tests. It still needs people to try it with a real Steam and a controller on Bazzite, ChimeraOS, Arch and Ubuntu. [Linux guide](install-linux.md)
- **More kinds of Windows PCs.** It is developed on Windows 11 x64. Reports from Windows 10, ARM64 and PCs with strict antivirus software help most.
- **Names in your language.** The card uses the game's own translation where it is known. Several readers still have names only in English and Russian.

## Asked for, and what each one needs

- **The Witcher 3.** Asked for more than once. Needs the game and three or more saves from one playthrough; anyone who has both can start with the [guide](add-a-game.md).
- **Black Myth: Wukong, Sifu, Alice: Madness Returns.** Saves exist, but not yet several steps of one playthrough, so nobody can prove what the numbers in them mean.
- **Resident Evil 4 (2023).** Its saves are encrypted and tied to the player's Steam account. Continue? does not ship keys for that, so the game keeps the common card.
- **The same card inside Millennium.** Continue? already adds its own banner to desktop Steam. A Millennium plugin would be a second program to repair after every Steam update. The readers are plain Python under GPL-3.0, and help with a port is welcome.
- **Archipelago (multiworld randomizer).** The progress lives on an Archipelago server and not in the save, so this needs its own opt-in design.

## What will not happen

- **The Decky Store.** It does not accept plugins written with AI coding agents, and this one is. Continue? comes as a ZIP file from [GitHub Releases](https://github.com/Alexsander720/continue/releases/latest).
- **An AI that retells your story.** It would be guessing. The card says only what the save says.
- **Writing to saves, or getting around a game's encryption or DRM.**
- **Accounts, telemetry, a server.**
