# Dead as Disco

Steam AppID: `3404260` from `appmanifest_3404260.acf`; installed build `26577163`.
Inspection date: 2026-12-02.
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

Unreal Engine: installed `Pagoda/Binaries/Win64/PagodaSteam-Win64-Shipping.exe`
contains `Unreal Engine`, `/Script/Pagoda`, `%sSaveGames/%s.sav`,
`%sSaveGamesBackup/`, `%s-backup-%d.sav`, and game-specific save classes.
Its product resource reports `++brainjar+release-CL-35298`.

**Observed Windows save:** `%LOCALAPPDATA%/Pagoda/Saved/SaveGames/PagodaBrainCloudSave.sav`.
A temporary copy was 2,075 bytes and began with `GVAS` (version word 3).
Its contents, gameplay meaning, compression and encryption are unverified.
The single observed file is not a sequential proof set and is not tracked.

Proton candidate: `steamapps/compatdata/3404260/pfx/drive_c/users/steamuser/`
plus `AppData/Local/Pagoda/Saved/SaveGames`. Additional unverified Windows roots:
Saved Games or the actual Documents folder plus `Pagoda/Saved/SaveGames`.
The binary mentions `SaveGamesBackup`; discovery deliberately does not combine
that separate backup tree with current slots until precedence is verified.

The inspected pak v12 index is not marked encrypted. IoStore TOC v8 has flags
`0x09` (compressed + indexed; encryption bit clear); global TOC flags are zero.
The pak advertises Oodle compression. Localization layout and payload support
remain unimplemented; an unencrypted index does not prove every payload readable.

## Blueprint behavior

`reader.read(path_or_dir=None)` always returns an empty card: no place, chapter,
objective, progress, facts, proven fields or fact sources. `diagnostics` describes
only copied bytes: size, SHA-256, entropy of the first at most 200,000 bytes, and
a `GVAS`/unknown header hint. Even synthetic valid headers never establish game
identity or semantics. Entropy alone never establishes encryption.

Use a copied save or directory explicitly, or set `CONTINUE_DEAD_AS_DISCO_SAVE_DIR`.
Automatic roots use environment variables and existing `ddsaves._common` helpers
when available; without that module explicit paths still work. Directory discovery
is nonrecursive: `.sav`, `.bak`, `.bin` in the root and `LocalOnly` child.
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
python tools/run_game_tests.py dead_as_disco
Ran 56 tests; OK (skipped=1)
python tools/gate/check_cards.py dead_as_disco
FAIL dead_as_disco: at least two ordered save stages are required
Cards gate: FAILED (1 failures)

```

The real symlink creation test is skipped where Windows denies link creation;
independent symlink-ancestor and junction/reparse metadata tests run everywhere.
The proof gate intentionally remains red until real stages exist. The contribution
requires at least three even though the current mechanical gate asks for two.
