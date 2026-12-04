# Crash Bandicoot™ N. Sane Trilogy — Sequential Proof Record

- **AppID:** `731490`
- **Status:** Proven across 5 chronological stages of a single playthrough (`stage_01` .. `stage_05`, Vicarious Visions / Iron Galaxy Alchemy Engine IGB container `0xB400000C`, Summary Table tag `u32 3` at `0x30`).
- **Unencrypted Save & Boundary:** `ALCHEMYXSAVE_<0..11>.sav` / `SAVE_<0..11>.sav` under `userdata/<SteamID3>/731490/remote/` and `%APPDATA%/Crash Bandicoot(TM) N. Sane Trilogy/` store an unencrypted typed key-value Summary Table (`type 0 = int32`, `type 1 = float32`, `type 2 = cstring`). Slots `0..3` map to *Crash Bandicoot*, `4..7` to *Crash Bandicoot 2: Cortex Strikes Back*, and `8..11` to *Crash Bandicoot: Warped*. Candidate selection prefers started slots (`percent_complete > 0` or `previous_level_progression_index >= 0` or non-empty `previous_level_name`) over freshly initialized `0%` slots. Because full archive string tables are not bundled, `place`, `chapter`, and `objective` remain `None` (`unproven`).

## Proven Card Facts & Progression

| Stage | File | `completion` | `crystals` | `gems` | `relics` | `lives` | `previous_progression_index` | `farthest_progression_index` | `level_id` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `stage_01` | `ALCHEMYXSAVE_8.sav` | `0%` | `0` | `0` | `0` | `4` | `-1` | `0` | `""` |
| `stage_02` | `ALCHEMYXSAVE_8.sav` | `1%` | `1` | `0` | `0` | `6` | `1` | `2` | `crash3/l301_toadvillage/l301_toadvillage` |
| `stage_03` | `ALCHEMYXSAVE_8.sav` | `4%` | `2` | `2` | `0` | `14` | `2` | `3` | `crash3/l302_underpressure/l302_underpressure` |
| `stage_04` | `ALCHEMYXSAVE_8.sav` | `10%` | `5` | `4` | `0` | `11` | `6` | `7` | `crash3/bosses/b301_tinytiger/b301_tinytiger` |
| `stage_05` | `ALCHEMYXSAVE_8.sav` | `19%` | `10` | `6` | `1` | `6` | `12` | `13` | `crash3/bosses/b302_dingodile/b302_dingodile` |

## Stage Corpus SHA-256 (`Blubster/nsane-save-editor`)

- `stage_01`: `ALCHEMYXSAVE_8.sav` (`ef885a41518b9e683344796a5d6d6d39cc6630672d9c1d068a706526c209c1b6`)
- `stage_02`: `ALCHEMYXSAVE_8.sav` (`e33e19eb93123ededdc61ce12c05be30b8978c00ddc0da4b42fbf228eee4bad7`)
- `stage_03`: `ALCHEMYXSAVE_8.sav` (`376c817dfc786d0388beb6a07c339a9cf2c07d4090933534a09c72c3aabdaf07`)
- `stage_04`: `ALCHEMYXSAVE_8.sav` (`c771c0784993f38634b4adb63d316b7ab628c8a1b868a09597d851950ab535a0`)
- `stage_05`: `ALCHEMYXSAVE_8.sav` (`804376c9cdf9869578a17dc64d55ac9dc9bc1a7e67e6f7c020d1d18bb0b4ea69`)
