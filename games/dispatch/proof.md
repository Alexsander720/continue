# Dispatch evidence record

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**. Zero accepted gameplay fields, zero stages, zero display facts.
Awaiting at least three sequential saves of one playthrough and independently
observed values. Installed localization is blocked by encrypted package indexes.

## Scope and method

Inspected 2026-12-02, read-only: the installed Dispatch directory supplied for this
task, its Steam manifest, bounded executable string ranges, and package footers.
Static shell/Python inspection produced the evidence below; these are not REA
Evidence IDs. REA MCP was absent, and the parent investigation reported unavailable
native engines; no setup, download, registration repair, or target execution
was attempted. No game or Steam process was launched or changed.

Artifact paths below are relative to the supplied installation, except the
manifest in its parent Steam `steamapps` directory. Hashes identify this local
build only; a different install must be rechecked.

| Source | Bytes | SHA-256 |
|---|---:|---|
| `appmanifest_2592160.acf` | 889 | `853df6d6558df0773f04d2170aaeff13b1d376f847d75921bee74af63ac8f3db` |
| `Dispatch/Binaries/Win64/Dispatch-Win64-Shipping.exe` | 73869896 | `365637a77d4b74a61d198a9927e3dcd437bf3be2247b96fcbe5c2e851ac14923` |
| `Dispatch/Content/Paks/pakchunk0-WindowsNoEditor.pak` | 485235655 | `a7e0db284e5b34004d71cb40257f866ed176befdd5af2da7883ae44d8bfab3fc` |

The manifest declares appid `2592160`, installdir `Dispatch`, buildid `25637711`,
and installed depot `2592161` manifest `8361180606778870943`. No account identifier
from the manifest is copied into this contribution.

## Engine and save subsystem observations

These are raw file offsets in the executable above, not loaded addresses.
UTF-16LE strings include:

| Offset | Observed literal | What it establishes |
|---|---|---|
| `0x3110260` | `UnrealEngine4` | Native engine identity string |
| `0x330cf78` | `++UE4+Release-4.27` | Engine release branch string |
| `0x32a68f8` | `AdHocSaveGame` | Custom save subsystem identifier |
| `0x32a6950` | `%sSaveGames/%s.sav` | Save filename pattern |
| `0x32a6c20` | `SaveSlot%d` | Slot name format, slot range unknown |
| `0x32a6c46` | `__BACKUP` | Backup-related literal, behavior unverified |
| `0x32a6c58` | `_ERRORBACKUP` | Backup-related literal, behavior unverified |
| `0x32a6cc8` | `/Saved/SaveGames/LocalOnly` | Local-only path suffix |
| `0x32a6d00` | `%s.bak` | Backup filename pattern |
| `0x32a6d10` | `%sSaved/SaveGames/%s.sav` | Save path pattern |
| `0x32a7e98` | `UAdHocSaveGameSubsystem` | Save subsystem class name |
| `0x32a82c0` | `UAdHocSaveGameV1` | Versioned save class name |
| `0x32a8788` | `UAdHocSaveGameV2` | Versioned save class name |
| `0x32a8980` | `UAdHocSaveIndexV1` | Versioned index class name |
| `0x32a8ca8` | `UAdHocSaveIndexV2` | Versioned index class name |

ASCII reflection names in the same bounded region include `SceneSnapshots`
(`0x32a82a0`), `GlobalDataSection` (`0x32a8730`), `LatestSaveSceneId`
(`0x32a8a40`), and `SaveTimeUTC` (`0x32a8a58`). These are schema *candidates*,
not decoded save values and not card fields. Their serialization, field offsets,
types, current save version, meanings, and progression direction are unknown.
The presence of UE save classes does not prove a `GVAS` envelope. No such decoder
is implemented or claimed.

Bounded save-location checks found no Dispatch directory under the local
AppData root, no `Documents/My Games/Dispatch`, no Dispatch-named Saved Games
directory, and no save directory under the supplied Steam library's
`compatdata/2592160/.../AppData/Local/Dispatch/Saved/SaveGames` prefix. This is
not an exhaustive search of all disks/accounts/libraries. Root candidates in the
reader follow environment/common helper paths and remain explicitly unverified.

## Encrypted package boundary

