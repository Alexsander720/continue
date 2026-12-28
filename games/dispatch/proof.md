# Dispatch — Sequential Proof Record

- **AppID:** `2592160`
- **Status:** Proven across 4 chronological stages of a single playthrough (`stage_01` .. `stage_04`, Unreal Engine 4 `GVAS` `UAdHocSaveGameV2` + `UAdHocSaveIndexV2`).
- **Unencrypted Save & Totals Boundary:** `Index.sav` and `SaveSlot0..3.sav` are plain unencrypted UE4 `GVAS` archives. Episode total (`8`) is proven from unencrypted `Dispatch/Content/FMOD/Desktop/Master.strings.bank` (`Ep101` .. `Ep108`), and shift total (`13`) is proven from unencrypted `Dispatch/Binaries/Win64/Dispatch-Win64-Shipping.exe` reflection enum `EShiftName` (`Shift_1` .. `Shift_8c`). Encrypted `.pak` archives (`encrypted_index == 1`) are never decrypted, so the names of the episodes stay unknown: the title of the card is `Episode 4 of 8` in the plugin's own words (`ui.episode_of`), built from `episodes_reached`. `place` and `objective` are `None` and listed in `unproven`.

## Proven Card Facts & Monotonic Progression

| Stage | Slot | `SaveTimeUTC` (ticks) | episode (title) | `shifts` | `branch_rating` | `dispatches` | `hacks` | `hero_levels_sum` | `decisions_count` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `stage_01` | `SaveSlot0.sav` | `638972853069910000` | `2 / 8` | `2 / 13` | `2.42 / 5` | `13 / 16` | `1` | `12` | `12` |
| `stage_02` | `SaveSlot2.sav` | `638979971218680000` | `4 / 8` | `6 / 13` | `3.19 / 5` | `67 / 98` | `4` | `34` | `16` |
| `stage_03` | `SaveSlot1.sav` | `638982046016890000` | `6 / 8` | `9 / 13` | `4.22 / 5` | `128 / 165` | `8` | `56` | `19` |
| `stage_04` | `SaveSlot3.sav` | `638986410814290000` | `8 / 8` | `13 / 13` | `5 / 5` | `193 / 254` | `8` | `73` | `27` |

## Snapshot evidence

In each slot, follow `SceneSnapshots[].KeyDataPairs` to the last `SGP_` entry and read its `Data` byte array.
The table below uses the stored float and integer and the live counts of the set and map.
The reader skips the unrelated `SavedEpisodeStats` map by its declared size because its keys use a binary struct layout.

| Save | Snapshot index (zero-based) | `BranchRating` | `CurrentCareerRank` | `FinishedHackingLevels` | `SavedShiftStats` |
|---|---:|---:|---:|---:|---:|
| `stage_01` | 19 | 2.423076868057251 | 1 | 1 | 2 |
| `stage_02` | 44 | 3.1878788471221924 | 2 | 4 | 6 |
| `stage_03` | 65 | 4.219630241394043 | 4 | 8 | 9 |
| `stage_04` | 85 | 5.0 | 4 | 8 | 13 |
| `crosscheck_hero` | 86 | 5.0 | 4 | 8 | 13 |

Only the first four rows establish progression. The Hero save is an independent cross-check.
Career rank stays in `progress`. The card rounds the rating for display and shows the shift and hack counts.
An absent property supplies neither a proven field nor a fact. An explicitly stored zero remains valid.
