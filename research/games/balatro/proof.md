# Balatro evidence record

Steam AppID: `2379780`. Installed executable ZIP and owner-provided stage only.

## Proof decision and card behavior

Status = **BLOCKED (awaiting 3+ sequential playthrough saves)**.
No fields are proven on sequential stages. Synthetic tests prove parser behavior,
not game progress. `facts`, `proven`, and `fact_sources` stay empty; `place`,
`chapter`, and `objective` stay null in every language. The reader never promotes
fields based on file count, plausible values, or language-table availability.
No release/plugin registration has been changed.

## Safety and reproduction

The parser takes a bounded immutable in-memory snapshot before decoding. It does
not modify saves, game content, or Steam files. Input is capped at 64 MiB; links,
reparse points and traversal are rejected by the existing bounded engine helpers.
No game was launched and no Steam/game process was stopped. Generated tables live
only in ignored `data/`; research working copies live in ignored repository cache.
No saves, extracted assets or localization tables are contribution source files.

## Format and field evidence

`engine/string_packer.lua` in the installed executable ZIP declares
`STR_PACK`, `get_compressed`, and `compress_and_save`. The game writes `return`
plus literal Lua tables, compressed using `love.data.compress` with `deflate`.
`get_compressed` also accepts legacy uncompressed `return` data. The decoder
uses raw DEFLATE (`wbits=-15`) and a bounded, non-executing Lua literal parser.
It rejects calls, functions, expressions, duplicate keys, trailing bytes,
non-finite numbers, incomplete streams and excessive expansion/depth/nodes.
No Lua interpreter, eval, loadstring, or class deserialization is used.

`game.lua:Game:load_profile` declares `career_stats` (20 selected counters),
`high_scores` (9 selected `amt` paths), and `challenge_progress.completed`.
The exact allowlists are in `reader.py`; the `name` and `label` strings are
intentionally never included in output. `Game:init_item_prototypes` reads
`meta.jkr` with `unlocked`, `discovered`, and `alerted` boolean maps. Derived
counts count true entries only; they have no invented denominators.
Settings' numeric `profile` selects a profile directory; profiles are never
merged. Full settings, profile display names and display-device strings are
never returned. A multi-file read is not an atomic snapshot of a running game.

## Owner stage (local, never committed)

Available sequential stages: **1**, stored at `stages/stage_01_owner/`.
This is a single owner-provided snapshot, not three stages. Independent raw Lua
literal checks (not values generated from `reader.read`) establish:

| raw path / derived count | single snapshot | proof decision |
|---|---:|---|
| `career_stats.c_wins` | 30 | unproven |
| `career_stats.c_losses` | 515 | unproven |
| `career_stats.c_rounds` | 4522 | unproven |
| `career_stats.c_hands_played` | 10231 | unproven |
| `meta.unlocked_count` | 199 | unproven |
| `meta.discovered_count` | 349 | unproven |
| `meta.alerted_count` | 341 | unproven |

All three files successfully decompress with raw DEFLATE. Entropy on each full
file (each under 200 KiB) is approximately 7.970, 7.946, and 7.764 bits/byte for
profile, meta, settings respectively: compression, not evidence of encryption.
The optional owner tests verify exact source hashes and raw literals. In CI
without ignored files, three owner tests skip; synthetic tests remain active.

## Save paths and discovery

The staged layout is verbatim: `settings.jkr`, `1/profile.jkr`, `1/meta.jkr`.
`Game:load_profile` constructs `<profile>/profile.jkr` within LOVE's save root;
`game.lua` constructs `<profile>/meta.jkr`. The installed machine has an existing
`%APPDATA%/Balatro` root (existence only checked; no personal identity retained).
The contribution uses this observed Windows root and the portable Proton
expansion `steamapps/compatdata/2379780/pfx/drive_c/users/steamuser/` followed by
`AppData/Roaming/Balatro`. Prefixes come from `ddsaves._common.proton_user`.
The Proton path is a convention-based expansion of the verified Windows path,
not an observed Deck save. A native Linux build/path was not inspected and is
not asserted. Explicit root/profile/file inputs work without installation.

## Official localization

The executable is an ordinary ZIP with readable Lua source; it is never executed.
`tables.py` extracts official object `name` values and short `misc` strings from
`localization/en-us.lua`, `ru.lua`, `de.lua`, `es_ES.lua`, `pt_BR.lua`, `zh_CN.lua`.
These cover **en, ru, de, es, pt-br, zh-cn**. Ukrainian is absent; it is not
invented or replaced with another language. Both container and member digests
are recorded in every generated table. Reproduce with
`python games/balatro/tables.py GAME_FILES`.

## SHA-256 provenance

| installed relative source / local stage | SHA-256 |
|---|---|
| `Balatro.exe` | `0d75fe164accf3312734d4b37ac98788dd15f0b8e4f9bb8b7f90c4e59de93f47` |
| `stages/stage_01_owner/1/meta.jkr` | `7999c4d8f5c2fb09db4c238a6bedde662afd3313b0e8861db6a45b42d47961e6` |
| `stages/stage_01_owner/1/profile.jkr` | `39ac7baa58b620e72dee7188dc374a827710ddb589d8a94a3b7a9ad4517d3b10` |
| `stages/stage_01_owner/settings.jkr` | `6ea76cc2b2e1ccfef664e0be3f8fb6cab341d37dfe79474721136db77dfbb454` |

The precise source Lua member hashes follow (hashed uncompressed ZIP bytes):

| ZIP member | SHA-256 |
|---|---|
| `engine/string_packer.lua` | `22619851b2c8def8114ebe50aacddc7d2bc47d258b2b1d885eb270e2661a72b4` |
| `game.lua` | `bbc67bd3fbadd1ea3f3f0aba07ef8596118d89ff1e9758718f9e17c07a96e912` |
| `localization/en-us.lua` | `a346c3ffbb39886694868b832c7d748e156a78740446ce3f7fd9bcdbf90a1b98` |
| `localization/ru.lua` | `534d69a96ef79f8a7049cd061467f889b7274a6b3a42dfe1c01dc9950efb4975` |
| `localization/de.lua` | `8e7648cd479182b9cb0dbb85319ba9a2e0629d69c1fb725b301ccdb626aaa6a6` |
| `localization/es_ES.lua` | `98a18d2e15ed30cda13b163b28a7204073f3d2403793e4e8a5a5d20ceb096f28` |
| `localization/pt_BR.lua` | `bd8bdcd78da377f28a8d54cdbbc0ed11455ca731b067bf79ae550a9d00048bd2` |
| `localization/zh_CN.lua` | `25ff2917331e5f3252bbf789d81cbd64d5fe71982c59a3208de98d20d626265c` |

## Gate

`python tools/gate/check_cards.py balatro` must fail with
`balatro: at least two ordered save stages are required`.
Adding copies or synthetic fixtures to stages.json would falsify the proof.
