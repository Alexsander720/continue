# Superliminal (1049410)

Status: BLOCKED (awaiting 3+ sequential playthrough saves)

Five files form one snapshot. The decoder consumes all five layouts after
the supplied XOR mask. `decode(name, raw)` returns private structured data
including identifiers, candidate float components, indexed strings, and
binary arrays. `read()` reports only sizes, format versions and structural
counts. No stage, scene, item or achievement is displayed. The supported
subset is capped at 16 KiB per stream, 127 bytes per string and 128 list
entries. The seven array widths and three indexed slots are layout checks.
See [proof.md](proof.md) for offsets and unresolved interpretations.

## Discovery

- Windows `%USERPROFILE%/AppData/LocalLow/PillowCastle/SuperliminalSteam/Clouds/`
- Proton / Linux `steamapps/compatdata/1049410/pfx/drive_c/users/steamuser/AppData/LocalLow/PillowCastle/SuperliminalSteam/Clouds/`
- Native Linux `$XDG_CONFIG_HOME/unity3d/PillowCastle/SuperliminalSteam/Clouds/` with the usual `~/.config` fallback

Pass the Clouds directory or any one recognized file to `read()`.
The environment override `CONTINUE_SUPERLIMINAL_SAVE_DIR` selects a private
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
python -I tools/run_game_tests.py --root research superliminal
python tools/gate/check_cards.py --root research superliminal
```

The 51 synthetic tests cover structural and filesystem safeguards.
The proof gate fails on missing ordered stages as expected.
