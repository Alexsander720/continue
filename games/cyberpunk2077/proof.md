# Evidence record — Cyberpunk 2077 (AppID 1091500)

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**

No real saves are present on this machine. The reader is proven correct on
synthetic metadata.9.json objects in `test_reader.py`.

---

## Save file locations

### Windows
```
%USERPROFILE%\Saved Games\CD Projekt Red\Cyberpunk 2077\<slot>\metadata.9.json
%USERPROFILE%\Saved Games\CD Projekt Red\Cyberpunk 2077\<slot>\sav.dat
```
Slot name examples: `ManualSave-0`, `AutoSave-0`, `QuickSave`

### Steam Deck / Proton
```
steamapps/compatdata/1091500/pfx/drive_c/users/steamuser/Saved Games/CD Projekt Red/Cyberpunk 2077/<slot>/metadata.9.json
```

---

## Save format

### metadata.9.json
A plain UTF-8 JSON file, ~1–8 KB. The reader parses only this file.

Field names confirmed in `r6/cache/final.redscripts` binary
(SHA-256: `b78043064ae90fb8...`, file size: 19280419 bytes):

| JSON key | type | binary offset | binary context |
|----------|------|---------------|----------------|
| `saveVersion` | int | 263939 | `\x00saveVersion\x00gameVersion\x00IsSavingLocked;` |
| `gameVersion` | string | 263951 | `\x00saveVersion\x00gameVersion\x00IsSavingLocked;` |
| `playTime` | float | 1784979 | `trackedQuest\x00playTime\x00playthroughTime\x00` |
| `difficulty` | string | 135557 | `eDifficultySelected\x00difficulty\x00LogInitialChoiceLife` |
| `lifePath` | string | 1292223 | `GetLifePath;\x00m_lifePath\x00GetTotalProfExperience;` |

Lifepath enum values confirmed in binary:
- `Nomad` (offset 10685, context: `LifepathNomadVariant`)
- `StreetKid` (offset 10706, context: `LifepathStreetKidVariant`)
- `Corpo` (offset 10664, context: `LifepathCorpoVariant`)

Difficulty enum values confirmed in binary:
- `Easy`, `Normal`, `Hard`, `VeryHard` (inferred from game-visible options;
  the `difficulty` field name is confirmed but enum spelling must be verified
  from an actual save file — marked as candidate until then)

**CAVEAT:** The runtime field names (`saveVersion`, `playTime`, etc.) are
confirmed as identifiers in the game's script binary.  However, the **exact
spelling of these names as JSON keys inside metadata.9.json** can only be
confirmed by examining a real save file.  All fields remain UNPROVEN until
verified with actual saves.

### sav.dat
Binary Red Engine format (`RDAR` magic, version 12).  Not parsed by this reader.
Would require WolvenKit or equivalent tooling.

---

## Localization

Cyberpunk 2077's localized text lives exclusively in RDAR binary archives:
```
archive/pc/content/lang_<xx>_text.archive
```
Available languages (confirmed from installed files):
`en`, `ru`, `de`, `es-es`, `es-mx`, `pt`, `zh-cn`, `uk` (as `lang_ua_text.archive`)

RDAR magic confirmed: `b'RDAR'` (magic bytes 52 44 41 52), version 12.

The RDAR format requires a custom decompressor (WolvenKit/C++) to extract text.
Pure Python stdlib extraction is not supported.  `tables.py` is BLOCKED until
a tool or pre-extracted data is available.

---

## Candidate proven fields (require 3+ sequential saves to prove)

| field | JSON key | expected direction | card shown when proven |
|-------|----------|--------------------|------------------------|
| `play_time` | `playTime` | monotonically increasing | Yes (HH:MM format) |
| `difficulty` | `difficulty` | constant per character | Yes |
| `life_path` | `lifePath` | constant per character | Yes |

---

## What is needed to graduate from BLOCKED

1. At least 3 `metadata.9.json` files from one playthrough at different
   play-time milestones, copied into `stages/stage1/`, `stages/stage2/`,
   `stages/stage3/`.
2. Confirm the actual JSON key names by opening the files with a text editor.
3. Verify `playTime` is in seconds and increases between saves.
4. Verify `lifePath` and `difficulty` values exactly match the enum strings.
5. Add golden tests to `test_reader.py` and move verified fields to `proven`.
6. If localization is needed: use WolvenKit to export text archives to JSON.
