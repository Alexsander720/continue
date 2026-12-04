# Alan Wake 2 — Reverse-Engineering Proof Ledger

## Binary & Archive Findings (`AlanWake2.exe` v1.2.11 + `data_pack2/pc/`)

1. **Unencrypted Northlight Save Slots (`aw2-savegame-slot-00..09`)**:
   - `header.chunk` (`SaveGameHeader` v8, 130 bytes): `<II` `(4, 4)`, `<I crc`, `'header'`, `<II` `(0, 8)`, `world`, `map_id` (`brightfalls` / `cauldronlake` / `watery` / `darkplace`), `jump_point`, `u8 newGamePlus`, `u64 timeStamp`, `f64 timePlayed`, `3x u8` (`difficulty` at index 1), `missionChapter`, `2x u64`.
   - `persistent.chunk` (`SaveGameContent` v12): sequential deterministic tables for `m_storedCaseBoardCases` (v3), `m_storedCaseBoardItems` (v11: `m_isUnlocked`, `m_isPlaced`, `MANUSCRIPT_*` pages), `m_storedCharacterUpgrades` (v1: Alan's Words of Power `m_rank`), `m_currentCase`, `m_gameWorldAge`, `m_storedWeaponUpgrades`, `m_activeActivities` (`RExx_*`, `INxx_*`), and `m_completedActivities`.
2. **7-Language Official Localization (`COTR` + LZ4 `.rmdblob`)**:
   - `data_pack2/pc/base-{en,ru,uk,de,es,ptbr,zhcn}.rmdtoc` contains `string_table.bin` (`<III count, 0, 0` + `<I key_len><UTF-8 key><I u16_len><UTF-16LE text>`), covering all chapters (`SAVE_SLOT_*`), hubs (`LOCATION_TITLE_*`), Mind Place cases (`CASE_*`), and difficulties (`MENU_DIFFICULTY_*`) in all 7 Continue? languages with zero fallbacks.
3. **Verified Real Sample (`stage_01_markbench_slot03`)**:
   - `map_id='brightfalls'`, `active_activities=['RE02_The_Heart', 'RE02_Step_04', 'IN03_Haunting', 'IN03_Step_00']`, `placed_clues=136`, `manuscript_pages=10`, `words_of_power=16`, `weapon_upgrades=1`, `current_case='CASE_POI_ROSE_STASH'`.
   - Proven facts remain empty in `research/` until 2+ additional sequential playthrough saves are collected.
