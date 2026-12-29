<div align="center">

<img src="docs/img/banner-en.jpg" alt="Continue? Your games remember where you stopped. The page of Cyberpunk 2077 on a Steam Deck" width="100%">

**English** · [Українська](README.uk.md) · [Русский](README.ru.md)

</div>

Continue? shows where you stopped in a game, right on its Steam page: the chapter, the place and the current objective from your own save. Behind them plays the game's trailer or your own recorded gameplay.

It runs on **Steam Deck** as a Decky plugin and on **Windows** in Big Picture and in the ordinary Steam window. Free, open source, public alpha.

[Install](#install) · [Supported games](docs/supported-games.md) · [Questions](#faq) · [Examples in the browser](https://alexsander720.github.io/continue/)

<div align="center">

<img src="docs/img/hero-live-steam.webp" alt="Six game pages in Steam Big Picture with Continue?: SILENT HILL 2, God of War Ragnarök, Clair Obscur: Expedition 33, Marvel's Spider-Man 2, Hollow Knight and Until Dawn" width="100%">

<sub>Recorded in Steam Big Picture on Windows with real saves. <a href="docs/img/hero-live-steam.mp4">Watch as MP4</a> · <a href="https://www.youtube.com/watch?v=oEFTgzL4z_Y">Real seamless Steam-to-game menu launch (YouTube)</a></sub>

</div>

## In the ordinary Steam window (Windows)

Unedited full-window captures of regular desktop Steam with per-game styling, drive filter (`All / C: / E:`), play bar (story time, 100% time, disk size), and the optional tidy page layout:

<img src="docs/img/desktop-gow-full.jpg" alt="God of War Ragnarök in regular desktop Steam with Continue?: save progress card, drive filter, HLTB and disk size in the play bar, and tidy page layout" width="100%">

<img src="docs/img/desktop-sm2-full.jpg" alt="Marvel's Spider-Man 2 in regular desktop Steam with Continue?: custom per-game red theme and typography, save counters, drive filter, and tidy page layout" width="100%">

## What it does

- **Reminds you where you were.** The place and the mission come first, then a few facts that matter in this very game: who is still alive in Until Dawn, what is left in James's pockets in SILENT HILL 2, how many seals you hold in Nine Sols. [38 games](docs/supported-games.md) have a save reader of their own.
- **Says what changed since last time:** "Last session: +1 h 25 min · +2 achievements · Greenpath → City of Tears".
- **Helps with the rest of the library.** Other games show your latest achievement and the next one, the last screenshot and what the controller buttons do. The time to finish the story stands next to Play.
- **Fills the page with the game.** The background is the trailer from Steam, your own Steam recording, a YouTube video if you allow it, or plain artwork. Theme music is optional.
- **Shows only what you want.** A card starts with the main things. Choose **Brief**, **Essentials** or **Everything** for all games or for one, and switch any line on or off.

<img src="docs/img/card-levels-en.jpg" alt="Hades II at the three levels: Brief, Essentials and Everything" width="100%">

<img src="docs/img/before-after-steam.png" alt="The Until Dawn page in Steam Big Picture without Continue? and with it" width="100%">

## Made with AI, no AI inside

Most of the code was written with AI coding agents. I decide what gets built, and every version is tried on my own PC and Steam Deck before it comes out. The Decky Store does not accept plugins made this way, so Continue? is not listed there and installs from a ZIP file.

The plugin itself has no AI in it. It reads fields from the save and takes names from the game's own files. To get onto the card, a field has to change the right way between different saves of a playthrough; [the table of games](docs/supported-games.md) says how many saves each reader was checked on. What could not be proven is left out, not guessed.

<a id="install"></a>

## Install

**Steam Deck** (needs [Decky Loader](https://decky.xyz))

1. Download `continue-deck-0.3.0.zip` from the [latest release](https://github.com/Alexsander720/continue/releases/latest). Do not unpack it.
2. In Gaming Mode press `…`, open Decky's settings and turn on **General → Developer mode**. Then **Developer → Install Plugin from ZIP File** and pick the file.
3. Open any game. Settings are in the Decky panel under **Continue**.

In Desktop Mode [one command](docs/install-deck.md#with-one-command) does the same and checks the file's SHA-256 first. [Full guide: updating, removing, problems](docs/install-deck.md)

**Windows 10 and 11**

1. Download `continue-pc-0.3.0.zip` from the [same page](https://github.com/Alexsander720/continue/releases/latest) and unpack it into an ordinary folder.
2. Close your games and run `Continue\setup.cmd`.
3. Setup asks to switch on Steam's local debugging port: Continue? adds itself to Steam's pages through it. Steam restarts once.

[Full guide](docs/install-pc.md) · [Desktop Steam](docs/desktop-steam.md)

**Linux desktop** without Decky is [experimental](docs/install-linux.md).

## Games

Alan Wake, Balatro, Celeste, Clair Obscur: Expedition 33, Crash Bandicoot N. Sane Trilogy, Cult of the Lamb, Cyberpunk 2077, Dead Cells, DEATH STRANDING, Dispatch, Fran Bow, Ghost of Tsushima, God of War Ragnarök, Graveyard Keeper 2, Hades, Hades II, Hogwarts Legacy (PC only), Hollow Knight, Horizon Forbidden West, Inscryption, It Takes Two, Life is Strange 2, Life is Strange: Double Exposure, Little Nightmares, Little Nightmares II, Marvel's Spider-Man 2, NieR:Automata, Nine Sols, REANIMAL, Sally Face, SILENT HILL 2, SILENT HILL f, Slay the Spire, Stardew Valley, The Last of Us Part II, UNCHARTED: Legacy of Thieves, UNDERTALE, Until Dawn.

[What each card shows](docs/supported-games.md). Copies from Epic, GOG, Heroic and Lutris are read too, and emulated games show their save date and trophies: [non-Steam games](docs/non-steam-and-trophies.md).

**Your game is not here?** Switch on the [list of games added by the community](community_readers/README.md), [describe the save yourself](docs/community-readers.md) in one JSON file, or send two to four saves of one playthrough in [Discussions](https://github.com/Alexsander720/continue/discussions).

## Extras, all optional

- [Background scenes](docs/scene-packs.md): your own looping video instead of a trailer, by time of day if you like.
- Deck: **Installed** and **From PC** tabs in the library, a brightness bar, a moving background on the home screen.
- [Desktop Steam](docs/desktop-steam.md): a tidier game page and a filter by drive.
- [The same card on both devices](docs/profile-sync.md): hidden fields and their order go from PC to Deck, or back, in a file or over your Wi-Fi.
- [Trophies](docs/non-steam-and-trophies.md) for emulators and copies from other stores, RetroAchievements included.
- [TEKKEN 8](docs/tekken-wavu.md): your rank from the public Wavu Wank statistics.
- A mode that hides the card and the video for adult games.

## Saves and privacy

- Saves are only read, never written. On the Deck and Linux the readers use a network-isolated sandbox when available; otherwise they run in-process. See [SECURITY.md](docs/SECURITY.md).
- No account, no telemetry, no server of mine. Your saves stay on your device.
- Continue? goes online for trailers and artwork from Steam, story length from HowLongToBeat, the ProtonDB mark on the Deck and a daily look at GitHub for updates. These requests name the game, never you. YouTube, theme music, SteamGridDB, RetroAchievements, TEKKEN 8 and the community list stay off until you switch them on.
- On Windows the debugging port listens on `127.0.0.1` only. Other computers cannot reach it, but any program running under your Windows account can. Setup asks before turning it on. After removing Continue? and restarting Steam, debugging enabled by Continue? is disabled; pre-existing debugging configuration is preserved.

More in [SECURITY.md](docs/SECURITY.md).

<a id="faq"></a>

## Questions

**The card is behind, or shows no progress.** It shows the last save. Play on without saving, or open the page before Steam Cloud has brought the save, and it shows the older state.

**Can it break my saves or start a game by itself?** No. It opens saves for reading only and never starts a game.

**Several people use one Deck.** Account-scoped Steam data follows the signed-in account. Saves in shared game folders follow the game's own account handling. If Steam cannot identify the account, the newest local data may be used, or ambiguous sources may be omitted. See [SECURITY.md](docs/SECURITY.md).

**How much battery does it take?** On my Steam Deck OLED a game page with a 1080p video and music drew 6.5 W, the same page with a still picture 4.9 W (45-second averages, 13% brightness). The Light preset, which is the default, shows a still picture on battery and no video on the home screen.

**Will it survive Steam updates?** Not always by itself. Steam changes its interface now and then: the client of December 2026 broke version 0.1.7 completely. When a part of Steam that Continue? relies on is gone, that feature switches off and Steam's own page stays as it was until an update.

**Which languages?** English, Ukrainian, Russian, German, Spanish, Brazilian Portuguese and Simplified Chinese. It follows Steam's language.

**Which theme is on the Deck screenshots?** CSS Loader with Clean Gameview and Round. Continue? does not need them.

**DeckyHub?** It recognises Continue?, so the plugin shows up there as installed.

<a id="contributors"></a>

## Help

- [Add a game](docs/add-a-game.md), with or without programming.
- Something is wrong? [Tell me](docs/alpha-testers.md), in any language. **Collect a developer report** in the settings packs the technical details into a ZIP, without saves, names or Steam IDs.
- Code and translations: [CONTRIBUTING.md](CONTRIBUTING.md). Plans: [roadmap](docs/ROADMAP.md). Changes: [changelog](CHANGELOG.md).

Thanks to [@Guacam-Ole](https://github.com/Guacam-Ole) for the Graveyard Keeper 2 reader, the Linux sandbox for save readers and the fixes for Decky's Python and desktop Linux.

<a id="support"></a>

## Support

Continue? is free and will stay free. Donations go into development and the AI subscription it is built with.

<table align="center"><tr>
<td align="center"><img src="site/img/qr-mono.png" width="132" alt="QR: monobank jar"><br><b>monobank jar</b></td>
<td align="center"><img src="site/img/qr-trc20.png" width="132" alt="QR: USDT TRC20"><br><b>USDT · TRC20</b></td>
<td align="center"><img src="site/img/qr-bep20.png" width="132" alt="QR: USDT BEP20"><br><b>USDT · BEP20</b></td>
</tr></table>

- **monobank jar** — <https://send.monobank.ua/jar/3zsHTXdRbt> · jar card `4874 1000 3320 3608`
- **PayPal** — [details on the project site](https://alexsander720.github.io/continue/#support)
- **USDT · TRC20** (Tron) — `TKhmtVEnuU5w73YMPT8adh7t3VZKJUUxmC`
- **USDT · BEP20** (BNB Smart Chain) — `0xDC0c682922bF3194693774743fBB3fd20E7754c3`

<a id="license"></a>

## License

The code is **GNU GPL v3** with the additional terms in [NOTICE.md](NOTICE.md): keep attribution, mark your changes, and do not imply endorsement with the name or logo. See [LICENSE](LICENSE).

Game names, logos, artwork and footage belong to their owners and are not covered by the code license. Game icons and portraits only identify the games; to have something removed, open an issue. The release ZIP packages contain no third-party video or music; the website includes attributed silent trailer excerpts. [Asset sources](site/img/ASSET_SOURCES.md) · [Demo sources](site/DEMO_SOURCES.md). Continue? is not affiliated with Valve.

**Continue? by Doctor_Nerd — https://github.com/Alexsander720/continue**

<div align="center"><sub>Made in Ukraine by Doctor_Nerd · <a href="https://github.com/Alexsander720">@Alexsander720</a></sub></div>
