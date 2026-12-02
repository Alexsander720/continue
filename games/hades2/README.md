# Hades II

Steam appid: `1145350`. Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

## Save locations

### Windows
```
%USERPROFILE%\Saved Games\Hades II\Saves\Profile1.sav
```

### Steam Deck / Proton
```
steamapps/compatdata/1145350/pfx/drive_c/users/steamuser/Saved Games/Hades II/Saves/Profile1.sav
```

## Save format

Auto-detected: raw luabins binary OR LZ4-frame-compressed luabins.
- `savebinary(saveTable)` writes the file (native C, luabins-compatible output).
- `luabins.load(data)` reads it back (confirmed from SaveLogic.lua line 272).

See `proof.md` for the full wire format and field-path documentation.

## Candidate facts (not yet proven)

| id | description |
|----|-------------|
| `run_count` | number of runs attempted (GameState.CompletedRunsCache) |
| `clear_count` | number of successful clears (GameState.ClearedRunsCache) |

## Localization

Generated from `Content/Game/Text/<lang>/HelpText.<lang>.sjson`.
Run `python tables.py "<Hades II install dir>"` to populate `data/hades2.<lang>.json`.

Languages available: `en`, `ru`, `uk`, `de`, `es`, `pt-BR`, `zh-CN` (all 7 targets).

## To graduate from BLOCKED

1. Collect 3+ `Profile*.sav` files at different run counts.
2. Record HUD run count and clear count at each stage.
3. Verify the binary format (LZ4 vs raw luabins).
4. Add golden tests with hand-checked values to `test_reader.py`.
5. Mark fields as proven in `reader.py` and update `stages.json`.
