# Doki Doki Literature Club Plus (1388880)

Status: BLOCKED (awaiting 3+ sequential playthrough saves). No card facts, chapter, objective, or location are displayed.
No fields are proven on real saves (0 stages). This is a contribution research
sandbox, not a runtime plugin integration or a review-ready game contribution.

The installed Windows build uses Unity and its own RenpyParser, not the original
Python RenPy save format. Static code identifies `save_0.sav` through
`save_53.sav`, `save_lifecycle.sav`, `save_persistent.sav`, `save_text.sav`,
`save_launcher.sav`, and `save_lifecycle_launcher.sav`. Preferences and screenshot
files are deliberately excluded. `SaveData.cy`, `firstrun`, and a bare
`persistent` were not found in the installed tree or inspected save-manager
code; do not import an original DDLC reader under this AppID.

## Save discovery

Windows Unity convention, consistent with installed `app.info` and
`DesktopFileSystem.PersistentDataPath`:

```
%USERPROFILE%/AppData/LocalLow/Team Salvato/Doki Doki Literature Club Plus/
```

Steam Deck / Proton, in each Steam library discovered by `ddsaves._common`:

```
steamapps/compatdata/1388880/pfx/drive_c/users/steamuser/AppData/LocalLow/Team Salvato/Doki Doki Literature Club Plus/
```

No real save directory was present locally. These paths are code-derived
candidates, not locations verified by a live playthrough. A native Linux Unity
`~/.config/unity3d/Team Salvato/Doki Doki Literature Club Plus/` path is a
conventional fallback only; this research did not establish a native build.
An explicit file/directory passed to `read()` or the
`CONTINUE_DDLC_PLUS_SAVE_DIR` environment variable supports private copies.
The newest recognized file supplies envelope diagnostics only; modification
order is never treated as sequential proof or story chronology.

## Supported inspection and limits

The stdlib reader copies a bounded source into a temporary private snapshot,
then recognizes raw NRBF headers or GZip-wrapped NRBF headers. `progress` stays empty. A separate `diagnostics` object
contains only container kind, stored/expanded byte lengths, and Shannon entropy
of the first 200 KiB. These diagnostics make no gameplay claim. It never deserializes objects,
scans strings for counters, evaluates pickle, executes game code, or loads
assemblies. Header recognition does not validate the remaining NRBF object
graph. No act, chapter, completion, unlock count, percentage, or total is decoded.

Inputs and total GZip expansion are capped at 64 MiB (at most 128 GZip members). All input ancestors are
checked for symlinks and Windows reparse points (including junctions). Parent
traversal paths are rejected. Missing, corrupt, unsupported, oversized, and
linked inputs produce an empty card safely. Guards are best-effort checks;
they do not claim atomic protection from another process replacing paths
between checks and opens.

## Official name tables

`tables.py` identifies and hashes official language bundles without exporting
text. The installed `.cy` bundles are loaded through `XorFileStream`; the
repository forbids bypassing encryption. Generation stops with exit 2 and
writes no output:

```
python games/ddlc_plus/tables.py "<installed game directory>" --language en
```

Only English is accepted: `SupportedLanguages.LoadLinesForEnglishLookup`
explicitly identifies `langen-us.cy`. Other language mappings live in encrypted
assets and are not inferred from filenames. No alternative language is substituted. No encrypted bytes were transformed; no extracted localization
or game data is committed. Unencrypted authorized localization sources would
be needed before official display names can be generated.

## Proof needed

Keep at least three sequential saves from the same playthrough privately, with
independent observations of what the game displayed at each stage. Prefer an
early main-story stage, later main-story stage, and a later launcher/unlock
stage. Preserve `save_persistent.sav` and `save_launcher.sav` with each slot
snapshot. Do not launch or modify the game to collect proof during this task.
Raw saves can include a player name and are not committed. Populate
`stages.json` only after those snapshots exist; synthetic safety fixtures are
never proof stages. `icons.json` is empty because the card has no fact IDs.

Validation:

```
python tools/run_game_tests.py ddlc_plus
python tools/gate/check_cards.py ddlc_plus
```

42 synthetic tests pass. The strict proof gate correctly fails with
`ddlc_plus: at least two ordered save stages are required` and
`Cards gate: FAILED (1 failures)`. See `proof.md` for the static evidence ledger,
source identities, limitations, and exact output.
