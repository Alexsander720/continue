# The Wolf Among Us Remastered

Steam AppID `3884860`; inspected build `25961017`, game resource version
`PCS.18.3.7585`. This contribution targets the installed **Remastered** release,
not the original game's AppID or an assumed legacy save schema.

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**. The card deliberately shows no place, chapter, objective,
facts, or progress. There are **zero proven fields and zero real save stages**.
Encrypted/opaque Lua control scripts stopped source research. A usable save
schema and its relationship to localization remain unknown. This is a research
blueprint, not an accepted game integration or a passing proof submission.

## Save discovery

The exact Remastered save folder and save schema are **unverified**. The shipped
executable contains `SaveGameFolderName`, `Telltale Games/`, `prefs.prop` and
`default.save`; these strings do not establish the configured save directory.
Default local `Documents/Telltale Games`, `AppData/Local/Telltale Games` and
`Saved Games/Telltale Games` folders were absent during this bounded inspection.
No claim is made that all user or cloud save locations were searched.

The reader accepts an explicit copied save file or directory, or the environment
variable `CONTINUE_WOLF_AMONG_US_SAVE`. Directory selection is shallow and chooses
the newest `.save` or `.prop` candidate by timestamp, **not** by proven play order.
Without explicit input, candidate discovery uses `ddsaves._common.documents_dirs`,
`steam_libraries` and `proton_user`, plus Windows environment roots. It checks
Telltale Games children containing `wolf` or `fable` under Documents, AppData and
Saved Games. These folder filters are hypotheses, not verified runtime settings.
Proton candidates are under each discovered library's
`steamapps/compatdata/3884860/pfx/drive_c/users/steamuser/` Documents, AppData or
Saved Games. No fixed drive, library, account or username is configured.

Run through the contribution test/gate tools for the shared helper package, or
set `PYTHONPATH` to `plugin/py_modules` for standalone discovery. No helper import
is needed for explicit input. The reader bounds files at 64 MiB, checks every
ancestor for symlinks or Windows reparse points, copies input to a temporary
snapshot before inspection, and produces only byte-count/header/entropy
diagnostics outside `progress`. It never interprets guessed progress fields.
This snapshot is bounded but does not promise an atomic copy of an actively
changing save; collect quiescent user-owned backups for proof.

## Local game data and generator

Open TTARCH2 wrappers were inspected without modifying the install: `NCTT` holds
an uncompressed payload, `ZCTT` holds indexed 64 KiB raw-DEFLATE chunks, and the
payload directory uses `4ATT`. Archive validation in `tables.py` caps both input
and decompressed output at 64 MiB and rejects encrypted `ECTT` wrappers.
`chapters_english.landb` exists in the Menu data archive with a `6VSM` header.
Printable text alone is not a verified localization parser or an ID mapping.

`tables.py <game_files> --language en --output <local-output>` validates the open
Menu archive and then exits **2** with an explicit blocker. It intentionally
creates no table, directory or output file. Encrypted Lua was encountered in
`SaveLoad.lua`, `SaveBundles.lua` and `boot.lua`; no keys were sought and no
scripts were decrypted. Existing clear archive validation can be reused only
within future authorized, unencrypted research. No game text or archives are
included in this contribution. See [proof.md](proof.md) for source identities,
ranges, observations and limitations.

## Evidence required before enabling facts

Obtain at least **three sequential snapshots of the same playthrough**, with the
game's UI independently recording the corresponding episode/chapter/location
and candidate counters. Keep originals private, copy complete save sets to
ignored `stages/`, hash them and list relative stage paths in play order in
`stages.json`. Do not infer ordering from modification time. If those saves are
encrypted, retain BLOCKED status and stop; do not bypass encryption.

Only independently decoded fields that change in the expected direction may
be promoted. Localization must come from clear game files with exact IDs and
source ranges. No episode count, completion percentage, collectible total or
chapter text is currently asserted. `facts`, `proven`, `unproven`, `fact_sources`,
`progress`, `stages` and `icons.json` are empty because no save field was decoded.
No interface labels are added before a fact exists. Future icon subjects should
reference the corresponding verified in-game object or menu graphic.

## Validation

```
python tools/run_game_tests.py wolf_among_us
python tools/gate/check_cards.py wolf_among_us
```

The current run passes **55 synthetic safety tests**. The gate exits 1 with
`FAIL wolf_among_us: at least two ordered save stages are required` and
`Cards gate: FAILED (1 failures)`. Private scan: 0 findings; local links: 1
checked across 2 Markdown files.

Tests use only artificial bytes and temporary paths. They verify safety and
failure behavior; they are **not** golden gameplay-stage proof. The proof gate
must fail while stages are empty. No allow-missing-stage bypass is used. The
contribution sandbox does not export this blueprint into the runtime plugin.
