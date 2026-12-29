# TEKKEN 8 evidence ledger

Status: BLOCKED (awaiting 3+ sequential playthrough saves).
`appmanifest_1778820.acf`: AppID 1778820,
install directory `TEKKEN 8`, buildid 26651490.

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
The inspected encryption flags are clear. Oodle-compressed payload
support and official localization layout remain unresolved.

## Save discovery and sample evidence

The earlier search checked the UE project folder and missed the actual
Windows folder under `%LOCALAPPDATA%`
`TEKKEN 8/Saved/SaveGames/<steamid>/`.
The supplied inventory lists 50 saves. All 50 listed sizes were divisible
by 16. The inventory has one global, one avatar customization, five other
customizations, 16 ghosts, 24 game replays, one replay system file and
two storage files. Only the following three files were available as bytes.

| File | Bytes | Complete 16-byte blocks | Prefix entropy (bits/byte) |
| --- | ---: | ---: | ---: |
| global1.sav | 1262288 | 78893 | 7.999092 |
| avatar_customize_save_data1.sav | 416448 | 26028 | 7.999107 |
| customize_save_data_4_1.sav | 80256 | 5016 | 7.997549 |

Entropy covers the first min(size, 200000) bytes. Within each file all
aligned 16-byte blocks were distinct. No byte position in the first 128
bytes matched across all three files. No file contained the ASCII GVAS
marker anywhere. None began with a recognized gzip, zlib, Zstandard or
LZ4 frame header. No common plain header or length field was established.

These measurements support an opaque container hint. Compression, encryption
or another transformation remain possible. Alignment and entropy cannot
identify a cipher, IV, authentication tag, HMAC, padding, payload offset
or inner serialization. No bytes are designated as IV or HMAC. Inspection
stopped at this boundary. The package observations above concern a separate
format and give no evidence for plaintext saves.

## Acceptance status

The directory search covers direct files and one numeric subdirectory level
under both TEKKEN 8 and Polaris, including Proton candidates. Proton paths
were tested synthetically. Discovery shares a 512-entry budget per root.
The hint `opaque_aligned` requires at least 4096 bytes, exact 16-byte alignment,
prefix entropy above 7.8 and no recognized leading signature. These thresholds
are heuristics. `GVAS` remains a synthetic signature case only.

Three sibling samples and the filename inventory yield zero ordered stages,
zero independently observed UI values and zero proven fields. The card stays
empty. Further work requires sequential snapshots from one playthrough, an
authorized readable format and official names. No decryption was attempted.
