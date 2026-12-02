# Plague Inc: Evolved evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Inspected 2026-12-02. AppID 246620 (task-supplied).

## Install directory

The task-supplied install directory (`PlagueInc` under `steamapps/common`)
contained only a `ScenarioCreator` subfolder holding `winmm.dll` and
`SmokeAPI.config.json`.  No game executable, `PlagueIncEvolved_Data`
directory, localization assets, PAK files, or app manifest were found.
No `appmanifest_246620.acf` was present in the steamapps directory.

## Binary artifact (OutbreakSettings.data)

The only structured binary file found was
`Steam/userdata/<account>/246620/remote/OutbreakSettings.data` (47 bytes,
Steam Cloud settings file).  This is a **settings** file, not a gameplay save.

Full hex: `0503010200000003050401160000006e635f6c6173745f6d697373696f6e5f78705f626172
           03050401020000002d31`

Parsed structure (all integers little-endian):

| offset | field | value |
|---:|---|---|
| 0–2 | header marker | `05 03 01` |
| 3–6 | record count (uint32) | 2 |
| 7–10 | record 1 type prefix | `03 05 04 01` |
| 11–14 | record 1 string length (uint32) | 22 |
| 15–36 | record 1 string | `nc_last_mission_xp_bar` |
| 37–40 | record 2 type prefix | `03 05 04 01` |
| 41–44 | record 2 string length (uint32) | 2 |
| 45–46 | record 2 string | `-1` |

Interpretation: one key-value pair split as two sequential string records.
The key `nc_last_mission_xp_bar` with value `-1` represents a last-seen XP
bar position in the scenario UI, not a gameplay progression value.

This format is **not decoded in `read()`**.  It is documented here as evidence
of the binary encoding style used by the game.  Whether gameplay saves use the
same format is unknown.

SHA-256 of full 47-byte file:
`aa20b17e2baae040383df538d00b3254d2f918a81d45fa2aff2682427b10b541`
(computed from the read-only source; source file not included in this pack).

## Gameplay save search

Expected Windows save path:
`%USERPROFILE%\AppData\LocalLow\Ndemic Creations\Plague Inc Evolved\`.
The directory exists on this machine but contained only `Player.log`,
`Player-prev.log`, `VideoConfig.txt`, and a Unity analytics sub-folder.
No `.dat`, `.sav`, or `.bin` gameplay saves were found.

## Acceptance status

| evidence | available | decision |
|---|---|---|
| install directory content | ScenarioCreator only | no game executable or data |
| gameplay save files | 0 | no saves found on this machine |
| ordered stages of one playthrough | 0 | awaiting 3+; none collected |
| independent UI values | 0 | no semantic golden values claimed |
| readable save schema | unverified | no samples to inspect |
| official localization source | absent | generator fails closed, no names |
| proven fields / display facts | 0 / 0 | empty card |
| synthetic tests | 38 | safety/bounds/discovery/settings-magic checks |

No game was launched, no file was written, and no Steam process was restarted.
No personal identifier, drive letter, account path, or SteamID is included.
No semantic field is guessed from engine documentation or community saves.
The OutbreakSettings.data file content is reproduced as a hex string; the
source file itself is not committed to this repository.
