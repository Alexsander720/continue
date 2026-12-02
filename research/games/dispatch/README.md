# Dispatch

Steam appid: `2592160`. Inspected installed build: `25637711` on 2026-12-02.
Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**. No progress, chapter, location, objectives, names, or facts
are displayed. This contribution is a safe inspection starting point, not a
verified gameplay reader or runtime integration.

## What is established

The installed native executable identifies Unreal Engine 4.27 and a custom
`AdHocSaveGame` subsystem with V1/V2 save and index classes. Its literal save
patterns include `SaveSlot%d`, `%sSaveGames/%s.sav`,
`%sSaved/SaveGames/%s.sav`, and `/Saved/SaveGames/LocalOnly`.
These strings do **not** establish the on-disk serialization or exact user root.
No local Dispatch save was found in the bounded locations checked. No GVAS,
JSON, compression, or encryption scheme is assumed for saves.

All 20 installed `.pak` footers mark their version 11 indexes encrypted.
Localization extraction stopped there. No key search, decryption, DRM bypass,
game launch, Steam restart, or network download occurred. See [proof.md](proof.md)
for byte offsets, hashes, search limits, and unresolved questions.

## Save discovery and use

Prefer passing a copied save or a directory containing copied saves explicitly:

```python
from reader import read
card = read("/path/to/copied/SaveSlot1.sav")
```

`CONTINUE_DISPATCH_SAVE_DIR` provides an optional explicit directory. Automatic
search uses environment variables and `ddsaves._common` helpers; these are
**candidate roots**, not verified Dispatch save locations:

- Windows: `%LOCALAPPDATA%/Dispatch/Saved/SaveGames`, the user's Documents and
  Saved Games directories followed by `Dispatch/Saved/SaveGames`.
- Steam Deck / Proton: every helper-discovered
  `steamapps/compatdata/2592160/pfx/drive_c/users/steamuser/` prefix, followed by
  `AppData/Local/Dispatch/Saved/SaveGames` or
  `Saved Games/Dispatch/Saved/SaveGames`.

Only `.sav`/`.bak` files in the supplied directory and its `LocalOnly` child
are considered, at most 512 directory entries. Directory selection uses mtime
only for opaque inspection; slot/index precedence is unverified. Before
inspection, the reader copies a regular source into a private temporary file,
copies exactly the stat-reported size in chunks of at most 1 MiB, checks the
opened identity/size/mtime and the final size/mtime, and reads the copy. It
requests no extra EOF byte at the 64 MiB limit. It rejects linked/reparse-point
ancestors and files over 64 MiB. Empty and malformed bytes leave the card empty.
Diagnostics contain only size, SHA-256, and entropy over at most 200,000 bytes.
No payload decompression or deserialization is attempted.

## Tables and proof

`tables.py <installation>` currently exits blocked when it sees an encrypted
index and writes no files. `tables.py <package.pak> --inspect` prints the observed
version 11 footer metadata using only a 221-byte bounded read. It does not
extract localization. An unencrypted package also remains blocked until its
official localization layout is verified. No generated game content is tracked.

Supply at least **three sequential saves from the same playthrough**, with
independent in-game observations and ownership/provenance, before accepting any
progress field. Keep copies in ignored `stages/` and add their relative paths to
`stages.json` in play order. Official unencrypted localization is also needed
for display names; encrypted content must remain blocked. `icons.json` is empty
because no fact IDs have been accepted. No label additions are required yet.

Synthetic safety tests do not prove gameplay semantics:

```text
python tools/run_game_tests.py dispatch
Ran 47 tests; OK (skipped=1)
```

One OS-dependent real symlink creation test is skipped on this host; independent
ancestor symlink and Windows reparse-point metadata tests pass.

```text
python tools/gate/check_cards.py dispatch
FAIL dispatch: at least two ordered save stages are required
Cards gate: FAILED (1 failures)
```
