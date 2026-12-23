# Cyberpunk 2077 (1091500) - public reader 27

The live card shows level, street cred, finished-quest token count and play time
as H:MM:SS. All four are proven across five sequential metadata snapshots of
one public playthrough; a separate four-stage Patch 2.x Phantom Liberty series
checks level 60 and the Corporate lifepath schema. See proof.md and stages.json.

Windows: `%USERPROFILE%/Saved Games/CD Projekt Red/Cyberpunk 2077/<slot>/metadata.9.json`.
Steam Deck/Proton: `steamapps/compatdata/1091500/pfx/drive_c/users/steamuser/`
followed by the same Saved Games suffix, discovered across Steam libraries.
Accepts an explicit metadata file, slot directory or parent containing slots;
the newest metadata file wins. Never reads `sav.dat` or modifies any save.
The game's own `screenshot.png` in the same slot is named as the save's picture;
`plugin/py_modules/save_picture.py` checks and copies it.

Place/chapter/objective remain null because LocKey text lives in RDAR archives.
Recognized life_path and difficulty field IDs are recorded as unproven, never
displayed. No player/debug strings, quest names or invented totals are returned.
Numeric labels come from Continue?'s own seven-language `_labels.json`.
`tables.py` documents this boundary; no RDAR extraction is attempted.

`python games/cyberpunk2077/generate_icons.py plugin/assets/game_icons/1091500`
produces original white 256x256 RGBA silhouettes using Python stdlib only.
Verify with `python tools/run_game_tests.py cyberpunk2077` and
`python tools/gate/check_cards.py cyberpunk2077` (real stages remain ignored).
