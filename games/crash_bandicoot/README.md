# Crash Bandicoot N. Sane Trilogy (`731490`)

Unencrypted Alchemy Engine IGB save reader (`0xB400000C` summary table at `0x30`).

## Save paths
- **Windows:** `%APPDATA%/Crash Bandicoot(TM) N. Sane Trilogy/SAVE_0..11.sav` (`ALCHEMYXSAVE_0..11.sav`), `%APPDATA%/Game/`, and Steam `userdata/<id>/731490/remote/`
- **Steam Deck (Proton):** `steamapps/compatdata/731490/pfx/drive_c/users/steamuser/AppData/Roaming/Crash Bandicoot(TM) N. Sane Trilogy/`

## Proven card fields (5 sequential stages)
- `completion`: slot completion percentage (`0%` -> `1%` -> `4%` -> `10%` -> `19%`)
- `crystals`: Power Crystals (`0` -> `1` -> `2` -> `5` -> `10`)
- `gems`: Clear & Colored Gems (`0` -> `0` -> `2` -> `4` -> `6`)
- `relics`: Time Trial Relics (`0` -> `0` -> `0` -> `0` -> `1`)
- `lives`: Extra lives (`4` -> `6` -> `14` -> `11` -> `6`, non-monotonic across retries)
