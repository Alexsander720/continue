# Plague Inc: Evolved

Steam AppID: `246620` (task-supplied; no manifest found in the inspected library).
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Additional blockers: install directory held only ScenarioCreator; no gameplay
save files were found on this machine.
This is a contribution blueprint with no runtime integration.

## What works

`reader.py` implements a bounded save file locator and raw byte inspector for
the Unity application save directory.  It resolves candidates from the
documented path (`%USERPROFILE%\AppData\LocalLow\Ndemic Creations\Plague Inc
Evolved\`) and Proton equivalents.  All returned measurements are under
`diagnostics`, not `progress`; `proven`, `unproven`, `facts`, `place`,
`chapter`, and `objective` are all empty/None.  There are **zero proven
fields and zero proof stages**; the card displays nothing.

The reader also recognises the binary header magic (`05 03 01`) of the
`OutbreakSettings.data` settings format observed in the Steam Cloud userdata
(see proof.md), and sets `is_settings_format: true` in diagnostics for such
files.  This flag is a diagnostic only — the format is not decoded and no
gameplay data is claimed.

## Save locations

Expected Windows location:
`%USERPROFILE%\AppData\LocalLow\Ndemic Creations\Plague Inc Evolved\`.

The reader also probes Proton compatdata prefixes via `ddsaves._common`.
`CONTINUE_PLAGUE_INC_SAVES` overrides all discovery.
No hardcoded drive letter or username is embedded in source or output.
Candidate files must have `.dat`, `.sav`, `.bin`, or `.save` extension;
the `OutbreakSettings.data` file (`.data` extension) is intentionally excluded
from the save scanner since it is a settings file.

## Official tables

The install directory contained no localization assets or game data.
`tables.py` is an explicit blocked generator: it checks for the expected
`PlagueIncEvolved_Data` directory, returns status 1, and writes no guessed
text.

```bash
python games/plague_inc/tables.py <install-root> --language en
```

## Validation and next evidence

```bash
python tools/run_game_tests.py --root research plague_inc
python tools/scan_private.py
```

The 38 synthetic tests validate path safety, bounds, snapshot immutability,
entropy, extension filtering, settings-magic detection, discovery logic,
link/junction rejection, and table blocking.  They are not proof stages.

To unblock: collect at least three ordered gameplay save snapshots from one
owned playthrough, record independently checked in-game values (pathogen name,
disease type, evolved traits, infection count), and establish the exact save
format from local inspection.  Keep saves and personal paths outside tracked
content.
