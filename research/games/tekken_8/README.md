# TEKKEN 8

Steam AppID: `1778820`. Internal UE5 project name: `Polaris`.
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Additional blockers: no `.sav` files found on this machine; GVAS property tree
unverified; localization layout in Oodle-compressed PAK not established.
This is a contribution blueprint with no runtime integration.

## What works

`reader.py` implements a bounded `.sav` file locator and raw byte inspector
for the documented save directory.  It detects the GVAS magic (`GVAS`,
`0x47565341`) as a container hint but does not parse the GVAS property tree,
claim any game field, or flag any value as proven.  `proven`, `unproven`,
`facts`, `place`, `chapter`, and `objective` are all empty/None.  There are
**zero proven fields and zero proof stages**; the card displays nothing.

`tables.py` inspects the observed pak footer (UE4 pak version 11, Oodle,
unencrypted) and IoStore TOC header (version 5, unencrypted) from installed
files.  It enforces version 5 for the UTOC, blocks on any encrypted container,
and raises a blocked error before attempting any localization extraction.  No
PAK content is decrypted, extracted, or committed.

## Save locations

Expected Windows location:
`%USERPROFILE%\AppData\Local\Polaris\Saved\SaveGames\`.

The reader also probes Proton compatdata prefixes via `ddsaves._common`.
`CONTINUE_TEKKEN8_SAVES` overrides all discovery.
No hardcoded drive letter or username is embedded in source or output.
Candidate files must have `.sav` or `.bak` extension.

## Package inspection

```bash
python games/tekken_8/tables.py <install-root> --inspect Polaris/Content/Paks/pakchunk0-Windows.utoc
python games/tekken_8/tables.py <install-root> --inspect Polaris/Content/Paks/pakchunk0-Windows.pak
```

Both installed packages are unencrypted; the localization layout within the
Oodle-compressed payload remains unverified.  The generator exits blocked
until an unencrypted, verifiable localization source is established.

## Official tables

```bash
python games/tekken_8/tables.py <install-root> --language en
```

Exits with status 1 and "blocked: unencrypted localization layout has not
been verified".  No text, file, or asset is written.

## Validation and next evidence

```bash
python tools/run_game_tests.py --root research tekken_8
python tools/scan_private.py
```

The 54 synthetic tests cover GVAS container detection, raw byte measurement,
snapshot immutability, link/junction rejection, directory scanning, discovery
logic, pak footer parsing (version/magic/enc/compression/bounds), IoStore
header parsing (v5 version enforcement, encryption bit, directory size bounds),
and generator blocking.  They are not proof stages.

To unblock: collect at least three ordered `.sav` snapshots from one owned
playthrough, record independently checked in-game values (character, rank,
win count), and decode the GVAS property tree from local bounded inspection.
Keep saves and personal paths outside tracked content.
