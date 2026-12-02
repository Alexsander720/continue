# Cult of the Lamb evidence record

Status: proven for three displayed fields. Runtime export authorized by the task
owner. The explicit request to decode local save encryption and export this reader
overrides the generic contribution-only restrictions in AGENTS.md. No DRM or game
process was touched. No real save or personal cult text is included in the patch.

## Five acceptance gates

1. **Format:** passed. Offline inspection of the installed managed assembly shows
   `COTLDataReadWriter<T>` delegates to `MMJsonDataReadWriter<T>`, which stores
   byte 69, a random 16-byte AES key, a 16-byte IV, then AES-128-CBC/PKCS7 ciphertext.
   `Data.Serialization.MPSerialization.options` selects `Lz4BlockArray`. Decrypted
   real payloads start with an array of ext(98) decoded block sizes and binary LZ4
   blocks; the resulting MessagePack metadata is an array of 31 fields. World
   roots contain 1396 fields (1395 in the separate older slot). Stdlib AES passes
   the two-block NIST SP 800-38A F.2.2 vector. Independently encrypted synthetic
   JSON, plain MessagePack and compressed MessagePack fixtures are tested too.
2. **Semantics:** passed. `MetaData` keys 4, 1, 6 are `Day`, `FollowerCount`,
   `PlayTime`. `MetaData.Default` maps these to `DataManager.CurrentDayIndex`,
   `Followers.Count`, `TimeInGame`. `src.UI.InfoCards.SaveInfoCard` displays the
   same fields and constructs a TimeSpan with PlayTime as seconds. DataManager
   keys 422, 1109, 20 independently corroborate them in full world saves.
3. **Progression:** passed on the five ordered, locally supplied copies below.
   The final current copy is identical to the final backup; it is not an
   additional independent change. `alt_slot10` is checked separately, never
   appended to this chronology. These are user-supplied local saves; no download
   or external executable was used. SHA-256 identities are in stages.json.
4. **Source text:** passed for the six available requested game languages, with
   explicit English fallback in Ukrainian UI mode. The installed I2Languages
   object has no Ukrainian language. No Ukrainian game translation is invented.
   Only `UI/Day`, `Inventory/FOLLOWERS`, `UI/Generic/Playtime` are exported, verbatim.
   All seven UI keys are populated in the game table, _labels.json and i18n/.
   The generator records asset/assembly SHA-256 and the fallback. NOTICE.md
   declares the minimal third-party text subset. No names or totals are guessed.
5. **Runtime safety:** bounded metadata-only read; synthetic format/language,
   malformed, truncation, fuzz, size, symlink, real junction, discovery, stdlib
   isolation and sandbox-card tests. See verification.txt for executed results
   and host-specific test-run limitations. Symbolic-link creation is unavailable
   on this Windows host; those two tests remain portable CI checks.

## Independently mapped golden values

| stage | metadata day | metadata followers | metadata seconds | world day | world follower list length | world seconds |
|---|---:|---:|---:|---:|---:|---:|
| stage_01_bak_274 | 499 | 38 | 328307.5625 | 499 | 38 | 328307.53125 |
| stage_02_bak_277 | 500 | 37 | 328480.6875 | 500 | 37 | 328480.6875 |
| stage_03_bak_280 | 500 | 37 | 328482.40625 | 500 | 37 | 328482.40625 |
| stage_04_bak_283 | 500 | 37 | 328504.96875 | 500 | 37 | 328504.96875 |
| stage_99_current_slot0 | 500 | 37 | 328504.96875 | 500 | 37 | 328504.96875 |
| alt_slot10 (separate) | 378 | 24 | 276807.4375 | 378 | 24 | 276844.46875 |

Day and total playtime never decrease within the ordered series. Followers is
explicitly nonmonotonic: it is the current living population, which changes with
recruitment, death and departure. The gate reports its observed 38 -> 37 drop for
human review. Metadata/world playtime can differ because they are written
separately: 0.03125 seconds in stage 1; 37.03125 seconds in the alternate slot.
The card uses the game's metadata consistently, not mixed world values.

Current card: day **500**, followers **37**, play time **91:15:04** (hours:minutes:seconds,
fractional seconds truncated). Place, chapter and objective are unknown/hidden.
There are no denominators. `progress` contains only these three numeric fields.
Personal fields never leave the decoder, appear in card JSON, tests or icons.

