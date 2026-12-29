# TEKKEN 8

Steam AppID `1778820`. Status: BLOCKED (awaiting 3+ sequential playthrough saves).

Three real files have opaque, aligned contents. None contains a GVAS marker.
The research reader exposes container diagnostics only. There are no proven
fields, progress values, display facts or runtime changes.

## Save locations

* Windows uses the following folder under `%LOCALAPPDATA%`
  `TEKKEN 8/Saved/SaveGames/<steamid>/`.
* Proton candidates use
  `steamapps/compatdata/1778820/pfx/drive_c/users/steamuser/AppData/Local/TEKKEN 8/Saved/SaveGames/<steamid>/`.
* Both searches retain `Polaris` as an alternate folder. The helper
  `proton_user` supplies library prefixes. `CONTINUE_TEKKEN8_SAVES` adds a
  candidate directory. Pass a file or directory to `read` for isolated inspection.

The reader accepts direct files and a single numeric account level.
It excludes hardlinked files before ranking candidates and checks the link
count again during the snapshot. It recognizes `global1.sav`, `avatar_customize_save_data*.sav`,
`customize_save_data_*.sav`, `ghost_*.sav`, `replay_game_*.sav`,
`replay_sys*.sav` and `storage*.sav`. Other .sav and .bak files remain
eligible. Global files take priority over replays and customization files,
then the newest candidate is inspected. Selection does not establish
playthrough order. A bounded snapshot stays in memory.

## Limits and validation

See [proof.md](proof.md) for the sanitized inventory and measurements.
The opaque hint gives no assurance of encryption, authenticity or a
particular serialization. Do not attempt to bypass protection.
`tables.py` inspects package metadata and stops before localization extraction.

```console
python research/games/tekken_8/tables.py <package-file> --inspect
python -I tools/run_game_tests.py --root research tekken_8
```

The synthetic suite covers folder selection, signatures, entropy, alignment,
link and size guards and package metadata. Keep at least three sequential
snapshots private with independent UI observations. A readable save schema
and verified official names are also required.
