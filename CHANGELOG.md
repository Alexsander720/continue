# Changelog

All notable public changes are recorded here. Continue? follows semantic versioning once the public alpha starts.

## 0.3.0 — 2026-12-29

The first release after 0.1.7. What was prepared as 0.2.0 is part of it.

### Works with the new Steam

- Steam rebuilt its interface on 16 December 2026, and 0.1.7 does not appear in it at all. This version works with the new client and with the one that came after it on 23 December. On Deck, the tested and recommended combination is SteamOS 3.9.8 with Decky Loader 4.0.0; other SteamOS/Decky combinations have not been verified for this release.
- Continue? finds the parts of Steam's pages by the names in the installed client itself, not by their place on the page. When a later update moves something, that one feature switches off, says so in the settings and leaves Steam's own page as it was.
- A mistake inside the Continue? panel can no longer take down Steam's game page.
- On the Deck, Decky Loader 4 keeps putting Steam's original drawing functions back. The tabs of the library, the buttons on the game page and the controller percentage now survive that, and they go away completely when the plugin is unloaded.

### New: the card

- **It starts with the story.** The place or the mission from your save is the title, the chapter and the current objective stand under it, then come the facts that matter in this game. The number of Steam achievements closes the row.
- **What changed since last time**: "Last session: +1 h 25 min · +2 achievements · Greenpath → City of Tears". Only places of one and the same playthrough are compared.
- **Every game has a card.** Without a save reader it shows the latest achievement and the next one with its progress, the last screenshot or recording and what the buttons of the controller do.
- **Every supported game has a look of its own**: a line beside the card (four card suits, a sunflower, a prison chain, a katana, a witch's staff), an accent colour, and icons after the pictures of the game. Games with pixel art or a bright drawing style have coloured icons, realistic ones white silhouettes.
- **A picture from the save.** Fran Bow and Cyberpunk 2077 store a screenshot next to every save, and the card shows it.
- **You decide what is on it.** By default a card shows only what matters now; Brief, Essentials or Everything changes how much, for all games or for one. Every line also has its own switch and place, on the card in Big Picture, on the banner of the ordinary Steam window and in the settings, where a line that is off still shows what it holds. You can add up to eight lines of your own.
- The background is the game's clean library art in double resolution instead of the small store header with the title painted in. Artwork you set yourself in Steam stays.
- The time to finish the story stands next to Play, together with how far you are: "~11.4 / 18 h (63%)".

### New: 14 games, 38 in all

What each card shows is in the [table of games](docs/supported-games.md).

- **Balatro**: ante, blind and the score to beat, deck, stake or challenge, money, jokers and hands, and the four progress counters of the game.
- **Celeste**: the last checkpoint of the climb, strawberries of the chapter, berries, cassettes and crystal hearts of every side.
- **Crash Bandicoot N. Sane Trilogy**: the last level and what is still left on it, the game's own hint while its gem or crystal is missing, the next boss, crystals, gems, relics and keys, and how far the other two games are.
- **Cult of the Lamb**: the day, the quest you pinned to the screen, eight collections.
- **Cyberpunk 2077**: the district or the place inside it, the tracked job and its objective, the main job, gigs, cyberpsychos and the rest of every district by the rules of the game's achievements, lifepath and attributes.
- **Dead Cells**: the biome of the run and the boss cells switched on, time and gold, then wins, runes, biomes, weapons, skills, mutations and outfits. Add-ons count only if you have them.
- **DEATH STRANDING DIRECTOR'S CUT**: the place, the delivery and what is left to do for it.
- **Dispatch**: the episode you reached, shifts, the rating of the branch, dispatches and hacks.
- **Fran Bow**: the chapter, the things in Fran's purse and the achievements of the chapter, as pictures.
- **Ghost of Tsushima DIRECTOR'S CUT**: where you stand, the tracked tale and its objective, your title, stances, the Sakai katana, unspent technique points, tales, activities and freed places, with Iki Island apart.
- **Hades**: the escape attempt in progress or how the last one ended in the words of the Security Log, weapon and aspect, the closest prophecy of the Fated List, eight counters, seven resources, best time. And whether Cerberus was petted.
- **Hades II**: the night and how it ended, Chaos Trials by name, your own Forget-Me-Not with what is still missing for it, weapon and aspect, records on both routes, twelve counters, eight resources.
- **SILENT HILL f**: the place and the objective, the chapter, documents, journal, omamori and endings.
- **Stardew Valley**: the date, the newest quest of the journal and its objective, gold, the mines and the Skull Cavern, the Community Center, five skills, eight collections.

### Better: the games that were there

- **God of War Ragnarök**: what to do next in the words of the game's journal, the place and the quest in the language of Steam, what is left to find in the area where you stand, how far the story is, and chests, lore, artifacts, treasure, rifts and remnants out of all there are. Kinds of finds that appear later in the story are named only after you meet the first one.
- **Clair Obscur: Expedition 33**: the map and the last rest point, the act and the task, the party with levels, journals, music records, Lost Gestrals, Nevron quests, Gestral Games and Monoco's skills, relationships, Pictos, New Game+. All names are now the official ones in seven languages.
- **Life is Strange: Double Exposure**: the scene and what happens in it, the photos of every chapter, the game's own hint where the missing photo of this scene lies, and your last major choice.
- **Hollow Knight**: where your Shade waits and with how much Geo, Steel Soul, masks, soul vessels, nail, and twelve counters by the rules of the game's own 112 %. Saves of the native Linux version are found.
- **Nine Sols**: what you left behind after a death or what is still in the zone, level, skill points, Jin, and nine counters with the game's own totals.
- **Slay the Spire**: act, hero and floor, the boss ahead, room, HP, gold, ascension and keys; between runs how the last one ended, victories, ascension of every hero, cards and relics seen.
- **Inscryption**: Kaycee's Mod between the runs too, with the challenge level, conquered challenges, starter decks and wins.
- **SILENT HILL 2**: a Survival Dossier behind the ECG button, new pictures for Strange Photos and Glimpses, names no longer in capitals.
- **Little Nightmares**: what is found in this chapter and in the whole game, deaths, names in six languages. The card had looked for the saves in the wrong folder and so never appeared; now it does, for the Enhanced Edition too.
- **Little Nightmares II**: the remains of the chapter and of the whole game, your hats as pictures, how long Mono has held Six by the hand, deaths. The Enhanced Edition is read as well.
- **It Takes Two**: the minigames you have found in this chapter and in the whole game, and who has won more of them, May or Cody. Names in six languages.
- **Hogwarts Legacy**: what to do now in the tracked quest, in the words of the game, the emblem of your house, and pages, Merlin Trials, hotspots, platforms, balloons and astronomy tables out of all there are. Seven pages of the Collections can be switched on. Names in six languages instead of two.
- **Until Dawn**: clues, totems and butterfly effects out of all there are, and on request the three lines of clues and the six kinds of totems. Names in six languages instead of two.
- **UNDERTALE**: the things you carry can be switched on.
- **Life is Strange 2** names a chapter only when the save points to exactly one. Marvel's Spider-Man 2, NieR:Automata and UNCHARTED show the chapter as the title when the save has no place.
- Counters look alike in every game, finished ones are coloured, and one that is still at zero does not take a place.
- Numbers, fractions, percentages and lists are written the way each language does it, with guarded save-completion percentages kept below 100% until complete. Some achievement and health displays still round to whole percentages.

### New: beside the card

- **The ordinary Steam window** ([guide](docs/desktop-steam.md)). The card and the background stand on the banner of the game page, with bespoke per-game styling for every supported title, plus the story time and the size on disk next to Play. Optional: a tidier page and a filter by drive in the library.
- **Copies from Epic, GOG, Heroic and Lutris** read their own save, on the Deck and Linux from their own Proton or Wine folder. The progress of a Steam copy never ends up on them ([guide](docs/non-steam-and-trophies.md)).
- **Emulators**: RPCS3, shadPS4, PPSSPP, PCSX2, Dolphin and RetroArch show the date of the save and, where the game writes it, the chapter. RPCS3, shadPS4 and RetroAchievements add trophies with an alert in the game.
- **Games added by the community.** A game with a readable save needs one JSON file, and [anyone can share one](community_readers/README.md). The list starts with Mixtape, Split Fiction and Lost and Found Co. Off by default; when switched on, the list comes from the project's GitHub page once a week. The request says nothing about you, and a definition never runs code.
- **Background scenes** ([guide](docs/scene-packs.md)): your own looping videos as a pack, pinned or changing with the time of day. No footage comes with Continue?.
- **The same card on the PC and the Deck** ([guide](docs/profile-sync.md)): settings go over in a file or over your Wi-Fi with a PIN.
- **TEKKEN 8**: your rank from the public Wavu Wank statistics, off by default ([guide](docs/tekken-wavu.md)).
- **Smooth start of a game** works in both Big Picture and the ordinary Steam window on Windows. Off by default. With a live menu scene installed, it holds the clean menu frame 1:1 until the game's own title screen fades in; with regular artwork it holds the card art cleanly while the game loads. Turn it on and choose **Test transition** to preview.
- **Windows GUI setup manager.** Running `Continue\setup.cmd` opens a native Windows setup window (Install/Update, Status, Diagnostics, Uninstall — no admin rights needed; pass `--cli` for terminal mode).

### Better: settings and speed

- The settings are sorted into sections with plain names. In the ordinary window they open from the banner of the game, and the page of card fields shows one row per field with a toggle and arrows.
- The developer report can be made in Big Picture on the PC as well, and it names the installed Steam version again.
- Long cards use up to three lines; narrow previews may hide enabled facts when space runs out. In the full card layout, the text over a video uses the full width, portraits get smaller before they touch the text, and a soft shade keeps everything readable on a bright picture.
- Logos that are black or partly black (Ghost of Tsushima, Forza Horizon, Portal) are readable on the dark card.
- On the Deck the settings fit into Quick Access, are grouped under titles and say next to the button what happened.
- Most saves are read in a few hundredths of a second, and a slow one can no longer hold up the page.
- The PC program starts faster, is 5 MB smaller and does nothing while Steam is minimized or in the background during a game.
- [One command](docs/install-deck.md#with-one-command) installs or updates the plugin on the Deck. It checks the SHA-256 of the file first and leaves the old version in place when something goes wrong.
- PC setup and repair bring the previous version back when the new one does not answer, and an update tells you afterwards how it went.
- Release files carry a GitHub build attestation: `gh attestation verify <file>.zip --repo Alexsander720/continue`. DeckyHub recognises the installed plugin.

### Fixed

- **Several people on one Deck or PC.** Account-scoped Steam data follows the signed-in account. Saves in shared game folders follow the game's own account handling. If Steam cannot identify the account, the newest local data may be used, or ambiguous sources may be omitted.
- After an update the new pictures of the games are really shown. Until now those of the first installed version stayed.
- No dark strip under the row with Play in Big Picture after Steam's update of 23 December, and the text on the picture has its shadow again.
- Two dozen lines beside the card were silently missing on the Deck.
- UNCHARTED showed a card only to those who play in English or Russian, and Horizon Forbidden West the level only in three languages. Both now work in every language of the game.
- Bazzite and other systems where `/home` is a link, and Steam libraries on a microSD card that are reached through a link: saves and games are found. An unplugged library no longer hides the ones after it. Experimental desktop Linux discovery covers native, Flatpak and Snap Steam roots, custom XDG save paths, and Bazzite’s symlinked `$HOME`; real desktop Linux acceptance is still pending.
- OneDrive: saves that Windows keeps in the cloud no longer count as links and are read.
- Hollow Knight and Nine Sols work on a clean Windows PC. They needed a program that was not always there.
- Saves of the native Linux versions of UNDERTALE and Life is Strange 2 are found, and so are saves on other drives, Until Dawn in a moved Documents folder and REANIMAL in every folder it uses.
- While Steam shows its launch screen, the card steps aside instead of drawing a second logo. A game that is not installed no longer asks you to open it and save.
- A failed download is tried again within minutes instead of a week, and lowering the storage limit frees the space at once.
- Switching the automatic music off no longer stops the background videos.
- Notes made in earlier versions are kept and can be read, edited and removed. New ones are not offered any more.
- Removing Continue? also removes the copies kept for updates and works when Steam has been moved or removed.
- The picker of covers and logos on the PC speaks your language when something goes wrong, and a SteamGridDB key that is not accepted can be replaced right there.
- Setup, status and removal on Windows say in plain words what they do and what went wrong.

### For contributors

- [AGENTS.md](AGENTS.md) describes a finished card, and `python tools/gate/check_cards.py <slug>` checks it: every counter, every name and the word for it in seven languages.
- Tools that read the files of games: `tools/unreal_io.py`, `red_engine.py`, `sucker_punch.py`, `alchemy.py`, `lua_data.py`, `supergiant_tables.py`, `god_of_war_tables.py`, `steam_schema.py`. Where every table comes from is in [game text sources](docs/game-text-sources.md) and [NOTICE](NOTICE.md).
- `tools/inspect_save.py` compares JSON, INI, XML, GVAS and SQLite saves and generates community definition drafts for JSON, INI and XML; `tools/validate_community_reader.py` checks it, and there are [examples](examples/community_readers/). Formats: JSON, INI, XML, regular expressions, SQLite, GVAS and MessagePack. A definition can count entries, take the last one and read keys with dots.
- A fact can name its own picture, and a row of pictures can stand without numbers. A new game no longer has to be entered in a list of allowed icons.
- The website draws its cards with the code of the plugin: run `python tools/build_site_cards.py` after a change of the card.
- The link checker looks at headings too, and the ZIP files are the same byte for byte on Windows and Linux.

## 0.1.7 — 2026-12-01

Steam Deck and Windows Big Picture update. Both ZIPs ship with SHA-256 checksums.

### Added

- Four more interface languages: German, Spanish, Brazilian Portuguese and Simplified Chinese. That makes 7, and the plugin follows your Steam language. A parity test keeps every language complete.
- **Hogwarts Legacy** shows your current location and the quest you are tracking. The location comes from `SaveGameList.sav` next to the save, the quest from the save's mission table.
- **Inscryption** shows the current Kaycee's Mod region (The Woodlands, The Wetlands, The Snow Line).
- `pc/diagnose.ps1`: a read-only Windows diagnostic for bug reports. It checks Python, Steam remote debugging, ports 8080/8793, scheduled tasks and recent logs, and strips user names, paths, Steam IDs, IP and MAC addresses, emails and tokens from the output.

### Changed

- When a supported game has no save yet, the card shows a short hint instead of staying empty. Unsupported games look the same as before. On PC, "Hide story" hides the hint too.
- A slow save can no longer hold up the game page: the card gives up after 2.5 s on the UI side, and the backend runs at most two save reads at a time with a 2 s budget.
- New README video: six games recorded live in Steam Big Picture with gameplay backgrounds.

### Fixed

- **Slay the Spire** character and act names were Russian-only. They now come from the game's own localization files in all 7 languages.
- All 24 save readers were fuzzed with broken and truncated saves; 49 edge cases fixed. Reads are capped at 64 MiB, symlinks and junctions above the save folder are refused, and an invalid AppID no longer raises.
- `pc/install.ps1` failed on Windows profiles whose path has an apostrophe or non-ASCII characters (for example `O'Connor`).

### For contributors

- `plugin/py_modules/ddsaves/_engines.py`: shared stdlib helpers for bounded reads, INI/JSON/XML without `xml.etree`, read-only SQLite and GVAS/NRBF bridges, with tests.
- CI runs the bubblewrap sandbox tests live on Ubuntu 24.04 and checks every local link in the docs and site.

## 0.1.6 — 2026-11-30

Steam Deck and Windows Big Picture update. Both ZIPs ship with SHA-256 checksums.

### Added

- **Graveyard Keeper 2** (`4358690`), the first community-contributed reader and the 24th public reader. Its card shows the current day, graveyard quality, church quality, and town happiness on Deck and PC. [PR #5](https://github.com/Alexsander720/continue/pull/5)
- [GitHub Discussions](https://github.com/Alexsander720/continue/discussions) for game requests and save samples, plus a [15-minute guide to contributing a reader](docs/add-a-game.md).

### Fixed

- Decky 3.3.1 can load the plugin with its bundled Python 3.14 even when the `xml` package is absent. [PR #1](https://github.com/Alexsander720/continue/pull/1)
- On desktop Linux, the plugin resolves the Steam user's home directory when looking for saves. [PR #2](https://github.com/Alexsander720/continue/pull/2)
- The game-page overlay follows the actual Steam hero dimensions and uses the full viewport safely in Clean Gameview. [PR #3](https://github.com/Alexsander720/continue/pull/3)
- Linux save readers run in a bubblewrap sandbox with read-only save mounts when bubblewrap and user namespaces are available. [PR #4](https://github.com/Alexsander720/continue/pull/4)
- CI handles gitignored save stages explicitly. It runs synthetic reader tests without local saves and checks real stages when they are available.

Thank you to [@Guacam-Ole](https://github.com/Guacam-Ole) for all five PRs, including the compatibility fixes, overlay sizing, Linux sandbox, and the first community reader.

## 0.1.5 — 2026-11-24

Steam Deck and Windows Big Picture update (`continue-deck-0.1.5.zip` and `continue-pc-0.1.5.zip` with `.sha256`).

### Added

- **Sally Face** (`541570`, 23rd public reader): episode title, current objective, pocket inventory with item icons, remaining episode achievements with Steam achievement icons, and the game's custom visual theme.
- **God of War Ragnarök**: Nine Realms favors icon row (Odin's Ravens, Draugr Holes, Hel Tears, Lindwyrms, Stags of Yggdrasil, Berserker Souls, Nine Realms in Bloom) and Nornir Chests row (Chests, Idunn Apples, Horns of Blood Mead) with custom icons, plus an exact Table 1 journal counter for Odin's Ravens.
- **SILENT HILL 2 Remake**: expanded live save reader with James's vitals/condition row (health, drinks, syringes), arsenal with ammo and weapon kill counters, pocket key items with item icons, Strange Photos (`X / 26`), Glimpses of the Past (`X / 26`), memos, and survival stats.
- Shared themed card visuals across Deck and PC: decorative vertical rails per catalog game, accent-matched Play button styling, and a static vector flashlight beam for Alan Wake.
- Controller button prompt glyphs derived from Kenney Input Prompts (CC0) on Windows Big Picture.
- Windows local Steam Game Recording discovery and HEVC → AVC background clip normalization, plus `-OwnerThemeOnly` compatible visual installation mode.

### Changed

- Unified `groups` icon-row renderer in the shared frontend (`plugin/dist/index.js`) and safe lazy icon caching in `plugin/main.py` for both Steam Deck and Windows Big Picture.
- Updated the website showcase, README files (EN/UK/RU), and installation guides for `0.1.5` and 23 public readers.

## 0.1.4 — 2026-10-16

Steam Deck and Windows Big Picture release. Tested on a real Steam Deck OLED and Windows 11 x64.

### Added

- Public Windows / Steam Big Picture package (`continue-pc-0.1.4-r19.zip` with `.sha256`), tested on Windows 11 x64 and automated test suites.

### Changed

- Theme music plays as exactly one track: no overlapping or doubled audio across page changes.
- Music pauses when a game starts or the Deck goes to sleep, and resumes when you come back.
- Volume and **No music** in Quick Access now apply instantly to the track that is already playing.
- Battery care on Steam Deck: the first music setup asks for a charger at 30% or below.
- Revoking media consent stops active downloads immediately and removes temporary files.
- Fact icons and portraits restored for NieR:Automata, Horizon Forbidden West, and Alan Wake.
- Clear theme statuses: when YouTube temporarily rejects a request, the plugin says so and lets you retry later.
- More reliable media helper on Steam Deck: it runs with a clean environment under Decky.

## 0.1.0-alpha — 2026-10-10

First installable public alpha for Steam Deck testers.

### Added

- Self-contained Decky package with the Python save readers, localized data, frontend, and media manager included.
- English, Ukrainian, and Russian plugin interface.
- 22 public-alpha readers: Alan Wake, Clair Obscur: Expedition 33, God of War Ragnarök, Hogwarts Legacy, Hollow Knight, Horizon Forbidden West, Inscryption, It Takes Two, Life is Strange 2, Life is Strange: Double Exposure, Little Nightmares, Little Nightmares II, Marvel's Spider-Man 2, NieR:Automata, Nine Sols, REANIMAL, SILENT HILL 2, Slay the Spire, The Last of Us Part II Remastered, UNDERTALE, Uncharted: Legacy of Thieves Collection, and Until Dawn.
- Deterministic EN/UK/RU golden snapshots for every available research fixture, plus an explicit-only `--update` generator and readable structural diffs.
- Steam, YouTube, local Steam Game Recording, and artwork background choices. YouTube and theme music have separate consent dialogs.
- Light, Balanced, and Maximum presets; 1/2/4/8 GB cache budgets; live Steam Home background; optional brightness bar.
- Daily release checks that require both a ZIP and matching SHA-256 and delegate installation to Decky.
- **Collect a developer report**: exact pre-save JSON preview, one-use preview token, Desktop/Downloads ZIP, bounded log tail, reader timing/status, cache state, and identity/path redaction. Saves and media are excluded.
- EN/UK/RU alpha tester guides and GitHub issue templates.
- Browser layout regression renders for Deck, 720p, 1080p, and high-DPI 1440p in all three languages.

### Changed

- The website and README files now describe the installable Deck alpha instead of a presentation-only preview.
- The website catalog matches the 22 readers in the public build. Unproven ENSLAVED was removed; Alan Wake and Uncharted were added.
- Report-dialog actions fit on the Deck-sized viewport without losing either button.

### Intentionally not included

- Windows/Steam Big Picture runtime and installer. They remain later work.
- Sally Face and Alice: Madness Returns readers: the available research did not meet the multi-stage proof gate.
- ENSLAVED, LEGO Harry Potter, and Bleach readers: excluded by the public build allowlist.

### Known alpha limits

- A reader is skipped by the golden suite when its private research fixture is absent. The current local run has no fixture for God of War Ragnarök or The Last of Us Part II Remastered.
- Real-device focus, suspend/resume, Decky installation/update, and Steam-client-version compatibility still require testing on physical Steam Deck hardware.
- Game text can fall back to proven English when the installed game data has no demonstrated Ukrainian string.

See [installation](docs/install-deck.md), the [tester checklist](docs/alpha-testers.md), and the [roadmap](docs/ROADMAP.md).