## Hidden and excluded fields

- Difficulty is 1 in every stage and the alternate slot: constant, unproven.
- All four base and four NGP dungeon flags, and GameBeaten, are true in every
  stage and the alternate slot: constant, unproven. They cannot prove boss progress.
- StructureCount 64 and DeathCount 256 are constant in the ordered series; their
  differences in another slot do not prove progression in this playthrough.
- PercentageCompleted is 98 throughout the ordered series; no completion fact.
- WinterCount 14 and LambGhostsCount 80 are constant in the ordered series.
- DLCPercentageCompleted (80 -> 82) and RottingFollowerCount (5 -> 4) are decoded
  research candidates, excluded from this export pending separate world-schema
  corroboration. A changing value alone does not establish the full calculation.
- Coins/devotion, difficulty names, current area and quest are not accepted.
- CultName, follower names, arbitrary user text and version strings are excluded.
- Slot 10 has older save version 1.5.16.1000 versus 1.5.25.1049 in the ordered
  series. The installed SaveAndLoad reserves an offset of 10 for base-game backup
  saves, so automatic discovery prefers slots below 10 and never promotes a
  backup-only directory. An explicit file/directory can inspect slot 10.

## Source identity and measured format

Assembly-CSharp.dll SHA-256:
`cd4652d07f6603480ba51e097e91d5ec368bed5d5635174b2f881078d77672c0`.
resources.assets SHA-256:
`06ec3b51629339c967540d3ddd6adc2ad14b19ef7b9125919fedb7e9e0090700`.

The first min(file size, 200 KiB) of encrypted world saves measures 7.9990-7.9992
bits/byte (alternate: 7.9991). Tiny 129-byte encrypted metadata measures only
6.4917-6.6584 bits/byte because the sample is too small for an asymptotic entropy
threshold; this does not make it plaintext. The first byte/header and serializer
code, followed by successful strict decoding, establish the format.

REA's managed inspection hit its representation budget on this assembly. Static
ILSpy inspection was used instead; neither the assembly nor any extracted target
code was executed. Extracted research data and game content stay in the ignored
local stages/cache area and are not part of the contribution.

## Save locations and limits

Windows: `%USERPROFILE%/AppData/LocalLow/Massive Monster/Cult Of The Lamb/saves`.
Steam Deck/Proton: `steamapps/compatdata/1313140/pfx/drive_c/users/steamuser/`
followed by the same AppData path, discovered with `proton_user(APPID)` across
Steam libraries. The directory spelling is corroborated by the game's app.info
and `MMJsonDataReadWriter.GetDirectory()`. No machine-specific paths are stored.
An explicit save directory, its parent, meta_N.mp/json, or existing slot_N.mp/json
is accepted. Only direct metadata and a direct saves/ child are searched; backup
folders are not recursively scanned. Both plain and encrypted legacy JSON, including a UTF-8 BOM, are
supported. The game's .mp file takes precedence over legacy .json in the same slot. Runtime reads no world files and performs no filesystem writes.

A 64 MiB global decode/read ceiling and a stricter 64 KiB metadata ceiling apply.
MessagePack has depth 64 and one million items; decompression has exact declared
sizes and an aggregate output cap. Invalid offsets, UTF-8, lengths, duplicate
map keys, trailing payload, counters, playtime and PKCS7 fail closed. Arbitrary
extension payloads remain inert data; no object construction/deserialization is
executed. All displayed counters are finite and typed; personal strings are never
returned. All path ancestors are checked for symlinks and Windows junctions before
reading, including an lstat reparse-attribute fallback for Python 3.10/3.11. Synthetic icons are original 256x256 RGBA white silhouettes, generated
with generate_icons.py and visually inspected; no installed artwork is copied.

## Reproduction

Generate the three selected terms with `python games/cult_of_the_lamb/tables.py
<game-install> --output plugin/py_modules/ddsaves/data/cult_of_the_lamb.json`.
The generator is stdlib-only and reads the installation without changing it.
Run the commands and see exact outcomes in verification.txt. Local real-stage
unit tests use skipUnless guards, and ordinary CI needs no real saves.
