# Sifu (2138710)

Status: BLOCKED (awaiting 3+ sequential playthrough saves)

Four files represent two unordered states. All have high entropy and
repeated aligned blocks. The inspector measures byte size, block counts,
prefix entropy and repeated blocks for the two profile and two slot names.
No verified plaintext serializer or encryption method is available. A
matching length cannot establish integrity. The reader accepts 32 bytes
through 8 MiB, aligned to 16 bytes, and samples at most 200 KiB per file.
See [proof.md](proof.md) for the comparisons and codec checks.

## Discovery

- Windows `%LOCALAPPDATA%/Sifu/Saved/SaveGames/<steamid>/`
- Proton / Linux `steamapps/compatdata/2138710/pfx/drive_c/users/steamuser/AppData/Local/Sifu/Saved/SaveGames/<steamid>/`

Pass the account directory, its parent or a recognized file to `read()`.
The parent scan stops at 128 entries and refuses ambiguous account selection.
The additional Steam development tree requires an explicit path.
The environment override `CONTINUE_SIFU_SAVE_DIR` selects a private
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
python -I tools/run_game_tests.py --root research sifu
python tools/gate/check_cards.py --root research sifu
```

The 35 synthetic tests cover structural and filesystem safeguards.
The proof gate fails on missing ordered stages as expected.
