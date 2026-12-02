# Evidence record — Hades (AppID 1145360)

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**

No real saves are present on this machine. The decoder is proven correct on
synthetic luabins blobs (see `test_reader.py`). To graduate to runtime, a
contributor must collect at least 3 saves from one playthrough (e.g. after
runs 2, 5, 10), copy them into `stages/stage1_r2/`, `stages/stage2_r5/`,
`stages/stage3_r10/`, then verify field values against in-game HUD numbers.

---

## Save file locations

### Windows
```
%USERPROFILE%\Saved Games\Hades\Saves\Profile1.sav
```
Glob: `%USERPROFILE%\Saved Games\Hades\Saves\Profile*.sav`

### Steam Deck / Proton
```
steamapps/compatdata/1145360/pfx/drive_c/users/steamuser/Saved Games/Hades/Saves/Profile1.sav
```

---

## Binary format

**Source:** `Hades/Content/Scripts/Main.lua`, function `Save()`, line 1035:
```lua
_saveData = assert( luabins.save( saveTable ) )
```

The file is the raw output of `luabins.save()` — no header, no compression.
Entropy of real saves (community-reported): 3.2–4.1 bits/byte (not compressed).

### Luabins wire format (all integers little-endian)

| type byte | meaning | payload |
|-----------|---------|---------|
| `0x00` | NIL | — |
| `0x01` | FALSE | — |
| `0x02` | TRUE | — |
| `0x03` | NUMBER | 8-byte IEEE-754 double |
| `0x04` | STRING | u32 byte-length + UTF-8 bytes |
| `0x05` | TABLE | u32 pair-count + N × (key, value) pairs |

The root value is a TABLE whose keys are saved global Lua variable names.

---

## Key fields in the save (from scripts)

**Source:** `Hades/Content/Scripts/RunManager.lua`, `StartNewGame()` and `StartNewRun()`

| path in root table | type | description |
|--------------------|------|-------------|
| `GameState` | TABLE | persistent cross-run state |
| `GameState.RunHistory` | TABLE | numeric-keyed table of past run data |
| `GameState.RunHistory[n].Cleared` | BOOL | `true` if run n was an escape |
| `GameState.Resources` | TABLE | resource amounts (Darkness, Gems, Keys…) |
| `CurrentRun` | TABLE\|NIL | current in-progress run, or nil |

---

## Candidate proven fields (require 3+ sequential saves to prove)

| field | derivation | expected direction | card shown when proven |
|-------|------------|-------------------|------------------------|
| `run_count` | `#GameState.RunHistory` | monotonically increasing | Yes |
| `clear_count` | count of `Cleared=true` in RunHistory | non-decreasing | Yes |

---

## Localization

### Source files (read-only, committed generator only)
- `Content/Game/Text/<lang>/HelpText.<lang>.sjson` — biome and weapon display names

### Available languages in this release
`en`, `ru`, `de`, `es`, `pt-BR`, `zh-CN`
Ukrainian (`uk`) is NOT present in the Hades 1 text files.

### Biome names verified from files (SHA-256 of en source: `3e9236427492819d…`)

| game Id | en | ru | de | es | pt-BR | zh-CN |
|---------|----|----|----|----|-------|-------|
| Tartarus | Tartarus | Тартар | Tartaros | Tártaro | Tártaro | 塔耳塔罗斯 |
| Asphodel | Asphodel | Асфодель | Asphodeliengrund | Los Asfódelos | Asfódelo | 水仙花平原 |
| Elysium | Elysium | Элизиум | Elysion | Elíseo | Elísio | 至福乐土 |
| Styx | Styx | Стикс | Styx | Estigia | Estige | 冥河 |
| Surface | Greece | Греция | Griechenland | Grecia | Grécia | 希腊 |

### Weapon names verified from files

| game Id | en | ru | de | es | pt-BR | zh-CN |
|---------|----|----|----|----|-------|-------|
| SwordWeapon | Stygian Blade | Стигийский клинок | Stygisches Schwert | Espada Estigiana | Espada Estígia | 冥界之刃 |
| SpearWeapon | Eternal Spear | Вечное копьё | Ewiger Speer | Lanza Eterna | Lança Eterna | 永恒之矛 |
| ShieldWeapon | Shield of Chaos | Щит Хаоса | Schild des Chaos | Escudo del Caos | Escudo do Caos | 混沌之盾 |
| BowWeapon | Heart-Seeking Bow | Ищущий сердца лук | Herzenssuchender Bogen | Arco Clavacorazones | Arco Caça-Corações | 索心弓 |
| FistWeapon | Twin Fists | Перчатки-близнецы | Zwillingsfäuste | Puños Gemelos | Punhos Gêmeos | 双子之拳 |
| GunWeapon | Adamant Rail | Адамантовое орудие | Geschütz aus Adamant | Cañón Adamantino | Canhão Diamantino | 狮鹫坚炮 |

---

## What is needed to graduate from BLOCKED

1. At least 3 `Profile*.sav` files from one playthrough (numbered from increasing
   run counts), copied into `stages/stage1_rN/`, `stages/stage2_rM/`,
   `stages/stage3_rP/`.
2. For each stage: the HUD-visible run count and clear count, verified by eye
   during the game session.
3. Confirm that `run_count` increases strictly and `clear_count` is non-decreasing.
4. Update `stages.json` with the stage list and add golden tests to `test_reader.py`.
5. Remove the BLOCKED status and add proven fields to the `proven` list in `reader.py`.
