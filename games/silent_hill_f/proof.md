# SILENT HILL f — Sequential Proof Record

- **AppID:** `2947440`
- **Status:** Proven across 5 chronological stages of a single playthrough (`stage_01` .. `stage_05`, Unreal Engine 5.4.2 `GVAS v3` `/Script/GameNoce.NoceSaveGame` + `/Script/GameNoce.NoceSystemSaveGame`).
- **Unencrypted Save & Localization Boundary:** `SaveSlot*.sav` and `SaveSlotSystem.sav` under `%LOCALAPPDATA%/SHf/Saved/SaveGames/<SteamID64>/` are plain unencrypted UE5 `GVAS v3` archives. Nested `PlayerStateRecord.Data` and `NocePlayerInventoryComponent.Data` byte arrays carry fixed-size boolean collectible arrays (`Letters` = `229`, `Notebook*IDs` = `279`, `ViewedOmamories` = `41`). Localized location names (`Str_Loc_*`), mission objectives (`Str_MH_*`), and ending titles (`Str_EndingList_*`) are extracted from unencrypted `SHf/Content/Localization/Game/{en,ru}/Game.locres` inside plaintext `SHf-Windows.pak` (`version=11`, `encrypted_index=0`).

## Proven Card Facts & Progression

| Stage | Slot | `SaveDate` (ticks) | `progress_tag` | `location_id` | `story_chapter` | `documents` | `journal` | `omamori` | `endings` |
|---|---|---:|---|---|---|---|---|---|---|
| `stage_01` | `SaveSlot1.sav` (`387aae1250cf…`) | `638942709156010000` | `Progress.Story.Ch01` | `WeddingHall` | `1` | `4 / 229` | `17 / 279` | `1 / 41` | `1 / 5` |
| `stage_02` | `SaveSlot5.sav` (`a479fb5722d2…`) | `638943606363960000` | `Progress.Story.Ch02.0220_Torii.0222_ToWarehouse.03` | `Torii` | `2` | `25 / 229` | `44 / 279` | `5 / 41` | `1 / 5` |
| `stage_03` | `SaveSlot6.sav` (`9bc68eb5fe44…`) | `638943844064910000` | `Progress.Story.Ch06.0630_RinkoArea.01` | `WorshipHall` | `6` | `78 / 229` | `108 / 279` | `14 / 41` | `1 / 5` |
| `stage_04` | `SaveSlot10.sav` (`f999957b2880…`) | `638944547760200000` | `Progress.Story.Ch11.1100_Inital.03` | `Underground_Bridge` | `11` | `151 / 229` | `194 / 279` | `27 / 41` | `1 / 5` |
| `stage_05` | `SaveSlot4.sav` (`aaa07fdcbeec…`) | `638944574924700000` | `Progress.Story.Ch15.1530_OCR.10` | `OuterCorridors_CH15` | `15` | `197 / 229` | `241 / 279` | `35 / 41` | `5 / 5` |

## Stage Corpus SHA-256

- `stage_01`: `SaveSlot1.sav` (`387aae1250cf963dd8696dfbf57fc8349fd9b928a7432fc2448fc1c5e900c573`), `SaveSlotSystem.sav` (`bfb5831a72b232b23ae97259116bfa13a084e925e0327a05600fa19b0d5ea2b0`)
- `stage_02`: `SaveSlot5.sav` (`a479fb5722d2e816d17f1cb9e115d9c2c798c5a64e369996b483ab862bef7cd3`), `SaveSlotSystem.sav` (`bfb5831a72b232b23ae97259116bfa13a084e925e0327a05600fa19b0d5ea2b0`)
- `stage_03`: `SaveSlot6.sav` (`9bc68eb5fe444a0548b67e8ba4681ae34a33461feb778783149e15107c39ed59`), `SaveSlotSystem.sav` (`e0f0b79a346fabcde1651f7ac7bb90464bf8ff6ddab3c2c79410b61bc6989a41`)
- `stage_04`: `SaveSlot10.sav` (`f999957b2880189acd7cb546c7b9c8364f4c750a5919dedb6c21d976f510a53c`), `SaveSlotSystem.sav` (`9dfd576854ab810a2d6f90edea407db0ea83da0997975808ea36cee506cc730b`)
- `stage_05`: `SaveSlot4.sav` (`aaa07fdcbeec0369abbf55cb205d9988a572da5214d05267faa13e0f9bb7a9d8`), `SaveSlotSystem.sav` (`d401aa803ea833b734825ac32634fc413cbb193e6363569260da3ee345e8620c`)
