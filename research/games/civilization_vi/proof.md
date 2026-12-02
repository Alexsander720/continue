# Civilization VI evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Inspected 2026-12-02. AppID 289070 (task-supplied).

## Install directory

The task-supplied install directory (the `Sid Meier's Civilization VI`
folder under `steamapps/common`) contained zero files; the directory
exists on disk but holds only the two implicit filesystem entries
(`.` and `..`).  No `appmanifest_289070.acf` was found
in the steamapps directory.  No executable, PAK file, content folder,
localization assets, or app manifest were available for inspection.

## Save file search

The expected Windows save path
`%USERPROFILE%\Documents\My Games\Sid Meier's Civilization VI\Saves\` was
probed; no directory existed there on this machine.  No `.Civ6Save` files
were found under any profile-relative candidate, Steam userdata directory, or
Proton compatdata prefix.

## Format knowledge (unverified without local samples)

Community documentation describes `.Civ6Save` as a custom Firaxis binary
format.  File content and exact magic bytes have not been confirmed from local
samples.  The save location (`Documents\My Games\Sid Meier's Civilization VI\
Saves\`) is cited in multiple community sources and the official support pages;
it is unverified here because no game or save was present.

No magic byte value, compression algorithm, schema layout, or gameplay field
name from community tools is accepted as proven without an inspected local
sample.

## Acceptance status

| evidence | available | decision |
|---|---|---|
| install directory content | empty | no executable, content or manifest found |
| save files | 0 | no .Civ6Save found on this machine |
| ordered stages of one playthrough | 0 | awaiting 3+; none collected |
| independent UI values | 0 | no semantic golden values claimed |
| readable save schema | unverified | no samples to inspect |
| official localization source | absent | generator fails closed, no names |
| proven fields / display facts | 0 / 0 | empty card |
| synthetic tests | 32 | safety/bounds/discovery checks only |

No game was launched, no file was downloaded or written, and no Steam process
was restarted.  Temporary copies used during snapshot tests were removed.
No personal identifier, drive letter, account path, or SteamID is included.
No semantic field is guessed from engine documentation or community saves.
