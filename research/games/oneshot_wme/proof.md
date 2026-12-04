# OneShot: World Machine Edition — Evidence Record

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

## Shipped Build & Save Architecture
- **AppID:** `2915460` (`OneShotMG.exe` .NET MonoGame build + `Newtonsoft.Json.dll`).
- Static IL decompilation (`OneShotMG.src.MasterSaveManager`, `GameSaveManager`, `SaveData`, `PermaSaveData`, `TileMapSaveData`) establishes:
  - Saves are plain UTF-8 JSON written to `%APPDATA%/OneShotWME/save.dat` and `%APPDATA%/OneShotWME/p-settings.dat` (with rotating backups in `%APPDATA%/OneShotWME/backups/`).
  - `SaveData.tileMapSaveData.currentMap` indexes `gamedata/oneshot_map_names.json` with official `.po` translations in `gamedata/loc/{es,fr,it,ja,ko,pt_br,ru,zh_cht,zh_cn}/map_name_strs.po` and `map_zone_name_strs.po`.
  - `SaveData.flagData` (`ulong[]` bitset) tracks collectible Wallpapers (`401..416`), Friend profiles (`426..451`), and Themes (`461..469`), documented in `gamedata/oneshot_flag_names.json`.
- Zero Encryption/DRM barriers exist; promotion to `games/` awaits 3+ sequential playthrough saves.
