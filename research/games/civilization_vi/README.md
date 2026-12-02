# Sid Meier's Civilization VI

Steam AppID: `289070` (task-supplied; no manifest found in the inspected library).
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Additional blockers: install directory was empty; no `.Civ6Save` files found.
This is a contribution blueprint with no runtime integration.

## What works

`reader.py` implements a bounded `.Civ6Save` file locator and raw byte
inspector.  It resolves candidates from the documented Windows save path
(`Documents\My Games\Sid Meier's Civilization VI\Saves\`) and Proton
equivalents.  All returned measurements are under `diagnostics`, not
`progress`; `proven`, `unproven`, `facts`, `place`, `chapter`, and
`objective` are all empty/None.  There are **zero proven fields and zero proof
stages**; the card displays nothing.

No magic bytes, field names, or compression offsets are claimed without an
inspected sample.

## Save locations

Expected Windows location:
`%USERPROFILE%\Documents\My Games\Sid Meier's Civilization VI\Saves\`.
Autosaves are in the `Autosave\` subfolder within the same tree.

The reader also probes Proton compatdata and any `documents_dirs()` returned
by `ddsaves._common`.  `CONTINUE_CIV6_SAVES` overrides all discovery.
No hardcoded drive letter or username is embedded in source or output.

## Official tables

The install directory was empty; no localization assets, `Base/Assets/Text`
folder, or DLC text containers exist.  `tables.py` is an explicit blocked
generator: it checks for the expected text path, returns status 1, and writes
no guessed text.

```bash
python games/civilization_vi/tables.py <install-root> --language en
```

## Validation and next evidence

```bash
python tools/run_game_tests.py --root research civilization_vi
python tools/scan_private.py
```

The 32 synthetic tests validate path safety, bounds, snapshot immutability,
entropy, extension filtering, discovery logic, link/junction rejection, and
table blocking.  They are not proof stages.

To unblock: collect at least three ordered `.Civ6Save` snapshots from one
owned playthrough, record independently checked in-game values (turn, era,
leader), and establish the exact save format from local inspection.
Keep saves and personal paths outside tracked content.
