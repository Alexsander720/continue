# Life is Strange: Reunion — Evidence Record

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

## Shipped Build & Save Architecture
- **AppID:** `2624870` (internal UE5 project codename `Iris`, `Iris/Binaries/Win64/Iris-Win64-Shipping.exe`).
- Steam Cloud `remotecache.vdf` (`root=2`) establishes the exact save directory `Documents/My Games/LifeisStrangeReunion/Steam/Saved/` — matching Deck Nine's `LifeIsStrangeDoubleExposure` (`1874000`) layout.
- Only `Preferences.sav` (84 bytes) was present locally; `SaveSlot_N.sav` / `SaveSlot_N_header.sav` progression slots require 3+ sequential playthrough saves.
