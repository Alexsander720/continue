# Dead Cells evidence record

Status: proven and exported to public runtime by explicit task authorization.
Steam AppID: `588650`. This is the 30th public reader. No saves or extracted game
text are shipped. The existing research skeleton was moved in place because the
contribution directory already contained the supplied evidence; scaffolding over
that directory would overwrite it.

## Five acceptance gates

1. **Format: passed.** All seven snapshots have magic `DE AD CE 11`, envelope
   version 1, 40 opaque header bytes, a ten-byte ASCII build date `2018-08-06`,
   LE build number 79, and one zlib stream beginning at byte 59. The first 200 KiB
   entropy measurements below look compressed; successful zlib decompression
   establishes compression, not encryption. There is no encryption or DRM bypass.
   Decompressed content has four LE-u32-length sections; the first is an HXS User
   graph. The other three sections are framed and bounds checked, never interpreted
   as current location. No arbitrary scanning for a magic string or zlib header.
2. **Semantics: passed.** The embedded HXS schema supplies class and field names,
   primitive types and reference relationships. `User.userStats` references
   `UserStats`. Compact integers use one byte, or marker 0x80 + LE signed int32;
   strings and collections use length+1 (zero means null). Embedded schema CRC32
   values match canonical UID-zero schema bytes. Parameterless NpcId constructors
   are consumed as bytes; unknown constructs fail closed. Only a numeric whitelist
   escapes the parser. The golden values below are corroborated by the independently
   encoded first nine UserStats integers, not generated from card output. No game UI
   was launched; these are source-schema semantics, not a claimed visual UI audit.
3. **Progression: passed on seven ordered snapshots.** Runs, lifetime cells earned
   and lifetime gold earned strictly increase in every transition. Profile identity
   equality was checked privately. Every numeric UserStats counter and every
   existing biome/monster cumulative counter is nondecreasing, with no removed
   biome/monster records. No supplied snapshot shows a reset or branch; therefore
   all seven remain in `stages`, with `cross_checks` empty. This establishes a
   consistent forward series from the supplied public history, without inventing
   missing commit IDs or claiming git ancestry was independently recovered.
4. **Source text: passed.** Values are numbers only, with no invented denominator.
   No biome, item, character, chapter, objective or current location is displayed.
   Fact labels are Continue-authored interface translations in `_labels.json` for
   all seven locales. Official six-language CDB/MO tables remain gitignored; the
   retained `tables.py`, `pak_data.py` and `safe_data.py` regenerate them from the
   user's own installation. No new runtime game-text table or NOTICE declaration
   is necessary because no third-party text is shipped. Source-code format reference:
   https://github.com/HeapsIO/hxbit/blob/master/hxbit/Serializer.hx and
   https://github.com/HeapsIO/hxbit/blob/master/hxbit/Macros.hx (PropTypeDesc).
5. **Runtime safety: passed by bounded synthetic and real-stage tests.** Reads
   copy regular files into memory, capped at 8 MiB compressed plus 59 header bytes,
   and 16 MiB decompressed. Schema classes <=128, fields <=256/class, strings <=64 KiB,
   collections <=100000 entries, nesting <=48 and total parse operations <=250000.
   Unknown versions/types, invalid CRCs, truncation, extra streams/sections,
   corrupt zlib, invalid counters, symlinks, junctions and parent traversal fail
   closed. Existing `_engines` pins no-follow parents on POSIX and checks file
   identity/reparse points on Windows. Runtime uses stdlib only, no network,
   subprocess, save writes, game launch or Steam/process changes. New original
   256x256 RGBA silhouette icons use stdlib 4x supersampling, no copied artwork.

## Golden table

Fields in order: `UserStats.runs`, `UserStats.runsCompleted`,
`UserStats.cellsEarned`, `UserStats.goldEarned`, `User.bossRuneActivated`.

| stage | runs | completed | cells earned | gold earned | boss rune activated | entropy bits/byte |
|---|---:|---:|---:|---:|---:|---:|
| stage_01 | 5 | 0 | 164 | 48634 | 0 | 7.9753 |
| stage_02 | 8 | 0 | 282 | 144951 | 0 | 7.9736 |
| stage_03 | 12 | 0 | 501 | 190858 | 0 | 7.9657 |
| stage_04 | 21 | 0 | 785 | 252865 | 0 | 7.9764 |
| stage_05 | 26 | 0 | 947 | 287184 | 0 | 7.9512 |
| stage_06 | 34 | 0 | 1374 | 380998 | 0 | 7.9665 |
| stage_07 | 38 | 0 | 1623 | 450896 | 0 | 7.9630 |

`runs_completed` and `boss_cells` are constant zero and remain unproven/hidden.
The latter raw field is an activation setting; its meaning as acquired boss cells
is not established by these zero-only snapshots. BiomeStat.reached counts are
lifetime visits, not a current-biome pointer. No place is inferred from them.
All other decoded fields and arbitrary strings remain internal and are discarded.

The independently inspected first nine UserStats integers are:

