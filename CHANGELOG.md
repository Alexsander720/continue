# Changelog

All notable public changes are recorded here. Continue? follows semantic versioning once the public alpha starts.

## 0.3.0 — not published yet

- **Works on the Steam client that switched to Vite on 16 December 2026** (Windows) and prepared for Decky Loader 4 (Steam Deck). The new client has no module registry and renamed its interface classes, so 0.1.7 does not appear in it at all.
- Fix PC Settings and the Quick Access panel failing to open on the new client because of the startup-movie switch; the launch notice and the in-game brightness layer have fallbacks as well.
- **Background scene packs** ([guide](docs/scene-packs.md)): import a `continue-scene-*.zip` from Downloads, pin a scene or let the pack follow the device clock. Choose scenes on the Deck, in Big Picture (button or F8) and on the desktop banner, where each scene keeps its own framing. No footage ships with Continue?.
- Choose which card fields appear, separately for each game, on the desktop banner and in Big Picture; adjust the vertical framing of a desktop background.
- PC repair keeps the previous version until the new service answers and restores it if it does not. A background video that starts while a game runs stops at once. Replies to a page that Steam has already replaced are dropped.
- Steam Deck: Decky Loader 4 keeps putting Steam's original drawing functions back, which silently removed Continue?'s home filter, library tabs, page buttons, controller percentage and shortcut de-duplication a few seconds after start. They now stay in place, without the repeated checks they used before, and stop completely when the plugin is unloaded.
- Steam Deck: load even when Decky cannot find Steam's title class (December's Steam with Decky Loader 3.2.9), and show ProtonDB marks on library tiles on the new client.
- The still background is the game's clean library art in double resolution. Until now it was the small store header with the title painted in, stretched over the page for every game without a downloaded video. Artwork you set yourself in Steam (SteamGridDB) stays in the automatic mode.
- Steam Deck settings: buttons no longer run off the edge of the Quick Access panel ("Down", "Enable automatic music", "Reset card fields" and others). Settings are grouped under titles, per-game card fields are folded away, the order arrows sit beside each toggle, and the result of an action appears next to its button.
- While Steam shows its launch screen the card steps aside instead of drawing a second logo and text under it. Steam's large text title no longer shows through on games without a logo, and a game that is not installed no longer asks you to open it and save.
- The tester report names the installed Steam client version again.
- **Tidy game page works on the new client again.** Steam stopped exposing the names of its page sections, so Continue? now recovers them from the installed client's own files. If a future Steam update moves something, the switch says so and Steam's own page stays as it is.
- **The card leads with where you stopped.** The place or mission from the save is the title, the chapter and the current objective follow, facts from the save come next, and Steam's achievement count stands after them. The desktop page shows that count only for games without facts of their own. A save that names a chapter but no place now puts the chapter in the title (Marvel's Spider-Man 2, Life is Strange: Double Exposure, NieR:Automata, UNCHARTED), and a dash that belongs to a mission's own name no longer cuts the title in half.
- Life is Strange 2 names a chapter only when the save identifies exactly one; it used to pick one of the episode's chapters when it could not tell.
- Desktop Steam: the banner, the Tidy page and the drive filter stay on the library page while a game runs. Steam lists its in-game overlay window first at that moment, and they attached to it instead.
- Pictures of the latest achievements load on the new client, which now serves them from its own local address.
- **Fran Bow is the 38th built-in reader**: the chapter and its title, and what Fran put into her purse last, with the game's own texts in English, Russian, German, Spanish and Brazilian Portuguese.
- **The picture from the save itself.** Fran Bow and Cyberpunk 2077 store a screenshot of the spot next to every save, and the card now shows it on the Deck, in Big Picture and on the desktop page, where it can be switched off like any other card field. It is copied into the media folder only when it was written together with the save.
- **Copies from Epic, GOG, Heroic and Lutris read their own save.** On the Deck and Linux a game added to Steam by hand runs in a Proton prefix of its own, while Continue? only looked into the one of the Steam version, so the card stayed empty. It now follows the shortcut, its launch options and the settings of Heroic and Lutris, and never mixes the copy up with a Steam version of the same game. Celeste, Dead Cells, Inscryption and Slay the Spire, which save next to the game, are found in the copy's own folder on Windows too ([details](docs/non-steam-and-trophies.md)).
- Bazzite and other systems where `/home` is a link: saves, added games and community definitions are found, and so are Steam libraries reached through a link, such as a microSD card. An unplugged library no longer hides the ones listed after it.
- **A shared Deck or PC keeps players apart.** Hours, achievements, screenshots, recordings, button layouts, saves and the "last time" line now belong to the Steam account that is signed in. December's Steam no longer marks that account the way Continue? used to look for it, and screenshots, achievements and saves were taken from whoever played last. A save request archive and backgrounds made from your recordings leave the other accounts out too.
- The "last time" line compares places only within one playthrough. Another slot, a new game or an older save brought back by Steam Cloud no longer reads as a journey from one place to the other.
- The achievement count appears once at least one achievement is unlocked, not as "0 / 43 · 0%".
- **Games added by the community.** A game with a readable save needs only one JSON definition, and [anyone can share one](community_readers/README.md). Switch the setting on (Quick Access, or Library in PC Settings; off by default) and Continue? downloads the shared list from its GitHub page, checks it once a week and names the author of each card. New games arrive without a plugin update. The request carries nothing about you; definitions are data and never run code. A definition can now also count entries ("9 of the chapters finished"), take the last entry of a list and read keys that contain dots.
- Games whose reader is not part of the public package (LEGO Harry Potter, ENSLAVED, BLEACH) get the universal card and accept a community reader, instead of claiming that no save was found.
- Hollow Knight: the Masks icon is a plain cracked mask instead of a horned skull.
- **Ready for DeckyHub and verifiable downloads.** The Deck package declares its repository, so stores that match installed plugins by repository recognise it. Release ZIPs carry a GitHub build attestation next to their SHA-256 files: `gh attestation verify <file>.zip --repo Alexsander720/continue`.
- The Windows package now includes the read-only `pc/diagnose.ps1` that setup, status and update messages point to.
- Steam Deck: fix the plugin failing to load on Decky Loader 3.2.9, whose embedded Python has no `html.parser`, `http.server` or `xml` modules (0.1.7 is affected); a test now keeps the backend inside what Decky ships.
- Deck and PC media: a failed download (offline, timeout) is retried within minutes instead of a week, while games with no trailer keep a long pause; turning automatic music off no longer stops Steam backgrounds; lowering the cache limit frees space right away; preparation no longer rescans the cache for every chunk; the screenshot preview sends Steam's small thumbnail instead of the full image on every card refresh.
- Fix Deck note replies crossing game pages, independent HLTB loading, replacement video playback and Home charger detection. QAM uses an honest partial save summary without scanning every reader; trophy polling backs off while idle, cache clearing reports its result, Wi-Fi sharing refreshes expiry, and a game with an installed community reader but no save yet waits for the save instead of reading as unsupported.
- Fix Windows setup readiness checks, release the lifecycle lock before restart prompts, and repair an owned damaged Python runtime with rollback.
- Bypass proxies for local Steam/service requests, retry partial UI injections, and use one cheap version check per idle tick. Status now distinguishes service health from UI injection.
- Show the last PC update result after reconnect, including rollback/failure guidance in seven languages; document the explicit Install update step.
- Remove receipted update backups/helpers on uninstall, preserve unknown folders and uncertain Steam flags, and allow removal after Steam is moved or removed. Isolate RPC replies across recreated Steam contexts.
- Add an opt-in desktop Tidy game page: full-row achievements, collapsible news/community/DLC/review pills and compact trading cards, with all text in seven languages and native restoration when disabled.
- Tidy game page: two-column layout with a wider right column, an activity toolbar with All events / Only mine / Friends and a news counter, a note when every loaded event is hidden, a community bar under the feed, pills in the page-links row, and hidden controller and empty notes cards. Fix trading cards collapsing to nothing.
- Show resume locations, visible card facts and honest empty states below the native logo in regular desktop Steam library game pages, with an accent colour sampled from the cover art, a readable fallback for dark logos, and the latest achievement left to Steam's own panel.
- Play existing muted card video behind the desktop hero, with still artwork for Light mode, battery power or disabled live backgrounds and playback paused outside the visible focused hero.
- Add HLTB estimates and installed disk size (click opens the game folder) to the desktop play bar; label the native Play action Continue only when a real resume block is available.
- Add separate desktop page and desktop video settings, enabled by default, with all new interface text in seven languages.
- Add an All / C: / E: drive filter to the desktop library shelf header and sidebar, including non-Steam shortcuts and emulator games resolved to the drive that holds the game; hidden with a single drive, separate setting, choice remembered.
- Harden the desktop page and drive filter: stale responses after quick navigation are dropped, an unplugged drive falls back to All, launch options with `%VARIABLES%`, network paths or several paths resolve correctly, and logos from hosts without image sharing still show.
- Fix Continue? staying off until Steam restarts when the PC service was stopped and started again with the same version.
- Desktop page: no more script errors while the desktop window closes (switching to Big Picture).
- Desktop page: no card refreshes or page passes while Steam is minimized or in the background during a game; SILENT HILL 2's condition line follows the Save facts switch; the drive pills appear even when Steam publishes its library filter late.
- Fix Big Picture game pages failing with Steam's "Something went wrong" for the 26 games whose theme has only an accent colour (TEKKEN 8, Crash Bandicoot N. Sane Trilogy, Dispatch, Ghost of Tsushima, SILENT HILL f and others); the error stayed on every page until Refresh. A failure inside the Continue? panel can no longer take down Steam's game page on the Deck or the PC.
- SILENT HILL 2: the ECG pill is labelled Survival Dossier, the panel it opens, instead of repeating Condition next to the health row.
- SILENT HILL 2 and Sally Face card labels (Condition, Arsenal, In pocket, Strange Photos, Episode, achievements left this episode and others) now follow all seven interface languages instead of falling back to English outside Russian.
- Sally Face: Steam's achievement count is no longer repeated by a second save-based Achievements chip, in Big Picture, on the Deck and on the desktop page.
- Harden the hooks into Steam's own interface on the Deck and the PC: if a Steam update changes what our library, home or game-page patches expect, Steam's element renders as usual and the failure is logged once, instead of breaking Steam's screen.

