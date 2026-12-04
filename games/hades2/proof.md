# hades2 evidence record

Status: live public runtime reader; task owner explicitly authorized the shared runtime export and minimal official text subset. Real public saves and full extracted tables remain local and ignored. No game was launched, Steam restarted or processes killed.

## Five acceptance gates

1. **Format:** `SGB1` v18 binary slot header: magic `SGB1` at 0, CRC32 at 4, version `u32` = `18` at 8, internal save timestamp `u64` at 12, location UTF-8 byte length `u32` at 20, location UTF-8 string at 24, followed by five `u32` counters (`runs`, `_unused_meta`, `fear`, `arcana`, `kudos`), `god_mode`/`hell_mode` `u8` flags, and `u32` count of length-prefixed UTF-8 equipped weapon/shrine trait keys. Header read is strictly bounded to `16384` bytes (`os.read(fd, 16384)`). The trailing LZ4-block luabins payload is never decompressed at runtime; offline cross-checks against the decompressed `GameState` (`CompletedRunsCache`, `LifetimeResourcesGained.CosmeticsPoints`, `CurrentRun.Hero.Weapons`) confirmed 100% numeric and weapon identity with the header fields.
2. **Active save precedence:** During a run, `RoomLogic.lua` and `DeathLoopLogic.lua` write `ProfileN_Temp.sav` (`SaveName = "_Temp"`) on room transitions while `ProfileN.sav` holds the last Crossroads checkpoint. `find()` compares the immutable internal `SGB1` `u64` timestamp across `Profile[0-9]+(?:_Temp)?\.sav` so an active mid-run save in Oceanus, Fields of Mourning, or City of Ephyra wins when newer than the Crossroads slot, and the Crossroads slot wins after returning home.
3. **Progression:** Seven ordered commits of ONE public playthrough (`kutan16/saved-game-files`). `runs` increases strictly (`4 -> 15 -> 27 -> 35 -> 44 -> 74 -> 88`), `arcana` increases (`12 -> 18 -> 26 -> 28 -> 29 -> 30 -> 30`, declared `nonmonotonic` when Altar of Ashes cards are unequipped), `kudos` increases (`0 -> 0 -> 0 -> 0 -> 1833 -> 2646 -> 2646`), `fear` varies across runs (`0 -> 0 -> 0 -> 1 -> 0 -> 5 -> 5`, declared `nonmonotonic`), `place` takes four official locations (`Location_Home`, `Location_BiomeG`, `BiomeH_Short`, `BiomeN_Short`), and `weapon_id` takes four Nocturnal Arms (`Staff`, `Axe`, `Dagger`, `Suit`). Duplicate play time is intentionally omitted from card chips.
4. **Source text:** minimal verbatim subset extracted from all **seven** official local `HelpText.<lang>.sjson` files (`en`, `ru`, `uk`, `de`, `es`, `pt-BR`, `zh-CN`), with zero language fallbacks (`_source.fallbacks = {}`). Continue? supplies its own `runs` interface label (`_labels.json`).
5. **Runtime safety:** stdlib only, read-only bounded prefix reads (`<= 16384` bytes), symlink and Windows reparse-point ancestor rejection via `_open_regular` and `_unsafe`. Malformed, truncated, oversized or invalid UTF-8 headers fail closed.

## Golden values

| stage | commit | active file | place (EN / UK) | runs | weapon_id | arcana | fear | kudos |
|---|---|---|---|---:|---|---:|---:|---:|
| `stage_01_runs4` | `f7582d1bb1` | `Profile1.sav` | `The CROSSROADS` / `РОЗДОРІЖЖЯ` | 4 | `Staff` | 12 | 0 | 0 |
| `stage_02_runs15` | `7806702e8b` | `Profile1_Temp.sav` | `OCEANUS` / `ОКЕАН` | 15 | `Axe` | 18 | 0 | 0 |
| `stage_03_runs27` | `e31c29fec3` | `Profile1_Temp.sav` | `The FIELDS` / `ЛАНИ` | 27 | `Dagger` | 26 | 0 | 0 |
| `stage_04_runs35` | `e33780f562` | `Profile1.sav` | `The CROSSROADS` / `РОЗДОРІЖЖЯ` | 35 | `Axe` | 28 | 1 | 0 |
| `stage_05_runs44` | `a8f562800e` | `Profile1.sav` | `The CROSSROADS` / `РОЗДОРІЖЖЯ` | 44 | `Axe` | 29 | 0 | 1833 |
| `stage_06_runs74` | `06d690c470` | `Profile1_Temp.sav` | `EPHYRA` / `ЕФІРА` | 74 | `Suit` | 30 | 5 | 2646 |
| `stage_07_runs88` | `bae1b34ecb` | `Profile1_Temp.sav` | `EPHYRA` / `ЕФІРА` | 88 | `Axe` | 30 | 5 | 2646 |

## Unproven and limits

