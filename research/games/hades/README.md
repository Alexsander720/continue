# Hades

Steam appid: `1145360`. Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

## Save locations

### Windows
```
%USERPROFILE%\Saved Games\Hades\Saves\Profile1.sav
```

### Steam Deck / Proton
```
steamapps/compatdata/1145360/pfx/drive_c/users/steamuser/Saved Games/Hades/Saves/Profile1.sav
```

The reader uses `%USERPROFILE%` (Windows) and the `proton_user(APPID)` helper
from `ddsaves._common` (Steam Deck/Proton). No drive letters, usernames, or
library paths are hard-coded.

## Save format

Raw luabins binary — the direct output of `luabins.save(saveTable)` from
`Content/Scripts/Main.lua`.  No header, no compression.
See `proof.md` for the full wire format and field-path documentation.

## Candidate facts (not yet proven)

| id | description |
|----|-------------|
| `run_count` | number of runs attempted (length of `GameState.RunHistory`) |
| `clear_count` | number of successful escapes (Cleared=true entries in RunHistory) |

## Localization

Generated from `Content/Game/Text/<lang>/HelpText.<lang>.sjson`.
Run `python tables.py "<Hades install dir>"` to populate `data/hades.<lang>.json`.

Languages available: `en`, `ru`, `de`, `es`, `pt-BR`, `zh-CN`.
Ukrainian (`uk`) is not present in this Hades release.

## To graduate from BLOCKED

1. Collect 3+ `Profile*.sav` files at different run counts from one playthrough.
2. Record HUD run count and clear count at each stage.
3. Verify they increase as expected.
4. Add golden tests with hand-checked values to `test_reader.py`.
5. Mark fields as proven in `reader.py` and update `stages.json`.

See `proof.md` for the full evidence checklist.
