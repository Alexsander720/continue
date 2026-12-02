# Evidence record — Hades II (AppID 1145350)

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**

No real saves are present on this machine. The decoder is proven correct on
synthetic luabins blobs (raw and LZ4-framed) in `test_reader.py`.

---

## Save file locations

### Windows
```
%USERPROFILE%\Saved Games\Hades II\Saves\Profile1.sav
```
Glob: `%USERPROFILE%\Saved Games\Hades II\Saves\Profile*.sav`

### Steam Deck / Proton
```
steamapps/compatdata/1145350/pfx/drive_c/users/steamuser/Saved Games/Hades II/Saves/Profile1.sav
```

---

## Binary format

**Source:** `Hades II/Content/Scripts/SaveLogic.lua`

```lua
-- Save() function, line 244:
assert( savebinary( saveTable ))

-- Load() function, line 272:
local savedValues = eat_true( luabins.load( data ) )
```

`savebinary` is a native C function.  `luabins.load` is the reference Lua
binary deserializer, confirming the on-disk format is luabins.  Community
reports indicate saves may be LZ4-frame compressed.  The reader auto-detects:

1. First 4 bytes == `0x184D2204` → LZ4 frame → decompress → luabins decode.
2. First byte == `0x05` (TABLE) → raw luabins decode.
3. Otherwise → unrecognised, return empty card.

### Luabins wire format (all integers little-endian)

| type byte | meaning | payload |
|-----------|---------|---------|
| `0x00` | NIL | — |
| `0x01` | FALSE | — |
| `0x02` | TRUE | — |
| `0x03` | NUMBER | 8-byte IEEE-754 double |
| `0x04` | STRING | u32 byte-length + UTF-8 bytes |
| `0x05` | TABLE | u32 pair-count + N × (key, value) pairs |

---

## Key fields in the save (from scripts)

**Source:** `Hades II/Content/Scripts/SaveLogic.lua` (GlobalSaveWhitelist) and
`Hades II/Content/Scripts/RunLogic.lua` (GetCompletedRuns, RecordRunStats)

| path in root table | type | description |
|--------------------|------|-------------|
| `GameState` | TABLE | persistent cross-run state |
| `GameState.RunHistory` | TABLE | array of past run data (sequential int keys) |
| `GameState.CompletedRunsCache` | NUMBER | = `#GameState.RunHistory` |
| `GameState.ClearedRunsCache` | NUMBER | total successful clears |
| `GameState.ClearedUnderworldRunsCache` | NUMBER | underworld-only clear count |
| `GameState.ClearedSurfaceRunsCache` | NUMBER | surface-run clear count |

---

## Candidate proven fields (require 3+ sequential saves to prove)

| field | derivation | expected direction | card shown when proven |
|-------|------------|-------------------|------------------------|
| `run_count` | `GameState.CompletedRunsCache` or `#RunHistory` | monotonically increasing | Yes |
| `clear_count` | `GameState.ClearedRunsCache` | non-decreasing | Yes |

---

## Localization

### Source files
- `Content/Game/Text/<lang>/HelpText.<lang>.sjson` — biome and weapon display names

### Available languages in this release (all 7 Continue? targets)
`en`, `ru`, `uk`, `de`, `es`, `pt-BR`, `zh-CN`

### Biome names verified from files

| game Id | en | ru | uk | de | es | pt-BR | zh-CN |
|---------|----|----|----|----|----|----|------|
| BiomeF | Erebus | Эреб | Ереб | Erebos | Érebo | Érebo | 厄瑞玻斯 |
| BiomeG | Oceanus | Океан | Океан | Okeanos | Océano | Oceano | 俄刻阿诺斯 |
| BiomeH | Fields of Mourning | Поля скорби | Скорботні лани | Trauergefilde | Campos del Dolor | Campos da Dor | 哀悼原野 |
| BiomeI | Tartarus | Тартар | Тартар | Tartaros | Tártaro | Tártaro | 塔耳塔罗斯 |
| BiomeN | City of Ephyra | Город Эфира | Місто Ефіра | Totenstadt Ephyra | Ciudad de Éfira | Cidade de Éfira | 埃费拉城 |
| BiomeO | Rift of Thessaly | Фессалийский разлом | Тессалійський розлом | Thessalienschlucht | Fosa de Tesalia | Fenda da Tessália | 色萨利裂谷 |
| BiomeP | Mount Olympus | Гора Олимп | Гора Олімп | Olymp | Monte Olimpo | Monte Olimpo | 奥林匹斯山 |

SHA-256 of en source (first 16 hex): `955a0e05b1072d7d…`

### Weapon names verified from files
Source Id format: `HiddenAspectRevealed_<key>` in HelpText

| game Id | en | ru | uk | de | es | pt-BR | zh-CN |
|---------|----|----|----|----|----|----|------|
| Staff | The Witch's Staff | Колдовской посох | Відьомський посох | Der Hexenstab | La Vara de la Bruja | O Cajado Bruxesco | 女巫之杖 |
| Dagger | The Sister Blades | Парные клинки | Гострі сестри | Die Schwesternklingen | Las Hermanas Afiladas | As Lâminas Gêmeas | 姊妹双刃 |
| Torch | The Umbral Flames | Теневые факелы | Тінисті жеврива | Die Schattenflammen | Las Llamas Sombrías | As Chamas Lúridas | 暗影之炬 |
| Axe | The Moonstone Axe | Лунный топор | Селенітова сокира | Die Mondstein-Axt | El Hacha de Piedraluna | O Machado Lunátreo | 月石之斧 |
| Lob | The Argent Skull | Серебряный череп | Сріблястий череп | Der Silberne Schädel | El Cráneo Argénteo | O Crânio Argênteo | 银白之颅 |
| Suit | The Black Coat | Чёрная броня | Чорні лати | Der Schwarze Mantel | El Manto Negro | O Manto Tetro | 漆黑战衣 |

---

## What is needed to graduate from BLOCKED

1. At least 3 `Profile*.sav` files at different run counts, copied into
   `stages/stage1_rN/`, etc.
2. For each stage: HUD-visible run count and clear count verified during play.
3. If files are LZ4-compressed: measure entropy before decompression (expected
   > 7.8 bits/byte), verify the LZ4 frame magic (`0x184D2204`).
4. If files are raw luabins: measure entropy (expected 3–5 bits/byte).
5. Add golden tests to `test_reader.py` and move fields to `proven` in `reader.py`.