All 20 installed package footers were inspected, without reading package member
payloads or attempting extraction. Each had magic `0x5a6f12e1`, version `11`, and
index-encryption flag `1`. The smallest observed package (`pakchunk18`) is 216959
bytes; the largest (`pakchunk100`) is 8020797750 bytes. These large artifacts are
not loaded into memory: the contribution reads only their last 221 bytes.

Detailed `pakchunk0` observations:

| Field | File offset | Bytes / value |
|---|---:|---|
| Footer start | 485235434 | 221 bytes |
| Encryption flag | 485235450 | `01` |
| Magic | 485235451 | `e1 12 6f 5a` |
| Pak version | 485235455 | 11, little-endian uint32 |
| Index offset | 485235459 | 484207978, little-endian int64 |
| Index size | 485235467 | 239568, little-endian int64 |
| Index-hash slot | 485235475 | 20 bytes; not assumed to hash ciphertext |
| Compression method slots | 485235495 | `Oodle`, `Zlib`, then empty slots |

Footer SHA-256:
`3f0bc5d684f55ecaab2dd9eeaa949f669f14a6c52cb30f67861a3d9c8f9c2449`.

The opaque index byte range `[484207978, 484447546)` has SHA-256
`08f4bd56361568f0baa6709d3430065a558b8092f8499e66b743b241e3b6e58c`.
Its first 200000 bytes have Shannon entropy **7.9989994833252105 bits/byte**.
Entropy alone cannot distinguish compression from encryption; the explicit
footer encryption flag supplies the blocking evidence. Oodle/Zlib method names
do not authorize decrypting an index. No decompression or decryption was tried.

`tables.py` implements only this observed footer layout. It refuses unknown
versions, malformed bounds/flags/compression fields, and encrypted indexes. It
writes no tables. No localization member path, language coverage, chapter name,
character name, collectible total, or official label was established. Thus no
extracted localization is committed and no displayed text is invented.

## Proof decisions and unknowns

| Candidate | Ordered stages | Independent game evidence | Decision |
|---|---:|---|---|
| Chapter / scene / episode | 0 | None | Unproven, hidden; no decoder |
| Choices / played nodes / save metadata | 0 | Reflection names only | Unproven, hidden; no decoder |
| Gameplay totals | 0 | None | Unknown; never invented |
| Display names | 0 | Encrypted localization boundary | Blocked, hidden |

`progress`, `facts`, `proven`, `unproven`, and `fact_sources` remain empty because
no gameplay fields were decoded. Technical byte-count/hash/entropy diagnostics
are explicitly outside progress and never promote a field to proven. Save
ownership, sequence, golden values, envelope, compression/encryption, and slot
precedence remain unknown. No save fixture exists, and no downloaded save was
used. `stages.json` is intentionally empty; synthetic tests cannot populate it.

## Validation

`python tools/run_game_tests.py dispatch`: **47 tests, OK (skipped=1)**. Coverage
includes independent SHA-256/entropy expectations, bounded sampling/file sizes,
copy preservation, exact-size bounded reads without an extra EOF byte, source
growth/shrink and opened-size/mtime changes, malformed/truncated opaque saves,
directory limits, candidate
path discovery, ancestor symlink/reparse rejection, observed pak footer offsets,
all 221 truncated footer lengths, corrupt flags/magic/bounds, encryption refusal,
package handle identity/size/mtime checks, and no-output generator behavior. A real symlink creation test is OS-skipped;
metadata guard tests pass. These are synthetic safety tests, not game proof.

`python games/dispatch/tables.py <installed-pakchunk0> --inspect` reproduces the
footer fields above. Generation exits 1 with:

```text
blocked: encrypted package index; localization extraction stopped
```

`python tools/gate/check_cards.py dispatch` exits 1:

```text
FAIL dispatch: at least two ordered save stages are required
Cards gate: FAILED (1 failures)
```

The gate failure is retained honestly. Do not mark this game ready or integrated
until the requested three or more sequential stages prove changing fields and
unencrypted official data supplies any displayed names.

Final contribution-only checks:

```text
python tools/scan_private.py --root games/dispatch
Private scan: 0 findings
python tools/check_links.py --root games/dispatch
OK: 1 local links across 2 Markdown/HTML files
```
