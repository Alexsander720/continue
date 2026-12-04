# Alan Wake 2 (Epic Games Store / Non-Steam) — Research Blueprint

- Engine: Remedy Northlight Engine (`AlanWake2.exe` v1.2.11)
- Save path: `%LOCALAPPDATA%/Remedy/AlanWake2/<epic_account_id>/aw2-savegame-slot-00..09/{header.chunk, persistent.chunk}`
- Official 7-language localization: `data_pack2/pc/base-{en,ru,uk,de,es,ptbr,zhcn}.rmdtoc` (`COTR` + LZ4 `.rmdblob` -> `string_table.bin`)
- Status: Deterministic bit-exact `SaveGameHeader` (v8) + `SaveGameContent` (v12) parser and 7-language extractor ready; 1 public slot verified (`LTTLabsOSS/markbench-tests`), awaiting 2+ additional ordered playthrough saves to graduate.
