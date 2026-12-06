# Continue? roadmap

The current release is **v0.2.0** (2026-12-07): `continue-deck-0.2.0.zip` and `continue-pc-0.2.0.zip`, each with a matching SHA-256 checksum. Release v0.2.0 ships **37 built-in save readers + Universal Save Radar, Zero-Code Auto-Reader & Read-Only Save Backup ZIP + 12-Session Playthrough Journal, Return-Gap & HLTB Story Pace + Opt-in PS5-Style Seamless Launch Curtain on Windows + Non-Steam PC stores & emulator saves + Live In-Game Trophy Alerts & Modal + Encrypted 2048-bit DH Wi-Fi LAN Profile Sync + opt-in TEKKEN 8 (Wavu) + Community JSON readers (with 6 starter 7-language templates & validator CLI) + per-game card field customization + SILENT HILL 2 Live SVG ECG & Survival Dossier + 1-command Steam Deck installer**. The thirteen new built-in readers are DEATH STRANDING DIRECTOR'S CUT (`1850570`), SILENT HILL f (`2947440`), Crash Bandicoot N. Sane Trilogy (`731490`), Dispatch (`2592160`), Balatro (`2379780`), Ghost of Tsushima DIRECTOR'S CUT (`2215430`), Cult of the Lamb (`1313140`), Celeste (`504230`), Cyberpunk 2077 (`1091500`), Hades (`1145360`), Hades II (`1145350`), Stardew Valley (`413150`) and Dead Cells (`588650`). See the [supported-game table](../README.md#games) for field coverage and platform limits; Hogwarts Legacy remains PC-only because its Oodle decoder is unavailable in Decky Python.

## Released in v0.2.0

- **Universal Save Radar, Zero-Code Auto-Reader & Read-Only Save Backup ZIP (`plugin/py_modules/save_radar.py`):** works for ANY Steam game via `remotecache.vdf` + `remote/`, surfaces *Last Saved* / *Unsaved Play* health, passively fingerprints open-format saves (JSON/INI/XML/SQLite/GVAS) to compile a 7-language Community JSON Reader in 1 click, and exports strictly read-only Save Backup ZIPs with zero SteamIDs/paths.
- **Universal Playthrough Journal, Return-Gap Context & Live HLTB Story Pace (`plugin/py_modules/session_delta.py`):** 12-session chronological journal modal, *"Back after N d / mo"* pill after 7+ days away, and live HLTB Story Pace (`~11.4 / 18 h (63%)`) on the Play bar.
- **Opt-in PS5-Style Seamless Launch Curtain on Windows (`pc/launch_curtain.py`):** pure-stdlib Win32 layered click-through crossfade from the live game-card frame straight into any launching game window (`OFF` by default).
- **13 new built-in save readers** (37 total), **Non-Steam PC stores & emulator saves** (`shortcuts.vdf`, `PARAM.SFO`, RPCS3/shadPS4/PPSSPP/PCSX2/Dolphin/RetroArch/Custom), **Live In-Game Trophy Alerts & Gamepad Modal**, **Encrypted 2048-bit DH Wi-Fi LAN Profile Sync**, **1-command verified Steam Deck installer**, **25×–64× GVAS speedup**, and **Windows 11 OneDrive Files On-Demand compatibility** across the entire codebase.

## Earlier in v0.1.7

- Seven interface languages following Steam: `en`, `ru`, `uk`, `de`, `es`, `pt-br`, `zh-cn`. Reader names still require evidence from localized game files and may fall back to proven English.
- Hogwarts Legacy location and tracked quest; Inscryption Kaycee's Mod region; Slay the Spire names in all seven languages.
- A hint when a supported game has no save, bounded backend concurrency, and UI/backend read deadlines.
- Fuzz hardening across all 24 readers: 49 edge cases fixed, bounded reads, linked-ancestor rejection, and invalid AppID handling.
- Read-only Windows diagnostics in `pc/diagnose.ps1`, with report identity/path redaction.
- Shared stdlib decoding helpers in `plugin/py_modules/ddsaves/_engines.py`.
- Live `bubblewrap` sandbox CI on Ubuntu 24.04, plus interface language parity and local-link checks. Linux readers use read-only sandbox mounts when bubblewrap and user namespaces are available; fallback is explicit.

Earlier releases already provide game-page cards, per-game backgrounds, separate consent for YouTube and theme music, Light/Balanced/Maximum presets, cache limits, Steam Home integration, a brightness bar, and sanitized tester-report previews. The [changelog](../CHANGELOG.md) records the release boundaries.

## Distribution

Continue? is distributed through direct [GitHub Releases](https://github.com/Alexsander720/continue/releases/latest) ZIP downloads. Deck installation uses Decky's developer URL/ZIP flow; the PC ZIP supplies the Windows installer. Update discovery requires release assets and checksums.

There is **no Decky Store submission**: the store's LLM-code policy excludes this project's development workflow. See the [store policy and technical checklist](decky-store-checklist.md). This does not change the project's technical/security checks.

## Next milestones

- **Community save-request bundler:** collect bounded, local save samples and anonymous metadata for [game requests](https://github.com/Alexsander720/continue/discussions/6). The [contribution guide](add-a-game.md) documents the CLI; no upload happens automatically. Validate discovery with more community layouts.
- **Linux Desktop Big Picture:** an experimental standalone user-service installer for systems without Decky, including Bazzite, ChimeraOS, Arch and Ubuntu Desktop. The [Linux guide](install-linux.md) describes setup and limits; live Steam/controller acceptance remains outstanding.
- **More seven-language reader tables:** expand source-backed names beyond the interface, without inventing translations absent from game files.
- Expand reader coverage only with ordered save stages, semantic checks and source-backed names. Make missing-save, sandbox fallback and media failures easier to diagnose.

## Reader candidates currently blocked

- **Fran Bow:** waiting for sequential saves from one playthrough to prove progression.
- **Alice: Madness Returns:** collected saves are from different authors/sources rather than ordered stages of one playthrough; the byte scan remains heuristic.
- **Black Myth: Wukong and Sifu:** the research handoff did not mark their evidence ready for implementation. They remain candidates, not promised readers.

Sally Face is released and is no longer blocked. ENSLAVED, LEGO Harry Potter and Bleach remain excluded from the public build.

## Acceptance still needed

- Linux Desktop: live Steam injection, controller focus/navigation, suspend/resume, native and Flatpak Steam layouts, and distribution-specific systemd sessions. Flatpak filesystem access may need manual configuration.
- Steam Deck: fresh install/update/rollback, controller behavior, SD-card saves, media fallback and consent withdrawal on current hardware/client versions.
- Windows: clean-device setup without Python, Windows 10/ARM64, varied antivirus suites, low disk and rollback. The documented live baseline is Windows 11 x64.
- External media sources and cache/battery behavior need ongoing real-device checks; automated tests do not guarantee every source or client version.

Released behavior and known limits live in the [README](../README.md), [Deck guide](install-deck.md), [PC guide](install-pc.md), and [changelog](../CHANGELOG.md).
