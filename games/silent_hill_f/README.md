# SILENT HILL f (`2947440`)

Unencrypted Unreal Engine 5.4 `GVAS` v3 save reader (`/Script/GameNoce.NoceSaveGame` + `NoceSystemSaveGame`).

## Save paths
- **Windows:** `%LOCALAPPDATA%/SHf/Saved/SaveGames/<SteamID64>/SaveSlot*.sav` + `SaveSlotSystem.sav`
- **Steam Deck (Proton):** `steamapps/compatdata/2947440/pfx/drive_c/users/steamuser/AppData/Local/SHf/Saved/SaveGames/<SteamID64>/`

## Proven card fields (5 sequential stages)
- `place`: localized area name from `SHf/Content/Localization/Game/*/Game.locres` (`Str_Loc_*`)
- `chapter`: story chapter number (`1` -> `2` -> `6` -> `11` -> `15`)
- `documents`: collected letters (`62 / 229` -> `130 / 229`)
- `journal`: unlocked notebook entries (`138 / 279` -> `211 / 279`)
- `omamori`: collected omamori charms (`8 / 41` -> `13 / 41`)
- `endings`: cleared endings mask (`1 / 5` -> `5 / 5`)
