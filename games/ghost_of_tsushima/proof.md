# Ghost of Tsushima DIRECTOR'S CUT — Sequential Proof Record

- **AppID:** `2215430`
- **Status:** Proven across 7 chronological stages of an owner playthrough (`stage_01` .. `stage_07`, Sucker Punch save format v334).
- **Format:** Unencrypted little-endian v334 `.sav` container (`<II` `version == 334`, `declared_size == len(file)`), verified by the 4-region table signature (`Izuhara`, `Toyotama`, `Kamiagata`, `Iki`), `SwordKatana` upgrade record, `ArmorAcc1..ArmorAcc6` charm slot records, and the 48-entry inventory table (`Supplies`, `Flowers`). `user.sav` profile settings are excluded.

## Proven Fields

| Stage | `katana_level` | `charm_slots` | `supplies` | `flowers` |
|---|---:|---:|---:|---:|
| `stage_01` | `1` | `2 / 6` | `0` | `0` |
| `stage_02` | `1` | `2 / 6` | `43` | `0` |
| `stage_03` | `1` | `2 / 6` | `289` | `9` |
| `stage_04` | `4` | `3 / 6` | `252` | `26` |
| `stage_05` | `5` | `4 / 6` | `696` | `71` |
| `stage_06` | `6` | `6 / 6` | `937` | `103` |
| `stage_07` | `8` | `6 / 6` | `2074` | `13` |

`supplies` and `flowers` are declared `nonmonotonic` because the player spends them at armorers, swordsmiths, and dye merchants.
