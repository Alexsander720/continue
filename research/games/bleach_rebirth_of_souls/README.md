# BLEACH Rebirth of Souls (1689620)

Status: BLOCKED (awaiting 3+ sequential playthrough saves)

One file supports a complete structural walk of 91 top-level records.
The inspector accepts only the observed 1,800,787-byte layout. It checks
nested counts, tag consistency, field runs and indices, then reports record
and leaf counts. All values remain opaque. See [proof.md](proof.md) for
the offset map and [tables.py](tables.py) for the bounded grammar.

## Discovery

- Windows `%APPDATA%/BLEACH Rebirth of Souls/Savedata/<steamid>/`
- Proton / Linux `steamapps/compatdata/1689620/pfx/drive_c/users/steamuser/AppData/Roaming/BLEACH Rebirth of Souls/Savedata/<steamid>/`

Pass the account directory, its parent or a recognized file to `read()`.
The parent scan stops at 128 entries and refuses ambiguous account selection.
The environment override `CONTINUE_BLEACH_REBIRTH_OF_SOULS_SAVE_DIR` selects a private
copy exclusively. [SOURCE.md](SOURCE.md) records the Steam Cloud evidence.
Discovery uses the first matching root among at most 32 candidates.
Inputs are copied into bounded memory. The reader rejects traversal,
linked ancestors, reparse points, hardlinks, nonregular files and changes
detected at open, during reading or on recheck. These checks are best
effort against concurrent replacement. A failed recognized member discards
the entire diagnostic set.

## Research boundary

No runtime integration, proven gameplay fields, icons or ordered stages.
Name generation is blocked until official sources and gameplay evidence
are available. Keep three or more sequential snapshots from one run private,
together with independent in-game observations. Synthetic tests never count
as stages.

```console
python -I tools/run_game_tests.py --root research bleach_rebirth_of_souls
python tools/gate/check_cards.py --root research bleach_rebirth_of_souls
```

The 41 synthetic tests cover structural and filesystem safeguards.
The proof gate fails on missing ordered stages as expected.
