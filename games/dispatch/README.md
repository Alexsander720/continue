# Dispatch

The card says which episode the player has reached (`Episode 4 of 8`) and shows shifts, the rating of the branch, passed calls and hacks.

- **AppID:** `2592160` (AdHoc Studio, Unreal Engine 4.27)
- **Windows:** `%LOCALAPPDATA%/Dispatch/Saved/SaveGames/{Index.sav, SaveSlot0..3.sav}`
- **Steam Deck (Proton):** `steamapps/compatdata/2592160/pfx/drive_c/users/steamuser/AppData/Local/Dispatch/Saved/SaveGames/`
- **Provenance:** 4 sequential playthrough stages (`stage_01` .. `stage_04`) + independent Hero-branch cross-check; totals (`8` episodes, `13` shifts) proven from unencrypted `Master.strings.bank` (`Ep101..Ep108`) and `Dispatch-Win64-Shipping.exe` (`EShiftName::Shift_1..Shift_8c`). Encrypted `.pak` archives are never decrypted.
