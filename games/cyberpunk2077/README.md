# Cyberpunk 2077

Steam appid: `1091500`. Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

## Save locations

### Windows
```
%USERPROFILE%\Saved Games\CD Projekt Red\Cyberpunk 2077\<slot>\metadata.9.json
```

### Steam Deck / Proton
```
steamapps/compatdata/1091500/pfx/drive_c/users/steamuser/Saved Games/CD Projekt Red/Cyberpunk 2077/<slot>/metadata.9.json
```

## Save format

Each save slot is a directory containing:
- `metadata.9.json` — plain UTF-8 JSON with save metadata (read by this reader)
- `sav.dat` — binary Red Engine save state (not read; requires WolvenKit)

Field names confirmed from `r6/cache/final.redscripts` binary (SHA-256: `b78043064ae90fb8...`):
`saveVersion`, `gameVersion`, `playTime`, `difficulty`, `lifePath`

## Candidate facts (not yet proven)

| id | description |
|----|-------------|
| `play_time` | total play time in seconds (JSON: `playTime`) |
| `difficulty` | game difficulty (JSON: `difficulty`: Easy/Normal/Hard/VeryHard) |
| `life_path` | character lifepath (JSON: `lifePath`: Nomad/StreetKid/Corpo) |

## Localization

Cyberpunk 2077 text is in RDAR binary archives (`archive/pc/content/lang_*_text.archive`).
These require WolvenKit to extract. `tables.py` is BLOCKED until extraction tools are available.

Languages confirmed installed: `en`, `ru`, `de`, `es-es`, `es-mx`, `pt`, `zh-cn`, `uk`.

## To graduate from BLOCKED

1. Collect 3+ `metadata.9.json` files at different play times from one playthrough.
2. Confirm JSON key names by opening the files in a text editor.
3. Verify `playTime` increases monotonically and matches in-game timer.
4. Add golden tests to `test_reader.py` and move fields to `proven` in `reader.py`.
5. For localization: use WolvenKit to export text archives and implement `tables.py`.