## 0.2.0 — 2026-12-07 (not published separately, included in 0.3.0)

Major Steam Deck and Windows Big Picture release (`continue-deck-0.2.0.zip` and `continue-pc-0.2.0.zip`, each with SHA-256 checksums).

### Added

- **Adaptive Auto-Theming & Rich Universal Iconic Cards for EVERY Game** (`plugin/py_modules/game_visuals.py`, `plugin/main.py`, `plugin/dist/index.js`, `pc/bp_public_settings.js`, `tests/pc/test_game_rails.py`): every Steam / Non-Steam game without a bespoke `game_styles.json` entry now automatically receives a curated dark-cinema editorial theme (10 genre-matched & deterministic palettes all verified WCAG ≥ 5.0:1 on `#0b1016`, tinted atmospheric vignette scrim, glowing hairline editorial accent rail with diamond cap, matched Play button, plus live offscreen-canvas dominant hero-art accent refinement with graceful CORS fallback and strict SFW suppression); games without a built-in save reader automatically surface a factual Steam Store genre/year editorial kicker and promote real offline Steam metrics (**Achievements**, **Last Achievement**, **Next Achievement** with progress, and **Recording** marker) into iconic `.gh-fact` tiles in `.gh-factbar`.
- **Expanded Declarative Community JSON Reader Formats & Non-Blocking Reads** (`plugin/py_modules/community_readers.py`, `plugin/py_modules/ddsaves/_engines.py`): added declarative `gvas`, `sqlite` (`PRAGMA trusted_schema=OFF; query_only=ON`, WAL-safe with deadline), and `msgpack` formats alongside bounded `gzip`/`zlib` decompression, UTF-16/ISO-8859-1 XML elements & `@attr` attributes, `slot_pattern` & `account_dir_wildcard`, and Windows `FILE_SHARE_DELETE` (`0x7`) non-blocking reads with `(st_dev, st_ino)` checks.
- **GitHub Release Workflow & First-Run Onboarding Polish** (`.github/workflows/release.yml`, `tools/build_pc_zip.py`, `pc/bp_public_settings.js`, `README*.md`, `docs/quick-install*.md`, `docs/install-pc*.md`, `docs/install-deck*.md`, `docs/pc-first-start*.md`, `docs/install-linux.md`, `docs/community-readers.md`): fixed `.github/workflows/release.yml` to attach BOTH `continue-deck-<ver>.zip` and `continue-pc-<ver>.zip` (+ `.sha256` checksums) on release drafts; forwarded `%*` in `Continue/setup.cmd`; proofread all EN/RU/UK guides and UI strings; and added a 7-language Universal Adaptive Card quick-launch row to the PC Settings "Start here" screen.
- **Live HLTB Story Pace** (`plugin/dist/index.js`): upgrades the HowLongToBeat playbar into live Story Pace (`~11.4 / 18 h (63%)`) when playtime is known.
- **Opt-in PS5-Style Seamless Launch Curtain for Windows Big Picture** (`pc/launch_curtain.py`, `POST /api/launch_curtain` CSRF/SFW-guarded route, `test_launch_curtain` RPC, `patchLaunchCurtain()` in `pc/bp_suffix.js`, Settings toggle + safe *Test transition* button in `pc/bp_public_settings.js`, `tests/pc/test_launch_curtain.py`): pure-stdlib Win32 layered click-through non-focus-stealing curtain (`OFF` by default) that captures the live game-card background frame on Play, bridges Steam's launch gap without flashing the desktop, and smoothly crossfades (`alpha 255 → 0`) into any launching game window.
- **Non-Steam PC store auto-matching, in-app linker & emulator save readers** (`plugin/py_modules/non_steam_resolver.py`, `plugin/py_modules/emulator_saves.py`, `NonSteamAndCommunityControls` in `plugin/dist/index.js` & `pc/bp_public_settings.js`, `docs/non-steam-and-trophies.md`, `tests/test_non_steam_and_emulators.py`): read-only `shortcuts.vdf` parser automatically maps Non-Steam Epic/GOG/Heroic/Lutris shortcuts to all 37 built-in save readers, detects RPCS3/shadPS4/PPSSPP/PCSX2/Dolphin/RetroArch shortcuts plus a universal `"custom"` emulator save-folder slot (`DATA/custom_emu_roots.json` / `CONTINUE_EMU_CUSTOM_DIR` / `get_custom_emu_roots` & `set_custom_emu_roots` RPCs with alphanumeric & 16-hex TitleID support), parses Sony `PARAM.SFO` binary save metadata (`TITLE`, `SUB_TITLE`, `DETAIL`, slot count, mtime), and adds a 7-language in-app **Non-Steam & Emulator Linker** + **1-click Community JSON Reader Importer** right inside Steam Deck QAM and PC Big Picture Settings with zero path/SteamID exposure.
- **Universal Local Trophies / Achievements, Live In-Game Trophy Alerts, Pack CLI & 7-Language Gamepad Modal** (`plugin/py_modules/local_trophies.py`, `plugin/py_modules/trophy_watcher.py`, `pc/trophy_toast_win.py`, `tools/create_trophy_pack.py`, `get_trophies` / `poll_trophy_toasts` / `test_trophy_toast` / `set_ra_credentials` RPCs, `TrophyPill`, `TrophyModal` & `TrophySettingsControls` in `plugin/dist/index.js` & `pc/bp_public_settings.js`, `tests/test_local_trophies.py`, `tests/test_live_trophy_toasts.py`, `tests/test_create_trophy_pack.py`): native RPCS3 (`TROP_XX.SFM`/`TROPCONF.SFM` + binary `TROPUSR.DAT` + `TROP*.PNG`), shadPS4 (`TROP.XML` + `Icons/TROP*.PNG`), declarative local trophy packs (`DATA/trophies/<appid>.json` + live `<appid>.log` + `create_trophy_pack.py` init/validate/unlock CLI), opt-in RetroAchievements (OFF by default, local `ra_secret.json`, redirects blocked, 15-min cache & backoff), real per-trophy live diff engine emitting native Steam Deck Gamescope toasts (`DFL.toaster.toast` + SVG trophy-cup dark-glass fallback), pure-stdlib Windows click-through topmost non-focus-stealing Win32 overlay toasts with GDI metallic trophy cup, grade badges & slide-in animation (`pc/trophy_toast_win.py`), optional unlock sound using Steam's own `deck_ui_achievement_toast.wav`, 7-language Settings controls with Test Alert button, and a full gamepad-navigable Trophy Modal with Platinum/Gold/Silver/Bronze breakdown, Earned/Locked tabs, and hidden-trophy spoiler toggle.
- **Upgraded `site/` v0.2.0 interactive showcase:** added live clickable **Trophy Unlock Toast** simulator (`#v020TrophyBtn`), **Non-Steam & Emulators** tile, and **Encrypted Wi-Fi LAN v2 & Smart Return Memory** tile in EN/UK/RU, verified in headless Chromium across mobile, tablet, desktop, and 4K.
- **Wi-Fi LAN UDP auto-discovery, encrypted mutually-authenticated sync (`continue-lan-v2`) & 1-click Card Layout presets** (`lan_share_discover` RPC with strict UDP `peer_ip` anti-spoofing, `pc/sync_profile.py lan-discover`, ephemeral 2048-bit DH + PBKDF2-HMAC-SHA256 + Encrypt-then-MAC + mutual server proof + total request deadline against drip-feed DoS, `apply_card_layout_preset` RPC with *Compact* / *Story focus* / *Completionist* presets in `CardLayoutEditor`).
- **Save-Field Inspector CLI & 1-click Community JSON Reader importer** (`tools/inspect_save.py`, `community_readers.import_reader_spec` / `import_reader_from_downloads`, `import_community_reader` RPC): diffs two saves across JSON/INI/XML/SQLite/GVAS and generates schema-valid 7-language Community JSON readers ready for `tools/validate_community_reader.py`.
- **Smart Return Memory on Universal Card** (`plugin/py_modules/session_delta.py`, `steam_local_facts.py`, `tests/test_smart_return_memory.py`): local 7-language **Session Delta** recap (`Last session: +1 h 25 min · +2 ach. · Area A → Area B`), offline **Steam Input `.vdf` Controls Cheat Sheet** fallback (`A: Jump · LB: Parry`) when no manual Controls Reminder is set, and **Next Unhidden Locked Achievement** with live local stat progress (`14/20`) from `UserGameStatsSchema_*.bin`.
- **13 new built-in save readers** (bringing the public catalog to **37** built-in readers): **DEATH STRANDING DIRECTOR'S CUT** (`1850570`, plaintext 24-byte ASCII size header + URL-encoded `[Slot]` INI across 6 chronological stages, 0 payload decryption / 0 SteamID exposure), **SILENT HILL f** (`2947440`), **Crash Bandicoot™ N. Sane Trilogy** (`731490`), **Dispatch** (`2592160`), **Balatro** (`2379780`), **Ghost of Tsushima DIRECTOR'S CUT** (`2215430`), **Hades II** (`1145350`), **Hades** (`1145360`), **Cyberpunk 2077** (`1091500`), **Cult of the Lamb** (`1313140`), **Stardew Valley** (`413150`), **Dead Cells** (`588650`), and **Celeste** (`504230`).
- **1-command verified Steam Deck installer/updater** (`deck/install_deck.sh`, `deck/Install-Continue.desktop`, `tests/test_deck_installer.py`, updated EN/RU/UK Deck guides): HTTPS-only GitHub Releases allowlist with strict redirect enforcement, mandatory SHA-256 verification, zip-slip/symlink/reparse guards, `RELEASE.json` ownership check, atomic backup & rollback preserving `~/homebrew/data/Continue` and saves, and automatic Decky `systemctl --user` / system `plugin_loader.service` restart (verified end-to-end on real SteamOS Decky Loader v3.2.9).
- **Opt-in PIN-authenticated local Wi-Fi LAN profile sync** (`plugin/py_modules/lan_sync.py`, 4 RPCs in `plugin/main.py` & `pc/gamehub_bp.py`, 7-language UI in `ProfileSyncControls`, CLI `pc/sync_profile.py lan-share` / `lan-receive`, `tests/test_lan_sync.py`): strictly private/loopback/link-local IPv4 (no DNS/SSRF, OS proxy bypassed), 6-digit PIN + HMAC-SHA256 single-use nonce challenge-response (PIN never transmitted over wire), 5-attempt lockout, 180 s TTL, single-use auto-shutdown, server+client `expected_sha256` TOCTOU protection, and cross-site `Origin`/`Sec-Fetch-Site` 403 blocking (verified live over Wi-Fi between Steam Deck and Windows PC).
- **6 starter 7-language Community JSON Reader templates & validator CLI** (`examples/community_readers/`, `tools/validate_community_reader.py`, updated `docs/community-readers.md`, 42-case test coverage in `tests/test_community_readers.py`): copy-pasteable starter templates covering all 4 declarative formats (`json`, `ini`, `xml`, `regex`) across `documents`, `remote`, `localappdata`, `appdata`, `saved_games`, and `linux_data`.
- **Universal Card** for any Steam game (editable Resume Notes, Controls Reminder, local screenshot preview with **Steam Game Recording clip thumbnail fallback** and **offline Game Recording timeline markers**, and **offline Steam Binary VDF achievement count + localized latest unlocked achievement** from `appcache/stats/UserGameStats*.bin` — giving milestone context even offline or on encrypted-save games), **per-game Card Layout Customizer**, **Community JSON readers**, **opt-in TEKKEN 8 (Wavu)** live stats, and **SILENT HILL 2** live ECG & Survival Dossier.
- **Portable PC ↔ Steam Deck profile sync** (`plugin/py_modules/profile_sync.py`, `pc/sync_profile.py`, Quick Access & PC Big Picture Settings UI, RPC `export_profile` / `import_profile` / `export_profile_file` / `import_latest_profile`): one-click export to Desktop/Downloads (prioritizing Windows Shell Known Folders such as `OneDrive\Desktop`) and preview-before-apply SHA-256-pinned timestamp-merge (`mode="merge"` / `"replace"`, `--dry-run`, >2000 exports NTFS-safe, live card/editor refresh via `sourceListeners`) of Resume Notes, Controls Reminders, and per-game Card Layouts across devices with atomic writes, OneDrive-safe symlink/junction guards, and zero SteamIDs/secrets/paths.
- Expanded source-backed official multi-language game string tables via `tools/refresh_reader_i18n.py`: **Nine Sols** (7/7), **SILENT HILL f** (`en/ru/de/es/pt-br/zh-cn` from unencrypted `SHf-Windows.pak`), **Life is Strange 2** (`de/es/pt-br/zh-cn`), **Life is Strange: Double Exposure** (`de/es/pt-br/zh-cn`), and **Alan Wake** (`de/es` from Remedy RMDP archives).
- Bespoke 256×256 pure-white silhouette icons across all newly graduated readers and upgraded icon sets for *Cult of the Lamb*, *Graveyard Keeper 2*, *Death Stranding*, and *Life is Strange: Double Exposure*.

