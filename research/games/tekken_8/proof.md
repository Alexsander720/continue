# TEKKEN 8 evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Inspected 2026-12-02. `appmanifest_1778820.acf`: AppID 1778820,
install directory `TEKKEN 8`, buildid 26651490; manifest LastPlayed non-zero.

## Install directory

Game is installed under `TEKKEN 8/` with the internal UE5 project name `Polaris`.
Relevant layout:
- `Polaris/Binaries/Win64/Polaris-Win64-Shipping.exe`
- `Polaris/Content/Paks/pakchunk0-Windows.pak` and `.utoc`
- `Polaris/Content/Paks/global.utoc`
- `Engine/` (Unreal engine binaries and plugins)

## Package inspection

### pakchunk0-Windows.pak

2,935,284,608 bytes; footer at offset 2,935,284,387; magic `0x5a6f12e1`,
version 11; index offset 2,933,895,903, size 485,882; encrypted-index byte 0;
compression method `Oodle`.

Footer SHA-256:
`57e1fa8a1db42c862e1c2efcb13f8c5f948095262b97af621d0a684360e3798f`.

### pakchunk0-Windows.utoc

929,792 bytes; 144-byte header, IoStore TOC version 5; header_size 144;
directory_index_size 58,032; container_flags `0x09`; encryption bit clear.

Header SHA-256:
`cfc1eff8944b264ad38a41a4657342e3e718e401d419300e513a2515ac751291`.

### global.utoc

707 bytes; 144-byte header, IoStore TOC version 5; directory_index_size 0;
container_flags `0x00`; encryption bit clear.

Header SHA-256:
`68f7b7d7d64b1935bca05239afcfcc8ab2e8cbb92d6102a647b7518406b7da89`.

The IoStore version for this install is **5**, not 6 (which was observed in
Darwin's Paradox).  `tables.py` enforces version 5 and rejects version 6.
The flags interpretation follows Epic's EIoContainerFlags definition.
No encryption is present in the inspected packages; Oodle-compressed payload
support and official localization layout remain unresolved.

## Save file search

The expected Windows save path
`%USERPROFILE%\AppData\Local\Polaris\Saved\SaveGames\` did not exist on this
machine.  No `.sav` files were found under any probed profile path, Steam
userdata directory, or Proton compatdata prefix.  The Steam userdata directory
for AppID 1778820 contained only `remotecache.vdf`.

## Format knowledge (GVAS, unverified without local saves)

TEKKEN 8 uses UE5; save files are UE SaveGame objects in the GVAS format.
The GVAS magic is four bytes: `47 56 41 53` (ASCII `GVAS`).  Known community
save file names include `ProfileSaveData.sav`, `OnlineSettingSaveData.sav`,
and `OfflineSettingSaveData.sav`, but none were confirmed from local samples.
The GVAS property tree structure (save version, engine version, custom format
data, property array) is not decoded; `serialization_verified` is always false.

## Acceptance status

| evidence | available | decision |
|---|---|---|
| install directory | full (Polaris project) | packages inspected, no saves found |
| save files | 0 | no .sav found on this machine |
| ordered stages of one playthrough | 0 | awaiting 3+; none collected |
| independent UI values | 0 | no semantic golden values claimed |
| readable save schema | GVAS magic only | property tree not decoded |
| official localization source | PAK unencrypted | layout unverified; extraction blocked |
| proven fields / display facts | 0 / 0 | empty card |
| synthetic tests | 54 | safety/bounds/discovery/PAK/UTOC checks |

No game was launched, no file was downloaded or written, and no Steam process
was restarted.  No personal identifier, drive letter, account path, or SteamID
is included.  No semantic field is guessed from engine documentation or
community saves.  The LastOwner field from the app manifest is not reproduced.
Only the package footer and UTOC header (bounded, fixed-size sections) were
read; Oodle payload support and full PAK index extraction remain unimplemented.
