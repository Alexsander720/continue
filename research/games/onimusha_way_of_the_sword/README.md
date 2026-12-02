# Onimusha: Way of the Sword

Steam AppID: `2638890` from `appmanifest_2638890.acf`; installed build `24769601`.
Inspection date: 2026-12-02.
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

RE Engine family is inferred from shipped `KPKA` archives, not from a running
game. The executable product resource identifies this title and version `1.0.1.0`.
Both installed archives have KPKA version bytes `4,2` and feature flags `0x0028`.
This pack treats those flags as unsupported / potentially encrypted and stops
at the 16-byte header. No archive entry table, key, or payload was inspected.
The precise flag semantics for this build are not established.

**Save location and container format remain unknown.** No app-specific Steam
userdata directory or save in the bounded Windows candidates was found.
`Steam/userdata/<account>/2638890/remote[/win64_save]` is only an RE-family
candidate, searched with `ddsaves._common.steam_userdata`. On Steam Deck that
candidate is in the host Steam userdata tree, not inside the Proton prefix.
A Proton-local save, if used by this build, would be somewhere under
`steamapps/compatdata/2638890/pfx/drive_c/users/steamuser/`; its suffix is unknown
and deliberately not guessed by the reader. Pass an explicit copied directory
if neither Steam candidate is confirmed. Do not substitute another Capcom game's
AppID, filenames, encryption scheme, or save schema.

## Blueprint behavior

`reader.read(path_or_dir=None)` always returns an empty card: no place, chapter,
objective, progress, facts, proven fields or fact sources. `diagnostics` describes
only copied bytes: size, SHA-256, entropy of the first at most 200,000 bytes, and
a `GVAS`/unknown header hint. Even synthetic valid headers never establish game
identity or semantics. Entropy alone never establishes encryption.

Use a copied save or directory explicitly, or set `CONTINUE_ONIMUSHA_WAY_OF_THE_SWORD_SAVE_DIR`.
Automatic roots use environment variables and existing `ddsaves._common` helpers
when available; without that module explicit paths still work. Directory discovery
is nonrecursive: `.sav`, `.bak`, `.bin` in the root and `LocalOnly` child or `win64_save` child.
At most 512 entries across those directories are considered. Mtime chooses an
opaque inspection candidate, not the player's canonical slot. Candidates are
not assumed to form one playthrough.

Only regular saves up to 64 MiB are accepted. Lexical parent traversal, symlinks,
junctions and reparse points in any ancestor are rejected. Before parsing, sources
are copied into a temporary file in chunks of at most 1 MiB, with file identity,
size and mtime rechecked. The temporary directory is automatically removed.
Checks detect ordinary concurrent changes; they are not filesystem locking.

`tables.py <installation>` is a deliberately blocked generator: it emits no name
tables or extracted text. `tables.py <package> --inspect` reads only fixed metadata
(221-byte Unreal footer, 144-byte IoStore header, or 16-byte KPKA header). Archives
may exceed 64 MiB because their payloads are never loaded. Unknown versions,
invalid bounds and encrypted/unsupported inputs fail closed. There is no
subprocess, network, decompression, decryption or game launch in these packs.

## Proof and verification

See [proof.md](proof.md). Obtain **3+ ordered saves from one playthrough**, record
ownership/provenance, hashes and independent in-game observations, then populate
`stages.json` with ignored local copies. Validate fields by meaning and direction;
constant values remain unproven. Obtain official readable game localization
before displaying names or totals. Never bypass encrypted content.

`icons.json` is empty because no fact IDs are accepted. No interface labels or
runtime integration were added. Synthetic CI cases are safety evidence only.

```text
python tools/run_game_tests.py onimusha_way_of_the_sword
Ran 38 tests; OK (skipped=1)
python tools/gate/check_cards.py onimusha_way_of_the_sword
FAIL onimusha_way_of_the_sword: at least two ordered save stages are required
Cards gate: FAILED (1 failures)

```

The real symlink creation test is skipped where Windows denies link creation;
independent symlink-ancestor and junction/reparse metadata tests run everywhere.
The proof gate intentionally remains red until real stages exist. The contribution
requires at least three even though the current mechanical gate asks for two.