| stage | runs, scoringRuns, runsCompleted, greaterQuantityGold, greaterQuantityCell, teleportation, goldEarned, goldSpent, cellsEarned |
|---|---|
| 01 | 5, 1, 0, 15402, 33, 8, 48634, 34290, 164 |
| 02 | 8, 1, 0, 78174, 34, 26, 144951, 79344, 282 |
| 03 | 12, 1, 0, 78174, 35, 61, 190858, 121428, 501 |
| 04 | 21, 1, 0, 78174, 37, 92, 252865, 172678, 785 |
| 05 | 26, 1, 0, 78174, 37, 112, 287184, 208102, 947 |
| 06 | 34, 1, 0, 78174, 49, 158, 380998, 273440, 1374 |
| 07 | 38, 1, 0, 78174, 49, 187, 450896, 339062, 1623 |

Biome visit vectors (official internal identifiers, not display names), in order
PrisonStart, T_Courtyard, PrisonCourtyard, T_Roof, PrisonRoof, T_Bridge, Bridge,
T_AfterBridge, StiltVillage, T_ClockTower, ClockTower, T_SewerShort, SewerShort,
S_PrisonStart, T_Ossuary, Ossuary (last two absent in stages 01 and 02):

- 01: 5,1,1,1,1,1,1,1,1,1,1,3,3,1
- 02: 8,1,1,2,2,1,1,1,1,1,1,6,6,1
- 03: 12,5,5,4,4,3,3,2,2,1,1,6,6,1,1,1
- 04: 21,12,12,6,6,4,4,2,2,1,1,6,6,1,2,2
- 05: 26,17,17,8,8,4,4,2,2,1,1,6,6,1,2,2
- 06: 34,22,22,12,12,8,8,4,4,3,3,6,6,1,2,2
- 07: 38,26,26,15,15,10,10,6,6,4,4,6,6,1,2,2

## Save SHA-256 and public provenance

Source: https://github.com/Zaphodious/dcsave (user_0.dat history).
Seven snapshots were supplied locally for this task. Commit IDs were not supplied
with the staged files; filenames are local ordinal identities, not commit hashes.
The exact SHA-256 identities below bind this record to the reviewed evidence.
No network scripts or executables were downloaded or executed. Source saves remain
local and ignored. Their profile identifier is compared privately and never recorded.

| relative file | SHA-256 |
|---|---|
| stages/stage_01/user_0.dat | 78839b8afdab7a8b52811d043782f4a43116d35e63df9646134b7d375711e4f4 |
| stages/stage_02/user_0.dat | 13cfa32eedbffd0f6bb45f6ab192f767d7987db597a92de0c74c8453d6d412b8 |
| stages/stage_03/user_0.dat | f4d3d36f377799887ebd1ec2941fa9cf90dd06b87361274da02e43152dad67ee |
| stages/stage_04/user_0.dat | 54cdeaa2f31e501d137b1e67a4188b8d636af71981f2c181a07f91f771ef2895 |
| stages/stage_05/user_0.dat | 05ad2b234c02b311570aa97c6e4327987966989410c0af883bca297a5391615a |
| stages/stage_06/user_0.dat | 841246745a6e755a5b65eaa04d007b921393c3db52f6f6b7e81a93ba8e69fc1f |
| stages/stage_07/user_0.dat | e438bd69768a8c5d6ddc81b2c77e03a87f2a7ea077011dd53345f70100be83b1 |

## SHA-256 provenance

| installed relative source / PAK member | SHA-256 |
|---|---|
| `deadcells.exe` | `6778a6cf685a0f5962dd880af7e7ab6dbd848b5cd32daab6a8a8a6078534a7a1` |
| `ModTools/PAKTool.exe` | `dd2701bec10fe814c7eada1ab9ed5b5d62bf339c9d910ff43ef51a372e35eef3` |
| `res.pak` | `cb8d2b8a3604f34342c432c8f0bfe934f9a8859b49fea2c96db4dbca4495a96d` |
| `lang/main.de.mo` | `4dadbadb4a9fc38eedf4edba425ac9d0cfd04c1dddcd4947ae3d94c9edcbb96e` |
| `data.cdb` | `eab97bde2ab12e22be5c09c8ee7a91d7edd15eb01a800ce345973f62bac582ba` |
| `lang/main.en.mo` | `0f5df6ef36f0c12a62b24bda43bef2e621fdf0c694b70087de27d9b933ee17a3` |
| `lang/main.es-es.mo` | `37194de7a88ab43039d54a69f6784a0c54430aa796ed9a2fa0b25679f5e6f47b` |
| `lang/main.pt.mo` | `49d991a0b39b1223a446c4b669f26fece9fdad28dda4a8112ef7afb00e3f6505` |
| `lang/main.ru.mo` | `d1ccf30fd3e2dbe210fa9529b6889873d60471f80d34e058c8405bdbe829c7af` |
| `lang/main.zh.mo` | `d9f4676c845e6f07d1857103ad346a498be8225517b830a7cd982cb8b70223f1` |



## Verification

See verification.txt for the six required command results. Real-stage tests are
skipUnless guarded for CI where these ignored files are absent. The proof gate
runs all seven local real snapshots; no monotonicity exemption is used.
The runtime source is saved with LF bytes; its icon inventory hash binds those
same canonical bytes on Windows and Linux.
