# Add a Game to Continue? (2-Minute Save Drop or 15-Minute Reader)

Is the save plain JSON, INI, XML, Unreal Engine GVAS, SQLite or MessagePack? One [JSON definition](community-readers.md) is enough, without Python code, and you can [share it with everyone](../community_readers/README.md). It is separate from the verified contribution workflow below, which covers encrypted, packed and custom formats.

Continue? only shows facts proven from real saves and real game files. You do not need to write code to get your favorite game added, and if you do code (or use a coding agent), a new reader takes about 15 minutes from scaffold to passing tests.

---

## Track A: Drop Your Saves (No Coding, ~2 Minutes)

If you want a game supported and do not want to write Python:

1. Open [GitHub Discussions](https://github.com/Alexsander720/continue/discussions).
2. Post the **game name**, **Steam AppID**, and **2 to 4 saves from one playthrough** taken at different moments (for example: before and after advancing a chapter, picking up collectibles, or changing a counter).
3. Add a short note or screenshot saying what the game showed on screen for each save (chapter title, day, collectibles, etc.).

One save alone is not enough to prove what a field means, because static numbers look identical to settings or unlocked-menu thresholds. Two or more ordered stages from the same run let someone verify every displayed field cleanly.

Never upload saves that contain passwords, tokens, or personal notes.

---

## Track B: Build a Reader in ~15 Minutes (Human or AI-Assisted)

### 1. Scaffold the Game Folder
From the repo root:

```bash
python tools/new_game.py <slug> --appid <STEAM_APPID> --name "<Exact Steam Title>"
```

This creates `games/<slug>/` with `reader.py`, `test_reader.py`, `stages.json`, `icons.json`, `tables.py`, `proof.md`, and `stages/.gitignore` (so your local saves stay out of Git).

### 2. Copy-Paste Prompt for Coding Agents (Claude Code, Codex, Cursor, Antigravity)
If you use an AI coding agent, place 2 to 4 ordered save copies inside `games/<slug>/stages/stage1_...`, `stage2_...`, etc., then hand the agent this prompt:

```text
Read AGENTS.md and CONTRIBUTING.md first.
Build a read-only, stdlib-only save reader for <Game Name> (Steam AppID <APPID>) in games/<slug>/.
My ordered local saves are in games/<slug>/stages/ (stage1 -> stage2 -> stage3, never commit them).
Prove every displayed field across the stages, document evidence in proof.md and stages.json,
keep unproven fields hidden in unproven[], and add portable synthetic unit tests in test_reader.py
(guarding local-stage tests with @unittest.skipUnless so CI passes without committed saves).
Verify with:
  python -I tools/run_game_tests.py <slug>
  python tools/gate/check_cards.py <slug>
  python tools/gate/check_cards.py --allow-missing-stages <slug>
  python tools/scan_private.py
```

### 3. Verify Before Opening a PR
Run all four checks locally:

```bash
python -I tools/run_game_tests.py <slug>
python tools/gate/check_cards.py <slug>
python tools/gate/check_cards.py --allow-missing-stages <slug>
python tools/scan_private.py
```

- Keep real saves out of Git (`stages/.gitignore` handles `stages/`).
- Guard tests that read local `stages/` with `@unittest.skipUnless(..., "local proof stages not checked in")` and add synthetic fixture tests so GitHub CI exercises your parser on every push.
- Keep `reader.py` stdlib-only and strictly read-only. On Linux/Deck, shipped readers execute inside a read-only `bubblewrap` sandbox (`plugin/py_modules/reader_sandbox.py`).

See `games/graveyard_keeper_2/` for a clean real-world community reader example by `@Guacam-Ole`.

---

## Collect a Save-Request Bundle

To request support without writing a reader, use the collector from a complete checkout or the `v0.3.0` PC package:

```bash
python pc/collect_save.py 123456 --dry-run
python pc/collect_save.py 123456 --out ~/Downloads
python pc/collect_save.py 123456 --save-dir /path/to/game-saves --out ~/Downloads
```

Replace `123456` with the game's Steam AppID. On Windows use `py` if needed and quote paths with spaces. `--out` must already exist; otherwise Desktop/Downloads is chosen. `--save-dir` replaces discovery and is also useful for native Linux saves.

Discovery checks Steam libraries' `userdata/<account>/<appid>/remote` and Proton `compatdata/<appid>/pfx/drive_c/users/steamuser/{AppData,Documents,Saved Games}`. On Windows it also checks game-name/AppID folders in Documents, Saved Games and AppData (including publisher subfolders). This is a heuristic: use an explicit directory if discovery misses your game or selects settings. Symlinks/junctions, caches, shaders and logs are skipped. Selection fails above **200 save files or 32 MiB**, rather than silently dropping stages; the final ZIP is also capped at 32 MiB.

The output is `continue-save-request-<appid>.zip`, containing `MANIFEST.json` (AppID, sanitized game name if installed, platform, anonymous relative paths, sizes and SHA-256 hashes), `saves/`, and sharing instructions. Original filenames are replaced with numbered paths so usernames, SteamIDs and home paths stay out of metadata. Save contents are copied unchanged and may contain personal data: review them before posting. No automatic upload occurs. `--dry-run` returns the same anonymous file listing without writing anything. An existing bundle is never overwritten; move/rename it or choose another output folder for each stage.

Post the reviewed bundle in [game requests, Discussion #6](https://github.com/Alexsander720/continue/discussions/6). Include **2–3 stages from one playthrough**, in order, with a short description of what changed. The backend also offers the explicit `collect_save_request_bundle(appid)` helper for local Desktop/Downloads export; it returns only a redacted summary.

## Engine Save Formats Cheat Sheet

All shipped readers live in `plugin/py_modules/ddsaves/` and share read-only helpers in `plugin/py_modules/ddsaves/_common.py` (`empty`, `fact`, `finish`, `newest`, `proton_user`, `deck_home`, `steam_userdata`, `read_bytes`, `zlib`, `msgpack`).

| Engine / Format | Typical Save Files | Shipped Reference Reader | Key Parsing Notes |
|---|---|---|---|
| **Unreal Engine (GVAS)** | `.sav` starting with `GVAS` | `plugin/py_modules/ddsaves/gvas.py`, `until_dawn.py`, `silent_hill_2.py`, `little_nightmares.py`, `expedition_33.py` | Reusable GVAS property reader in `gvas.py`; check for zlib/Oodle wrappers first (note: Oodle-only saves like `hogwarts_legacy.py` require native `ooz` and stay PC-only). |
| **Unity JSON / Sidecar + Binary** | `.json`, `.info` + `.dat`, `.sav` | `plugin/py_modules/ddsaves/graveyard_keeper_2.py`, `hollow_knight.py`, `nine_sols.py` | Check small JSON metadata sidecars first (often plain UTF-8 or AES-ECB/base64 JSON via `_common.aes_ecb_decrypt`). For large `.dat` files, bound reads (`MAX_SAVE_BYTES`) and check symlinks. |
| **Unity Adventure Creator (MS-NRBF)** | `.save` (`Binary<Base64>\|\|<Base64>`) + `.prefs` | `plugin/py_modules/ddsaves/_nrbf.py`, `sally_face.py` | Pure-Python MS-NRBF record reader in `_nrbf.py` — never run unsafe deserializers. |
| **GameMaker INI / Line Text** | `savedata.ini`, `file0`, `file9` | `plugin/py_modules/ddsaves/undertale.py` | Plain text/INI; never assume room IDs increase linearly with story progress without verifying against `data.win` or multi-stage saves. |
| **SQLite Databases** | `.db`, `.sqlite`, `.sav` with `SQLite format 3` | `plugin/py_modules/ddsaves/hogwarts_legacy.py` | Always open strictly read-only (`file:...?mode=ro&immutable=1`) so you never create `-wal`/`-shm` sidecars next to a user's save. |
| **Custom Binary / Zlib / MsgPack** | `.bin`, `.dat`, `.sav` | `plugin/py_modules/ddsaves/_common.py`, `uncharted_lot.py`, `god_of_war_ragnarok.py`, `slay_the_spire.py` | Check magic headers and entropy; `_common.py` includes bounded msgpack and `dotnet_b64_string` helpers. |

### Save Path Helpers on Steam Deck & Desktop Linux
- **Proton prefixes:** use `proton_user(APPID)` from `ddsaves._common` (scans every Steam library, including microSD cards).
- **Native Linux saves:** use `deck_home()` from `ddsaves._common` (handles `/home/deck`, `DECKY_USER_HOME`, and desktop Linux `SUDO_USER` cleanly) and declare `NATIVE_DIRS = (...)` on the module so `reader_sandbox.py` mounts the folder read-only inside `bwrap`.
- **Steam Cloud / userdata:** use `steam_userdata(APPID, sub)` from `ddsaves._common`.
