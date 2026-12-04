# Fran Bow — Evidence Record

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

## Shipped Build & Save Architecture
- **AppID:** `362680` — ships both the Unity remaster (`Fran Bow_Data/Managed/Assembly-CSharp.dll`, Adventure Creator `AC.SaveSystem` + `AC.FileFormatHandler_Json` `.savj` delimited by `|ROOMDELIMITER|`) and the classic `Fran Bow GameMaker` build (`Data.ini`).
- Both formats are unencrypted plain text; awaiting 3+ sequential playthrough saves to prove scene/chapter progression and graduate to `games/`.