`god_mode` and `hell_mode` header flags are validated (`0` or `1`) and kept unproven/hidden. First `min(200 KiB, file size)` Shannon entropies across the seven active files are `6.9471`, `6.9294`, `6.9181`, `6.9370`, `6.9134`, `6.8954`, and `6.8905` bits/byte (plain `SGB1` v18 header followed by LZ4-compressed luabins table; runtime reads only the plain header).

## Public save source

https://github.com/kutan16/saved-game-files (`Hades II/Profile1.sav` and `Hades II/Profile1_Temp.sav`).

## Stage SHA-256

- `stages/stage_01_runs4/Profile1.sav`: `ab4974564e714da6a075bf6050c7038f17527fc36375324b452dbc71bd1e4d91`
- `stages/stage_01_runs4/Profile1_Temp.sav`: `8a07f16d8680738f8ab588ee6a557cdc50c7535c0488b31a8e1f6d4ff95ab656`
- `stages/stage_02_runs15/Profile1.sav`: `6580843185d718d80baee2512f148209a33d87cb7aea6e84275bca29b7b19ed2`
- `stages/stage_02_runs15/Profile1_Temp.sav`: `31da37cdd58f63220a6e0854065d8789b6c8ad1624d6cd2dd6ad02b912204a29`
- `stages/stage_03_runs27/Profile1.sav`: `067f8bdedf493731f567767ac8cc1be19897fc5d451a373e491ab5ed22f2b057`
- `stages/stage_03_runs27/Profile1_Temp.sav`: `f2005dc0784b0ddcb7417ab9421b0aa0fb93ddcdb73138c8a87c8cb719f602aa`
- `stages/stage_04_runs35/Profile1.sav`: `dc95867cdf0e09861319fa5e79ef2d7f15c25559f22a81feac8cf93d4cd8f96f`
- `stages/stage_04_runs35/Profile1_Temp.sav`: `69f287d04e4b7b79b8f5dff25186048770cc40b1b43a809e69c4ee05a581628c`
- `stages/stage_05_runs44/Profile1.sav`: `8a777c6bc98f0cee41da64b96ea0d1787d22d65279f01097e4496460d733a824`
- `stages/stage_05_runs44/Profile1_Temp.sav`: `0eb7acab9892ff682263a2a321aff028a0d9d237074450ebd6ae54ef12ca023d`
- `stages/stage_06_runs74/Profile1.sav`: `0d3a1684aba6935ba09241822b1e77be8bc139f15ca0e13dd9dded83350dc13a`
- `stages/stage_06_runs74/Profile1_Temp.sav`: `f3c3e357c4678419f5252fc0957d56c4cd48919235a6e2994a13056d75d487a3`
- `stages/stage_07_runs88/Profile1.sav`: `8d9289ec189c63003fd3e26e98ef36c28c0aca769acea4b72d2ec1cc9cd0f939`
- `stages/stage_07_runs88/Profile1_Temp.sav`: `b509cdb3e43b8950b00ec89ce1dee39c26e348a701dd4c12510e75eaad8203e0`

## Official source SHA-256

- `en` `Content/Game/Text/en/HelpText.en.sjson`: `955a0e05b1072d7d60eadd6240f59133191406078b153805c32ed76900f21e8b`
- `ru` `Content/Game/Text/ru/HelpText.ru.sjson`: `d3d92103a078d634c11ec4fa96334a0d2401c27d0cd9e7eb1960a0fb0ec95358`
- `uk` `Content/Game/Text/uk/HelpText.uk.sjson`: `32ca1bc2fc8eed5eb1d7490daedb049152ed519d8b1c7080c238ed09a559aec3`
- `de` `Content/Game/Text/de/HelpText.de.sjson`: `36dfa8f1539708ee1a95a960f3721df2267ba9b731214b8f785e41c3835b3f1c`
- `es` `Content/Game/Text/es/HelpText.es.sjson`: `4f1b007266882c95b0485b0034ebf10593743b0cae9d8ef8409ea35f8d60c3e4`
- `pt-br` `Content/Game/Text/pt-BR/HelpText.pt-BR.sjson`: `c20844f94750d6d95fa1c9d637120586def606dcc9518f69ea05f3391bbdace7`
- `zh-cn` `Content/Game/Text/zh-CN/HelpText.zh-CN.sjson`: `688bb11c9abd68514e94805ee93ca05473c5b998521670e2eb32930c56415283`

## Discovery and reproduction

`%USERPROFILE%/Saved Games/Hades II/Profile[0-9]*(?:_Temp)?.sav` and its `Saves/` subdirectory. Proton: `proton_user(1145350)` / `Saved Games/Hades II` (and `Saves/`). Backups `.bak*` and `.v.sav` are excluded. Explicit `.sav` file or directory is accepted.

```console
python games/hades2/tables.py "<local Hades II installation>"
python tools/run_game_tests.py hades2
python tools/gate/check_cards.py hades2
```