### Changed & Fixed

- **No manual notes:** Continue? no longer offers to write a note or a controls reminder. Notes made in earlier versions are kept and can still be read, edited and removed.
- **Card layers stay in place when the background changes on PC (`pc/bp_suffix.js`):** switching between a still image and a video could cut the dark shade off in the middle of the screen, because the layers shifted by one.
- **Background packs can be updated and removed while they play (`plugin/py_modules/scene_packs.py`):** Windows keeps an open video locked for a few seconds, so Continue? now waits for the player and reports a busy pack instead of a damaged one.
- **Tidy game page says when it is unavailable (`pc/bp_public_settings.js`):** when a Steam build does not give up the names it needs, the switch is disabled with an explanation instead of silently doing nothing. A language change could switch the layout on anyway; it no longer can.
- **One media policy for both themes on PC (`plugin/py_modules/public_media_policy.py`):** the shared copy had fallen behind the PC one, so with the owner theme a failed trailer download could pause for a week and a lowered or 64 GB cache limit was not applied straight away. Both copies are identical again, and a test keeps them that way.
- **Game Card Meta Row, Active Steam Account & SD-Card Save Discovery (`plugin/dist/index.js`, `plugin/py_modules/steam_local_facts.py`, `plugin/py_modules/session_delta.py`, `plugin/py_modules/ddsaves/_common.py`, `plugin/py_modules/ddsaves/undertale.py`, `plugin/py_modules/reader_sandbox.py`):**
  - Prefer Steam's live active-account overview (`rt_last_time_played`, `rt_last_time_locally_played`, `minutes_playtime_forever`) on the game card, and select the active Steam account from `config/loginusers.vdf` (`MostRecent="1"`) with fallback to the greatest `LastPlayed` instead of returning the first account in `userdata/`.
  - Remove last-played, playtime and "Back after N days" labels from the card meta row: Steam's own bottom row already shows the launch date and playtime.
  - Show an honest localized `save_not_found` message when a supported game has Steam playtime > 0 instead of telling the player to create their first save (`no_save` stays for 0 playtime).
  - Expand multi-library / SD-card `compatdata` and native Linux save discovery (`config/libraryfolders.vdf`, all-libraries `proton_user` without truncating SD-card roots, and Undertale's `~/.config/UNDERTALE_linux_steamver` / `~/.config/UNDERTALE_linux`).
- **25×–64× faster Unreal Engine `GVAS` parsing & full-fleet reader speedups (`ddsaves/gvas.py`, `_common.py`, `_nrbf.py`, `nine_sols.py`, `ghost_of_tsushima.py`, `_sm2_dat1.py`):** C-speed bulk primitive array decoding and nested `only=` property skipping drop *Until Dawn* (`9.9 MB`) from `~1.5 s` to `~24 ms` and *SILENT HILL f* (`6.5 MB`) from `~1.3 s` to `~35 ms`; selective DAT1 system decoding in `_sm2_dat1.py` speeds up *Marvel's Spider-Man 2* by 2.2× (`48 → 22 ms`); eliminating a 64 MiB buffer allocation in `_common.read_bytes()`, adding `mtime/size`-validated `table()` caching, env-keyed 30 s discovery TTL caches in `steam_roots()`/`steam_libraries()`/`documents_dirs()`, single-pass ancestor checks in `ghost_of_tsushima.py` (`~1.9×`, `42 → 22 ms`), and optimizing `msgpack_unpack()`, `_nrbf`, and `nine_sols.count()` bring every single one of all 40 readers well under `65 ms` (*Slay the Spire* `96 → 14 ms`, *Hogwarts Legacy* `84 → 33 ms`, *SILENT HILL 2* `83 → <12 ms`, *Sally Face* `100 → 50–61 ms`, *Nine Sols* `116 → ~41–60 ms`).
- **Windows 11 OneDrive Files On-Demand compatibility & fail-closed path guards across the entire repository (`plugin/`, `pc/`, `games/`, `research/games/`):** replaced raw `st_file_attributes & 0x400` reparse rejections with Microsoft Name Surrogate bit (`0x20000000`) checks across `_common.py`, `_engines.py`, `profile_sync.py` (including candidate ranking & `ranked[:16]` fallback), all 12 new v0.2.0 save readers, all runtime/PC modules (`card_layout.py`, `community_readers.py`, `deck_media_runtime.py`, `loader_transaction.py`, `public_game_assets.py`, `save_request_bundle.py`, `steam_local_facts.py`, `pc/gamehub_bp.py`, `pc/public_customization.py`, `pc/public_media_runtime.py`, `pc/public_update.py`), and all offline contributor tools in `games/*` and `research/games/*`, so OneDrive cloud placeholders (`0x9000xxxx`) under `Documents`/`Desktop` work seamlessly while NTFS junctions (`0xA0000003`), symlinks (`0xA000000C`), WSL LX symlinks (`0xA000001D`), NUL-byte paths, and `PermissionError` ancestors fail closed (enforced by a repo-wide static guard test).
- **Smaller reproducible `ZIP_STORED` packages:** compacted 10 indented runtime JSON tables (−310 KiB, full `_source` provenance preserved) and pixel-exact lossless-optimized 176 game icons (−133 KiB per tree), trimming ~453 KiB from `continue-deck-*.zip` and ~589 KiB from `continue-pc-*.zip`.
- **`tools/new_game.py`:** aligned CLI flags (`--appid`, `--name`, `--root`) with `docs/add-a-game.md` while keeping positional AppID compatibility and updating the generated `tables.py` template to all 7 languages.
- **Zero-Bugs audit fixes (`Sh2DossierModal`, SSL/CSRF, 7-lang PC Big Picture, readers, RPCs, path sanitization, reproducible ZIPs, CI coverage, site UX):** fixed a React crash in *SILENT HILL 2* Survival Dossier (`t("playtime")` → `t("universal_playtime")`); fixed HTTPS certificate loading (`Plugin._ssl()`) when `certifi` or `/etc/ssl/certs/ca-certificates.crt` is absent (Windows embedded Python / Fedora / Bazzite); blocked cross-site browser POST CSRF (`Origin`/`Sec-Fetch-Site`), guarded startup `503` on PC `MediaHandler`, and guarded empty-arg `get_card`/`get_card_fields` RPC calls (`ValueError` instead of `IndexError`) plus `allow_nan=False` serialization across all `Backend.PUBLIC` routes; sanitized `OSError` messages across `plugin/main.py` (including `write_error`), `deck_saves.py`, `reader_sandbox_runner.py`, `standalone_media.py`, `public_media_policy.py`, `tester_report.py`, `pc/public_media_runtime.py`, `pc/public_customization.py`, `pc/public_update.py`, and all 36 `ddsaves/` readers so OS profile paths never leak in API/UI/card errors; removed the stale `UpdateRow` stub override in `pc/bp_suffix.js` so 1-click PC self-update (`apply_pc_update` + `pc_update_status`) runs end-to-end at full width in `PcSettings`; added `DFL.TextField` in `pc/bp_suffix.js` and wrapped `NoteEditor` `<textarea>` controls in `DFL.Focusable` with `.gpfocus` styling so all `PcSettings` text inputs are fully gamepad-navigable; implemented `DFL.Navigation.NavigateToExternalWeb` (`https://` only) in `pc/bp_prelude.js`, embedded `NoteEditor` (with dedicated 7-lang Add/Edit button labels and visible `.cps textarea:focus` ring) and `universal_steam_facts` toggle in `PcSettings`, added dedicated 7-lang `profile_changed` status handling and fixed UK grammar («Нотатка» / «Моя нотатка»), fixed `.continue-pc-control` `box-sizing: border-box` and dark `.cps textarea` / `input[type="password"]` styling, completed all 33 missing `pc_*` / `pc_continue` keys, 7-language `PC_PLAY_LABELS`, localized `ArtPicker`/`MusicPicker` errors, `media_tools_download` prompt, and mounted `__pcSettingsStyle`; hardened `_nrbf.py` (initialized `root=None`, strict 64-level container depth cap across cached chains, exact `(ext_deps, visited, height)` context-aware memoization preventing intersecting-cycle corruption and self-loop DAG bombs while supporting 200k+ node legal graphs), *Spider-Man 2* (`newest()`, `try/except`, full selective DAT1 primitive-array bounds, duplicate-key & nonzero DDL tail validation), *Hogwarts Legacy* (Oodle 16 MiB/64 MiB caps, sequential chunk cursor, SQLite dynamic-type guards), *Slay the Spire* & *Dispatch* scan `OSError` guards, `_common.read_bytes()`, `pc/self_update.py` (preserve `card_layout.json`), `pc/public_customization.py` (native Win32 `advapi32` DACL ~3 ms instead of PowerShell), `public_themes.py`/`public_visuals.py`, `pc/diagnose.ps1`, canonical LF text normalization in `tools/build_deck_zip.py` / `tools/build_pc_zip.py` for bit-identical Windows/Linux SHA-256 archives, auto-discovery of all root `tests/test_*.py` pytest suites in `tools/local_ci.py`, in-repo format/RPC/PermissionError fuzzer (`tests/test_zero_bugs_fuzz.py`), Node VM E2E bundle test (`tests/pc/test_pc_bundle_e2e.py`), and offline headless Chromium Playwright CI smoke test (`tests/test_site_playwright_smoke.py`); fixed `site/` default hidden `#musicBtn` (eliminating `404 theme.m4a` on clean public checkouts), RU preset tile clipping (`.viz-preset` on mobile/tablet), `contenteditable` arrow-key handling, clipboard `.catch()`, localized `c.facts` catalog search, and tablet `768×1024` / PC `universal_demo` layout overflow.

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
