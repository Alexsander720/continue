# Dispatch — Sequential Proof Record

- **AppID:** `2592160`
- **Status:** Proven across 4 chronological stages of a single playthrough (`stage_01` .. `stage_04`, Unreal Engine 4 `GVAS` `UAdHocSaveGameV2` + `UAdHocSaveIndexV2`).
- **Unencrypted Save & Totals Boundary:** `Index.sav` and `SaveSlot0..3.sav` are plain unencrypted UE4 `GVAS` archives. Episode total (`8`) is proven from unencrypted `Dispatch/Content/FMOD/Desktop/Master.strings.bank` (`Ep101` .. `Ep108`), and shift total (`13`) is proven from unencrypted `Dispatch/Binaries/Win64/Dispatch-Win64-Shipping.exe` reflection enum `EShiftName` (`Shift_1` .. `Shift_8c`). Encrypted `.pak` archives (`encrypted_index == 1`) are never decrypted; localized episode titles stay `None` (`place`, `chapter`, `objective` in `unproven`).

## Proven Card Facts & Monotonic Progression

| Stage | Slot | `SaveTimeUTC` (ticks) | `episodes` | `shifts` | `branch_rating` | `dispatches` | `hacks` | `hero_levels_sum` | `decisions_count` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `stage_01` | `SaveSlot0.sav` | `638972853069910000` | `2 / 8` | `2 / 13` | `2.42 / 5` | `13 / 16` | `1` | `12` | `12` |
| `stage_02` | `SaveSlot2.sav` | `638979971218680000` | `4 / 8` | `6 / 13` | `3.19 / 5` | `67 / 98` | `4` | `34` | `16` |
| `stage_03` | `SaveSlot1.sav` | `638982046016890000` | `6 / 8` | `9 / 13` | `4.22 / 5` | `128 / 165` | `8` | `56` | `19` |
| `stage_04` | `SaveSlot3.sav` | `638986410814290000` | `8 / 8` | `13 / 13` | `5 / 5` | `193 / 254` | `8` | `73` | `27` |
