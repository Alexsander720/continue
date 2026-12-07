<div align="center">

<img src="docs/img/banner-en.jpg" alt="Continue? — Remember the adventure. Pick up where you left off." width="100%">

**English** · [Українська](README.uk.md) · [Русский](README.ru.md)

![Status](https://img.shields.io/badge/status-public%20alpha-c8a96a)
![Targets](https://img.shields.io/badge/target-Steam%20Deck%20%2B%20Big%20Picture-2a475e?logo=steam&logoColor=white)
![License](https://img.shields.io/badge/code-GPL--3.0-59bf40)

**Live game video right inside your Steam game page, plus where you left off from your real save.**

</div>

- Customize card fields per game: hide or reorder details and sections, and add your own chips and counters.

Continue? turns every Steam game page on **Steam Deck** (Decky Loader) and **Windows/Linux Big Picture** into a live title screen: **37 built-in save readers** plus **Adaptive Auto-Theming**, **Universal Iconic Fact Cards**, **Universal Save Radar + Zero-Code Auto-Reader** (JSON/INI/XML/GVAS/SQLite/MessagePack/ZIP/gzip/zlib with automatic multi-slot & cross-user SteamID wildcards, **7-language "Since last session" diff line**, and **Read-Only Steam Cloud conflict warnings**), **1-Click Read-Only Save Backup ZIP** (Steam + Emulators), and **Playthrough Journal** work across your entire library offline.

[Install on Steam Deck](docs/install-deck.md) · [Install on Windows PC](docs/install-pc.md) · [Linux Desktop (experimental)](docs/install-linux.md) · [Quick install](docs/quick-install.md) · [Latest release (`v0.2.0`)](https://github.com/Alexsander720/continue/releases/latest) · [Interactive site demo](https://alexsander720.github.io/continue/)

> **Want your favorite game added?** Drop 2 to 4 saves from one playthrough in [GitHub Discussions](https://github.com/Alexsander720/continue/discussions), or build a reader yourself (human or AI-assisted) with the [15-minute Add a Game guide](docs/add-a-game.md).

<div align="center">

<img src="docs/img/hero-live-steam.webp" alt="Live Steam Big Picture capture: SILENT HILL 2, God of War Ragnarök, Clair Obscur: Expedition 33, Marvel's Spider-Man 2, Hollow Knight, and Until Dawn with live gameplay backgrounds and save progress" width="100%">

<sub>Real Steam Big Picture capture (Continue?: SILENT HILL 2, God of War Ragnarök, Clair Obscur: Expedition 33, Marvel's Spider-Man 2, Hollow Knight, and Until Dawn — live gameplay backgrounds + save progress, no title cards).</sub>

<a href="docs/img/hero-live-steam.mp4"><b>▶ Watch live Steam capture (MP4)</b></a> · <a href="docs/img/tour-en.mp4">Watch 40s interface tour (MP4)</a>

</div>

Continue? never launches games in the background: progress comes from your local save, read-only, and the animated background comes from your Steam Game Recording or the game's Steam trailer.

Add your own [community JSON reader](docs/community-readers.md) without third-party Python code (or auto-generate one from two saves with `tools/inspect_save.py`). Continue? also supports [Non-Steam PC games, console emulators & Universal Local Trophies](docs/non-steam-and-trophies.md) (RPCS3, shadPS4, PPSSPP, PCSX2, Dolphin, RetroArch, local trophy packs, and opt-in RetroAchievements). Optional SFW mode hides Continue?'s card, video and music for known adult games while keeping Steam's static banner.

<details>
<summary>On this page</summary>

- [Why Continue?](#why)
- [What is in the public alpha](#capabilities)
- [Highlights](#screenshots)
- [Supported save readers](#games)
- [Languages](#languages)
- [Install, update, and remove](#install)
- [Sending an alpha report](#report)
- [Browser showcase](#showcase)
- [How it gets the facts](#evidence)
- [Battery and performance](#battery)
- [Development checks](#development)
- [What is next](#roadmap)
- [Hall of Contributors](#contributors)
- [Questions](#faq)
- [Support](#support)
- [License and credits](#license)

</details>

<a id="why"></a>

## Why Continue?

Steam tells you which game you own and when you last played. Continue? adds the context that helps you **continue the game itself**:

- **Return to a story:** the saved chapter, area and objective, when the game stores them.
- **Remember your progress:** collectibles, equipment, currency or surviving characters, depending on the game.
- **Enjoy opening the library:** your own recorded gameplay or a trailer behind the logo, with game art and optional theme music.
- **Stay on the sofa:** the information belongs on the game page, alongside Steam's existing controls.

<a id="capabilities"></a>

## What is in the public alpha

- A self-contained Decky plugin; no PC helper is required on Deck.
- EN, UK, RU, DE, ES, PT-BR, and ZH-CN interface text. Save labels and chapter names come from the game or save where proven; if a game lacks a proven localized string, that reader falls back to its verified English text.
- Per-game background source: Steam, YouTube, Steam Game Recording, or artwork. YouTube and theme-music downloads require separate, explicit consent.
- Light, Balanced, and Maximum media presets. Light and Balanced cap video at 720p; Maximum caps it at 1080p. The cache budget is selected separately (1, 2, 4, or 8 GB).
- A live background on the game page and, when enabled by the selected preset, on Steam Home.
- An optional brightness bar and a setting that avoids duplicating the separate Brightness Bar plugin.
- Daily release checks. Decky is given the release ZIP and its matching SHA-256; Continue? does not replace its own files directly.
- **Collect a developer report** in the `…` menu. You see the complete sanitized JSON before saving the ZIP.
- **Universal Steam Card, Resume Notes & Controls Reminder.** Works for every game in Steam — even without a dedicated save reader or when saves are encrypted. Shows offline last-played, total play time, **offline Steam achievements & latest unlocked milestone** (`appcache/stats/*.bin`), **Steam Game Recording timeline markers & clip thumbnail fallback**, and the last Steam screenshot — all read from local data, no network. Each game also gets a free-text story note and a controls / keybinds cheat-sheet stored only on your device.
- **Portable PC ↔ Steam Deck profile sync** (`pc/sync_profile.py`). Export and timestamp-merge your Resume Notes, Controls Reminders, and per-game card layouts between PC and Steam Deck without ever touching game saves, SteamIDs, or local paths.
- **Non-Steam shortcuts and emulators.** The Universal Card covers Non-Steam library entries too: EmuDeck, Heroic, GOG, and other launchers work automatically — 32-bit unsigned AppIDs are supported.
- **Quick Access save collection button.** One tap in Quick Access packs a save snapshot into a ZIP for game-reader community requests — no finder, no manual path copy.
- **Verified 1-click PC self-updater** (`pc/self_update.py`). Downloads the release ZIP, verifies SHA-256, keeps a rollback copy, and replaces itself only on a clean match.
- **Linux Desktop Big Picture installer** (`docs/install-linux.md`). One script sets up the service on desktop Linux Steam without Decky.

The plugin reads saves and never writes them. Its display is based on the last save, so it may lag behind unsaved gameplay.

<a id="screenshots"></a>

## Highlights

<table>
<tr>
<td width="50%"><a href="docs/img/v020-save-radar.png"><img src="docs/img/v020-save-radar.gif" alt="Continue? v0.2.0 Save Radar, Zero-Code Auto-Reader, Since-Last-Session diff, Steam Cloud conflict alert, and Read-Only Backup ZIP"></a></td>
<td width="50%"><a href="docs/img/v020-journal.png"><img src="docs/img/v020-journal.gif" alt="Continue? v0.2.0 12-Session Playthrough Journal, Return-Gap welcome pill, and HowLongToBeat Story Pace"></a></td>
</tr>
<tr>
<td valign="top"><b>Save Radar, Cloud Guard &amp; Backup ZIP (v0.2.0)</b><br>Read-only save discovery for any game, 7-language <i>Since last session</i> line, Steam Cloud conflict warning before launch, zero-code Auto-Reader, and 1-click backup ZIP. <a href="docs/img/v020-save-radar.png">Full-res PNG</a></td>
<td valign="top"><b>Playthrough Journal &amp; Return-Gap (v0.2.0)</b><br>Offline 12-session timeline, warm <i>Back after N days</i> badge, Resume Note + Controls cheat sheet, and HLTB Story Pace. <a href="docs/img/v020-journal.png">Full-res PNG</a></td>
</tr>
</table>

<br>

<table>
<tr>
<td width="50%"><a href="docs/img/v020-adaptive-card.png"><img src="docs/img/v020-adaptive-card.png" alt="Continue? v0.2.0 Adaptive Auto-Theming and Universal Iconic Card on Steam Big Picture"></a></td>
<td width="50%"><a href="docs/img/before-after-steam.png"><img src="docs/img/before-after-steam.png" alt="Before and after on the same Steam Big Picture game page: Stock Steam vs Continue? with live video background and real save progress (Until Dawn)"></a></td>
</tr>
<tr>
<td valign="top"><b>Adaptive Auto-Theming &amp; Iconic Cards (v0.2.0)</b><br>Genre-matched WCAG-verified palette, live hero-art accent refinement, Steam Cloud guard, and iconic offline fact tiles for every game.</td>
<td valign="top"><b>Stock Steam vs. Continue?</b><br>Same Steam Big Picture page — stock Steam on the left, Continue? on the right (real local save, live background).</td>
</tr>
</table>

<a id="games"></a>

## Supported save readers

The fields below come from the committed golden snapshots. Values that are absent in a fixture are not invented.

Release `v0.2.0` ships **37 built-in save readers + opt-in TEKKEN 8 (Wavu) + Community JSON readers (with 6 starter 7-language templates) + Universal Card for EVERY Steam game** (with **Universal Save Radar, Zero-Code Auto-Reader, 7-language "Since last session" line, Read-Only Steam Cloud conflict guard & Save Backup ZIP**, **12-Session Playthrough Journal + Return-Gap & HLTB Story Pace**, Resume Notes, per-game card field customization, offline Steam Input controls, live trophies, and an opt-in **PS5-style Seamless Launch Curtain** on Windows).

|   | Game | Proven fields shown by the golden snapshots |
| :-: |---|---|
| — | Alan Wake | place, chapter; coffee thermoses, chests, can pyramids, TV and radio shows, signs |
| <img src="site/media/1903340/cover.jpg" width="40" alt=""> | Clair Obscur: Expedition 33 | place, chapter, objective; party levels, story progress, save time |
| — | Cult of the Lamb | day count, followers, play time (stdlib AES-128-CBC + LZ4 + MessagePack, 7 languages) |
| — | Celeste (`504230`) | official area and B/C-side; strawberries, deaths (2 sequential public stages) |
| — | Cyberpunk 2077 (`1091500`) | level, street cred, finished quests (5 sequential public stages; metadata only) |
| — | DEATH STRANDING DIRECTOR'S CUT (`1850570`) | verbatim facility location & active task from `[Slot]`; order number, verbatim delivery title, status, save slot type (`Checkpoint`/`Autosave`/`Manual`), playtime (6 sequential `checkpoint.dat` stages; plaintext header only) |
| — | Balatro (`2379780`) | wins, best Ante, rounds, discovered collection items (3 sequential public stages + local cross-check; non-executing `.jkr` Lua parser) |
| — | Ghost of Tsushima DIRECTOR'S CUT (`2215430`) | Sakai Katana tier, unlocked Charm Slots (`X / 6`), Supplies, Flowers (7 sequential playthrough stages) |
| — | SILENT HILL f (`2947440`) | localized area and active objective from `Game.locres`; story chapter, collected documents (`X / 229`), notebook entries (`X / 279`), Omamori charms (`X / 41`), cleared endings (`X / 5`) (5 sequential `GVAS` stages) |
| — | Crash Bandicoot™ N. Sane Trilogy (`731490`) | completion percentage, Power Crystals, Gems, Time Trial Relics, extra lives (5 sequential Alchemy IGB stages) |
| — | Dispatch (`2592160`) | episodes (`X / 8`), SDN shifts (`X / 13`), branch star rating, successful dispatches, terminal hacks (4 sequential `GVAS` stages + Hero-branch cross-check) |
| — | Hades (`1145360`) | runs, allocated Darkness, active Heat (7 sequential public stages; header only) |
| — | Hades II (`1145350`) | region across Crossroads, Underworld, Surface & Chaos; runs, equipped Nocturnal Arm, Arcana grasp, Oath of the Unseen Fear, Kudos (7 sequential public stages; all 7 official languages) |
| — | Stardew Valley (`413150`) | season/day, gold (2 consecutive days; SaveGameInfo metadata) |
| — | Dead Cells (`588650`) | runs, lifetime cells earned, lifetime gold earned (7 consecutive `user_0.dat` stages) |
| <img src="site/media/2322010/cover.jpg" width="40" alt=""> | God of War Ragnarök† | place, objective; hacksilver, play time, Nornir Chests, and Nine Realms favors (including journal Odin's Ravens) |
| — | Graveyard Keeper 2 | day, graveyard quality, church quality and town happiness (community reader by `@Guacam-Ole`) |
| <img src="site/media/367520/cover.jpg" width="40" alt=""> | Hollow Knight | place; completion, time, geo, masks, nail, spells, abilities, charms, grubs, dreamers |
| <img src="site/media/2420110/cover.jpg" width="40" alt=""> | Horizon Forbidden West | quest text as place/chapter; Aloy's level and play time |
| <img src="site/media/1092790/cover.jpg" width="40" alt=""> | Inscryption | deck, lives, teeth, highest damage |
| <img src="site/media/1426210/cover.jpg" width="40" alt=""> | It Takes Two | place, chapter; chapter group and unlocked minigames |
| <img src="site/media/532210/cover.jpg" width="40" alt=""> | Life is Strange 2 | place, chapter; episode, completed episodes, souvenirs, journal, brotherhood and morality |
| <img src="site/media/1874000/cover.jpg" width="40" alt=""> | Life is Strange: Double Exposure | place, chapter; episode and photos |
| <img src="site/media/424840/cover.jpg" width="40" alt=""> | Little Nightmares | place, chapter; nomes, statues and DLC items |
| <img src="site/media/860510/cover.jpg" width="40" alt=""> | Little Nightmares II | place, chapter and save time |
| <img src="site/media/2651280/cover.jpg" width="40" alt=""> | Marvel's Spider-Man 2 | place, chapter, objective; completion, level, story, photos, Prowler stashes and Spider-Bots |
| <img src="site/media/524220/cover.jpg" width="40" alt=""> | NieR:Automata | place, chapter; character, route, level, gold, quests, weapons and endings |
| <img src="site/media/1809540/cover.jpg" width="40" alt=""> | Nine Sols | place; time, level, deaths, seals, skills, jades and encyclopedia progress |
| <img src="site/media/2129530/cover.jpg" width="40" alt=""> | REANIMAL | place, chapter; chapter number, gameplay time, finds, masks and posters |
| <img src="site/media/541570/cover.jpg" width="40" alt=""> | Sally Face | episode, current objective; pocket inventory with icons and remaining episode achievements |
| <img src="site/media/2124490/cover.jpg" width="40" alt=""> | SILENT HILL 2 | place; live SVG ECG vital monitor & 2-tab Survival Dossier (drinks & syringes, arsenal & ammo, pocket items, Strange Photos, Glimpses of the Past, memos, maps and kills) |
| <img src="site/media/646570/cover.jpg" width="40" alt=""> | Slay the Spire | act/floor, character, ascension, wins, HP and gold |
| <img src="site/media/2531310/cover.jpg" width="40" alt=""> | The Last of Us Part II Remastered† | reader included; no local fixture was available for this golden run |
| <img src="site/media/391540/cover.jpg" width="40" alt=""> | UNDERTALE | area; LV, HP, G, time, kills, weapons and armor |
| — | Uncharted: Legacy of Thieves Collection | chapter; completion, treasures and play time |
| <img src="site/media/2172010/cover.jpg" width="40" alt=""> | Until Dawn | place, chapter; survivors, butterfly effects, clues and totems |

<img src="site/media/990080/cover.jpg" width="40" alt=""> **Hogwarts Legacy — PC only.** Its Oodle-compressed saves require the native `ooz` module, which is absent from Decky Python. It is excluded from Steam Deck support until a portable Oodle decoder is available.

† The golden test deliberately skips a reader when its research fixture is not present. These two readers ship, but this table does not claim fields that were unavailable to the current golden run.

Alice: Madness Returns is not registered: the available material did not prove a reader across the required stages. ENSLAVED, LEGO Harry Potter, and Bleach readers are also excluded from the public build.

<a id="languages"></a>

## Languages

The plugin interface is translated into English, Ukrainian, Russian, German, Spanish, Brazilian Portuguese, and Simplified Chinese (following Steam's language automatically). Reader output is more conservative: names must be demonstrated by the save or by localized game files. This means a field can remain in English when the installed game data does not contain a proven localized string. Uncharted is such a case: the archive marked `uke` contains English, so its Ukrainian reader output intentionally uses verified English chapter text.

All 37 public save readers have been audited across all 7 interface languages: EN, DE, ES, PT-BR and ZH-CN output is verified Cyrillic-free — no Cyrillic characters leak into non-Cyrillic language output from any reader.

<a id="install"></a>

## Install, update, and remove

**Steam Deck:** download `continue-deck-0.2.0.zip` and its matching `.sha256` from the [latest release](https://github.com/Alexsander720/continue/releases/latest) (or run the verified 1-command installer `bash deck/install_deck.sh` / `deck/Install-Continue.desktop` in Desktop Mode — verifies SHA-256, guards against zip-slip/symlinks, keeps an atomic rollback, and restarts Decky's `plugin_loader.service`). Do not unpack the ZIP manually when using Decky. Continue? is distributed directly via GitHub Releases rather than the Decky Store (the store does not accept LLM-assisted code; see [Decky Store notes](docs/decky-store-checklist.md)). Install the ZIP or its direct asset URL through **Decky → Settings → Developer → Install from URL/ZIP**. Keep the checksum next to the ZIP when distributing a release. Installation, recovery, updates and removal are covered in the [Steam Deck guide](docs/install-deck.md).

In Decky’s plugin list the name is **Continue** (Decky cannot load a plugin name containing `?`); inside the interface it is **Continue?**.

**Windows / Big Picture:** the package is released as `continue-pc-0.2.0.zip` (with `continue-pc-0.2.0.zip.sha256`) in the [latest release](https://github.com/Alexsander720/continue/releases/latest). Steam Deck uses a separate `continue-deck-0.2.0.zip`. Installation requires Steam with the local debugging port enabled (`127.0.0.1:8080`), which `setup.cmd` configures with your consent. See the [PC installation guide](docs/install-pc.md) and [quick install cheat sheet](docs/quick-install.md) for setup, status verification, updates, and removal, and the [FAQ](#faq) for honest alpha caveats.

<a id="sync"></a>

## PC ↔ Steam Deck Profile Sync

You can carry your **Resume Notes**, **Controls Reminders**, and per-game **Card Layouts** (hidden facts, chip order, custom manual counters) between Windows/Linux Big Picture and Steam Deck without any cloud account:

- **File sync in the UI (Quick Access on Deck / Settings on PC):** open **Profile sync** → **Export profile** to write a clean `continue-profile-YYYYMMDD-HHMMSS.json` file to Desktop or Downloads. Copy that file to the other device's Desktop/Downloads and click **Import latest** — Continue? previews exact note and card-layout counts before applying a SHA-256-pinned timestamp merge.
- **Opt-in local Wi-Fi LAN PIN sync (PC ↔ Deck):** click **Share over Wi-Fi** on one device to start a temporary single-use local endpoint (`continue-lan-v2`: 180 s TTL, 6-digit PIN, ephemeral 2048-bit DH + PBKDF2-HMAC-SHA256 + Encrypt-then-MAC with mutual authentication — neither the PIN nor plaintext notes are sent in the clear, private RFC1918/loopback IPv4 only, 5-attempt lockout, auto-shuts down after one transfer) with optional local UDP discovery. On the other device click **Scan LAN** (or enter `IP:port`) + PIN to preview and merge.
- **CLI (optional):** run `python pc/sync_profile.py export --out profile.json`, `python pc/sync_profile.py import profile.json --dry-run`, or `python pc/sync_profile.py lan-share` / `lan-discover` / `lan-receive <IP:port> --pin <6-digit>`.
- **Privacy:** exported profiles contain only your notes and card-layout preferences — never Steam IDs, save files, local paths, media caches, or credentials.

<a id="report"></a>

## Sending an alpha report

Open Continue?'s `…` menu and select **Collect a developer report**. The preview contains versions that are available, language and settings, the plugin log tail, installed-game reader outcomes with parse time, and background-cache state. It contains no save files or media. User names, profile paths, and Steam IDs are redacted. Review the preview, save the ZIP to Desktop or Downloads, and attach it to the matching [alpha issue template](.github/ISSUE_TEMPLATE/alpha_tester_report.md).

See the [full tester checklist](docs/alpha-testers.md) before reporting layout, reader, or media problems.

<a id="showcase"></a>

## Browser showcase

The website is a curated demonstration, not a Steam connection:

```text
python tools/preview.py
```

Open <http://127.0.0.1:8811/>. No Steam account or installed game is needed. The interactive examples are fixed snapshots; the supported-reader catalog contains 37 public-alpha games.

<a id="evidence"></a>

## How it gets the facts

The reading flow is: **copy a save → parse known fields → resolve names from your own game files → display only verified facts**. It reads saved state; it does not describe events that have not been saved.

```mermaid
flowchart LR
    S["Copied save"] --> R["Game-specific reader"]
    G["User's game files"] --> N["Native name tables"]
    R --> V["Evidence checks"]
    N --> V
    V --> C["Verified fields on the game page"]
    V --> U["Unproven fields stay hidden"]
```

- **Meaning before numbers.** Compare several stages of the same playthrough and check what the field actually means. A mechanical gate alone cannot prove that an offset is “collectibles”.
- **Names from the game.** No chapter names recalled from memory or silently translated by an AI. If a verified translation is unavailable, preserve the source language and label it.
- **Totals from native data.** “12 / 40” needs evidence for both values. A wiki total or unlocked chapter number is not a substitute for the current saved chapter.
- **Read-only and local.** Parse copies; do not write into saves, game folders or game processes. The browser demo uses bundled snapshots and never reads a visitor's saves.

The public alpha includes game-specific Python readers and selected runtime name tables. Contributions follow [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md); unsupported fields stay hidden.

<a id="battery"></a>

## Battery and performance

Preliminary measurements on the author's **Steam Deck OLED, 6 October 2026**: whole-device battery draw, 45-second average, brightness 13%, Wi-Fi enabled.

| Screen | Power |
|---|---:|
| Game page, still background | 4.93 W |
| Game page, 1080p loop + music | 6.46 W |
| Steam home, without our video | 7.69 W |
| Steam home, loop + music | 8.07 W |

In this setup the animated game page added about **1.5 W**. This is a short measurement of a particular interface state, **not a gaming battery-life benchmark**. Background-only battery-life estimates on the website assume a 50 Wh battery; actual play time depends on the game and settings.

The released presets are **Light, Balanced and Maximum**. Light is the default: it suppresses Home video and uses a still image on battery. Light and Balanced cap video at 720p; Maximum caps it at 1080p. The cache budget is separate: 1, 2, 4 or 8 GB. These controls are described in the [Steam Deck guide](docs/install-deck.md); the older measurements above are not an alpha battery-life guarantee.

<a id="development"></a>

## Development checks

The public export has no runtime dependency beyond what is already packaged. Useful local checks are:

```text
python tools/check_links.py
node --check site/app.js
node --check site/data.js
python tools/preview.py
```

Reader changes are reviewed through deterministic JSON golden snapshots. Updating them requires the explicit `--update` command; an ordinary test run never rewrites baselines.

<a id="roadmap"></a>

## What is next

Next comes acceptance on clean Deck LCD and OLED devices, as well as broader Windows acceptance across clean Windows 10 setups, ARM64 hardware, and diverse antivirus configurations.

The [roadmap](docs/ROADMAP.md) lists the remaining checks, [docs/SECURITY.md](docs/SECURITY.md) documents the read-only save sandbox and update verification model, [docs/decky-store-checklist.md](docs/decky-store-checklist.md) covers Decky Store policy status and technical compliance, and the [changelog](CHANGELOG.md) records released changes. Dates and compatibility are not promised.

<a id="contributors"></a>

## Hall of Contributors

Continue? is built in the open. Thanks to everyone who has contributed code, save research, and bug fixes:

- **[@Guacam-Ole](https://github.com/Guacam-Ole)** — first community game reader (**Graveyard Keeper 2**), Decky 3.3.1 / Python 3.14 `xml.etree` compatibility fix, desktop Linux Steam home resolution, `bubblewrap` read-only save-reader sandbox, and hero-sized game-page overlay sizing.

Want to add a game or drop saves? Start in [GitHub Discussions](https://github.com/Alexsander720/continue/discussions) or read the [15-minute Add a Game guide](docs/add-a-game.md).

<a id="faq"></a>

## Questions

<details>
<summary><b>Can I install Continue? now?</b></summary>

Yes. For Steam Deck: download `continue-deck-0.2.0.zip` from the [latest release](https://github.com/Alexsander720/continue/releases/latest) and follow the [Deck guide](docs/install-deck.md). For Windows / Big Picture: download `continue-pc-0.2.0.zip` from the same [latest release](https://github.com/Alexsander720/continue/releases/latest) and follow the [PC guide](docs/install-pc.md) or [quick install cheat sheet](docs/quick-install.md). Honest alpha notes: the PC build is verified on Windows 11 on the author's machine and in automated tests, while clean Windows 10, ARM64, and diverse antivirus suites are still untested. If Python 3.10+ is missing, `setup.cmd` downloads the official embeddable Python into your user profile; it also enables Steam's local debugging port with your consent, Windows SmartScreen may warn about unsigned scripts, and YouTube may occasionally rate-limit home IPs.

</details>

<details>
<summary><b>Does it support every game?</b></summary>

Saved chapters and facts require a game-specific reader and evidence. See the [reader table](#games), including the missing-fixture notes and the PC-only Oodle limitation. A library entry alone does not provide save support.

</details>

<details>
<summary><b>Are the browser demo numbers and README screenshots live?</b></summary>

No. The 20 interactive examples on the site and the README interface previews are curated snapshots using the official Steam Deck OLED frame. The browser showcase does not connect to Steam or read your saves; the installed plugin reads your real local saves offline.

</details>

<details>
<summary><b>Does AI guess my progress?</b></summary>

Displayed facts come from save and game-file evidence. An AI coding agent can help research a reader, but a plausible answer is not proof.

</details>

<details>
<summary><b>Why is there no music button in my clone?</b></summary>

Theme audio is excluded from Git. The browser demo hides the control when no local theme file is available. In the plugin, theme-music and YouTube downloads require separate explicit consent.

</details>

<details>
<summary><b>Will it work after every Steam update?</b></summary>

The plugin depends on Steam’s interface, so client updates need compatibility checks. The alpha does not guarantee support for every client version. Use the [tester checklist](docs/alpha-testers.md) when reporting problems.

</details>

<details>
<summary><b>How can I help?</b></summary>

Drop 2 to 4 saves from one playthrough in [GitHub Discussions](https://github.com/Alexsander720/continue/discussions), write a new game reader with [docs/add-a-game.md](docs/add-a-game.md), report alpha bugs, or improve translations. Read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting a pull request.

</details>

<a id="support"></a>

## Support

Continue? is free and always will be. If it made you want to play again, you can help keep it going —
every donation goes into development and the AI subscription that helps build it.

<table align="center"><tr>
<td align="center"><img src="site/img/qr-mono.png" width="132" alt="QR: monobank jar"><br><b>monobank jar</b></td>
<td align="center"><img src="site/img/qr-trc20.png" width="132" alt="QR: USDT TRC20"><br><b>USDT · TRC20</b></td>
<td align="center"><img src="site/img/qr-bep20.png" width="132" alt="QR: USDT BEP20"><br><b>USDT · BEP20</b></td>
</tr></table>

- **monobank jar** — <https://send.monobank.ua/jar/3zsHTXdRbt> · jar card `4874 1000 3320 3608`
- **PayPal** — [unchanged payment details on the project site](https://alexsander720.github.io/continue/#support)
- **USDT · TRC20** (Tron) — `TKhmtVEnuU5w73YMPT8adh7t3VZKJUUxmC`
- **USDT · BEP20** (BNB Smart Chain) — `0xDC0c682922bF3194693774743fBB3fd20E7754c3`

<a id="license"></a>

## License and credits

Code is **GNU GPL v3** with the existing section 7 terms in [NOTICE.md](NOTICE.md): retain author attribution, identify modifications, and use a different name/logo for a distributed fork. See [LICENSE](LICENSE).

Game names, logos, artwork and footage retain their owners' rights; the code license does not license those media. Game icons and character portraits identify games for informational, non-commercial purposes (removal requests can be submitted via the issue tracker). YouTube trailers and theme music are fetched only with your consent, locally on your device; the project ships no third-party audio or video. The showcase uses the official Valve Steam Deck OLED rendering as a device frame. [Asset sources](site/img/ASSET_SOURCES.md) · [Demo sources](site/DEMO_SOURCES.md). Continue? is independent and is not affiliated with Valve.

**Continue? by Doctor_Nerd — https://github.com/Alexsander720/continue**

<div align="center"><sub>Made in Ukraine by Doctor_Nerd · <a href="https://github.com/Alexsander720">@Alexsander720</a></sub></div>

## Optional TEKKEN 8 ranked card

Steam Deck and PC Big Picture support an opt-in Wavu Wank card with recorded rank,
Tekken Power, main character, Glicko-2 rating and recent ranked winrate. It is off
by default. Enter your own Tekken ID from your in-game player profile and enable
the integration in settings. Only the public Wavu host is queried; results are
cached for 30 minutes. [Setup and privacy details](docs/tekken-wavu.md).
