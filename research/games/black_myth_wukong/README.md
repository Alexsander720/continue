# Black Myth: Wukong

Steam AppID: `2358720` (task-supplied, no manifest found in the inspected library).
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Additional blockers: opaque gameplay payload and missing installed game content.
This is a contribution blueprint, with no runtime integration.

## What works

`reader.py` implements a bounded protobuf wire decoder and the exact outer
`ArchiveSaveFile.*.sav` envelope observed in two local snapshots. It exposes
numeric header fields by wire number and payload size/entropy under `progress`,
all marked `unproven`. It redacts identifier/account fields. There are **zero
proven fields and zero proof stages**; the card displays nothing. Two different
slot files do not establish ordered saves from the same playthrough.

`UserSettingSaveGame.sav` is also protobuf-shaped, but is a settings/keybinding
file, not gameplay proof. `ShareArchiveSaveFile.sav` has a different header and
is intentionally rejected by the gameplay reader. See [proof.md](proof.md) for
hashes, exact byte offsets, measurements, and the boundaries of this research.

## Save locations

Observed location relative to the supplied install root:
`b1/Saved/SaveGames/<account>/ArchiveSaveFile.<slot>.sav`.
`<account>` is discovered as a directory, never embedded in source or output.
Install roots come from `ddsaves._common.game_dirs("BlackMythWukong")`.

An explicit copied save file or SaveGames/account directory can be passed to
`read(path_or_dir)`. `CONTINUE_WUKONG_SAVES` overrides discovery. The unverified
fallback `%LOCALAPPDATA%/b1/Saved/SaveGames` is also probed. Under Proton that
fallback is relative to
`steamapps/compatdata/2358720/pfx/drive_c/users/steamuser/AppData/Local/`;
the game-relative save directory remains the primary observed layout on any OS.
No Windows Documents/Saved Games location is asserted without evidence.

The reader uses existing common Steam/Proton discovery helpers, rejects links
and Windows reparse points at every ancestor, bounds directory enumeration and
input to 64 MiB, snapshots bytes before parsing, and never modifies sources.
A directory selects the newest valid slot by modification time; it does not
merge slots or claim that the selection is the active in-game save. Corrupt,
unsupported, inaccessible and oversized files return an empty card.

## Official tables

The supplied directory contains only four saves and a cloud VDF, with no
`b1/Content`, executable, PAK/IoStore files, localization resources, or app manifest.
UE5 engine version therefore cannot be verified from installed binaries here.
`tables.py` is an explicit blocked generator: it diagnoses missing/unverified
sources, returns status 1, and writes no guessed text. No names or totals were
extracted, and no generated data or game content is included in this pack.

Run it after making official content available read-only:

```bash
python games/black_myth_wukong/tables.py <install-root> --language en
```

A real extractor must first establish the source format and encryption status;
if encrypted, stop. The opaque save body is not valid protobuf at its start,
and recognized zlib/gzip/bzip2/XZ decoding failed. Its exact encoding is unknown;
no key search, XOR transformation, decryption or DRM bypass was attempted.

## Validation and next evidence

```bash
python tools/run_game_tests.py black_myth_wukong
python tools/gate/check_cards.py black_myth_wukong
python tools/scan_private.py
python tools/check_links.py
```

The 32 tests use only constructed wire data and isolated temporary directories.
They validate envelopes, caps, malformed/truncated data, uint64 limits, field
budgets, identifier redaction, directory/Proton discovery, link guards and
read-only behavior. They are not proof stages. The proof gate intentionally
fails until authentic evidence exists; no bypass flag or fabricated stages are
supplied. `icons.json` is empty because no facts are approved.

To unblock: collect at least three ordered snapshots from one owned playthrough,
record independently checked in-game values, establish a permitted readable
payload schema, and verify official names/totals from unencrypted game files.
Keep saves, generated text and personal paths outside tracked content.
