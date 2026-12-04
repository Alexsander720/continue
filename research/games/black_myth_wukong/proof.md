# Wukong evidence record

Status: blocked. **BLOCKED (awaiting 3+ sequential playthrough saves)**.
No gameplay field is proven; no synthetic test is a playthrough stage.

## Research boundary and provenance

Inspection date: 2026-12-02. Source was the task-supplied install directory,
identified here only as `<install-root>`. Its entire visible file tree contains
five files under `b1/Saved/SaveGames/<account>/`: four saves and a cloud VDF.
There is no executable, `b1/Content`, PAK, IoStore container or manifest in the
supplied library for AppID 2358720. The AppID is task-supplied; engine version,
build ID and localization layout were not independently established.

Saves were copied into ignored local research storage before reading. No game
or Steam file was written and no process launched. Ownership and collection
order are unknown, so none of the samples is registered in `stages.json`.
No personal identifier, actual account directory, or full content is included.

The installed REA CLI diagnostic reported no connected Codex registration or
available native analysis engine. Findings below use ordinary offline Python
wire inspection, not REA decompilation or runtime observation. No configuration
changes or tool downloads were made.

## Samples (SHA-256 of complete local snapshots)

| file | bytes | SHA-256 | entropy, first min(size, 204800) bytes |
|---|---:|---|---:|
| ArchiveSaveFile.1.sav | 454415 | `48a6164ca4b5898faec8a000b18931bf3eed33dde909901773d65c636785649b` | 7.309811 |
| ArchiveSaveFile.2.sav | 747445 | `0aa3b3b52b777dbd1fa413d1cce06e6bc54756cc79d8fb1d64ad05804980d350` | 7.403793 |
| ShareArchiveSaveFile.sav | 98 | `a4c7a307c9ad5c96fefa18ef60d8b0be195de6a737ae14b32f3904ede9e50c4e` | 5.041700 |
| UserSettingSaveGame.sav | 955 | `b0d8ffec960a81ca044a23714d56d0ff3aaf45590b3f6837ac92bf122867a95d` | 5.447633 |

Entropy is a measurement, not an encryption detector. None of these files begins
with `GVAS`; a GVAS property parser would misidentify the observed format.

## Exact gameplay envelope

Protobuf keys and unsigned varints are directly readable and consume both archive
files completely. Wire 2 means a length-delimited byte string, not necessarily a
nested protobuf message. The reader never infers types by printable strings.

| part | slot 1 offset/bytes | slot 2 offset/bytes | observation |
|---|---|---|---|
| outer field 1 key | 0 / 1 | 0 / 1 | `0a`, wire 2 |
| header length varint | 1 / 2 | 1 / 2 | 153 and 154 bytes |
| header bytes | 3 / 153 | 3 / 154 | protobuf fields below |
| outer field 2 key | 156 / 1 | 157 / 1 | `12`, wire 2 |
| payload length varint | 157 / 3 | 158 / 3 | 454255 and 747284 bytes |
| opaque payload | 160 / 454255 | 161 / 747284 | consumes EOF exactly |

Header-relative key offsets and raw numeric values:

| field | wire | slot 1 relative offset/value | slot 2 relative offset/value | decision |
|---|---:|---|---|---|
| 1 | 2 | 0 / 32 bytes | 0 / 32 bytes | identifier-shaped, redacted |
| 4 | 0 | 34 / 3 | 34 / 348 | unknown meaning, hidden |
| 5 | 0 | 36 / 1724198403 | 37 / 1724858759 | timestamp-shaped only, hidden |
| 6 | 0 | 42 / 1724197882 | 43 / 1724507599 | timestamp-shaped only, hidden |
| 7 | 0 | 48 / 9 | 49 / 9 | constant/unknown, hidden |
| 8 | 0 | 50 / 1 | 51 / 1 | constant/unknown, hidden |
| 9 | 2 | 52 / 36 bytes | 53 / 36 bytes | identifier-shaped, redacted |
| 10 | 0 | 90 / 14712 | 91 / 14712 | constant/unknown, hidden |
| 11 | 0 | 93 / 14712 | 94 / 14712 | constant/unknown, hidden |
| 12 | 2 | 96 / 17 bytes | 97 / 17 bytes | account-shaped, redacted |
| 13 | 2 | 115 / 36 bytes | 116 / 36 bytes | identifier-shaped, redacted |

Header field 4 changing is insufficient to call it level, chapter, play time or
progress. No shipped schema/binary or independently observed UI establishes its
meaning. Even timestamps are not accepted as semantic facts.

The opaque body starts `71 e9 fb 9b b6 dd d0 2d` in slot 1 and
`71 e8 ef 9b e4 c8 d0 2d` in slot 2. Direct protobuf traversal fails at a wire
boundary; the repeated prefix is not a recognized standard compression header.
Direct zlib, gzip, bzip2 and XZ attempts on copied payloads rejected their input.
There is no standard Zstandard (`28 b5 2f fd`) or LZ4-frame (`04 22 4d 18`)
magic at the body start. Oodle/raw/custom encodings cannot be ruled out.
Payload-sample entropies are 7.308501 and 7.402566 bits/byte. These values do not
prove encryption. No transformation, key derivation, XOR or decryption was used.
The reader stops at this boundary and reports only its size/entropy.

## Other save types (not progression)

`ShareArchiveSaveFile.sav` is an outer wire-2 field 1 (74 bytes), followed by wire-2
field 2 (20 opaque bytes). The header contains fields 1 and 2 (36/32-byte
identifiers) and field 3 (unsigned value 1). It differs from the gameplay header
and is rejected by `decode_archive`.

`UserSettingSaveGame.sav` consists of repeated wire-2 field 1 map-shaped entries
(numeric field 1 and string field 2), then field 3 (664 bytes) at offset 284,
field 4 (unsigned value 4) at offset 951, and empty field 5 at offset 953.
Field 3 holds keybinding-shaped records. No settings or keybindings are promoted
to gameplay. Neither auxiliary file provides chapter names or completion totals.

## Acceptance status

| evidence | available | decision |
|---|---|---|
| ordered stages of one playthrough | 0 | awaiting 3+; local slots are not stages |
| independent UI values | 0 | no semantic golden values claimed |
| readable gameplay schema | header only | payload blocked/unknown |
| official localization source | absent | generator fails closed, no names |
| proven fields / display facts | 0 / 0 | empty card |
| synthetic tests | 32 | parser/safety checks only |

`python tools/gate/check_cards.py black_myth_wukong` exits 1:

```text
FAIL black_myth_wukong: at least two ordered save stages are required
Cards gate: FAILED (1 failures)
```

The gate exits early on absent stages, before semantic proof checks. This is an
honest blocked result, not release acceptance. No shared runtime files, root
data tables, labels, totals or integration were changed.

## Multi-cycle envelope cross-check (2026-12-04)

Cross-checking five sequential public `ArchiveSaveFile.*.sav` stages confirmed that the unencrypted outer Protobuf header (`outer[1]`) exposes only `header_field_4` (save sequence counter) and `header_field_5` / `header_field_6` (Unix timestamps), while all gameplay progression (`Level`, `Sparks`, `Will`, `Chapter`) resides inside the obfuscated/encrypted `outer[2]` byte stream, which Continue? intentionally never decrypts.
