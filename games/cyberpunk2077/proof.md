# Cyberpunk 2077 evidence record

Status: proven and exported to the public runtime by explicit task authorization.
AppID `1091500`. No real save or full extracted localization is part of the patch.

## Five acceptance gates

1. **Format:** passed. The staged files are plaintext JSON Data/metadata.
   Entropy below is measured over the first min(file size, 200 KiB). No encryption
   or DRM is bypassed. The parser operates only on bounded in-memory snapshots.
2. **Semantics:** passed. The golden table below was mapped directly from raw
   source fields, independently of reader output. The actual metadata wrapper is
   `Data/metadata`; level/streetCred are JSON numbers, playTime is elapsed seconds,
   and finishedQuests is a whitespace-separated token list. The fact counts tokens,
   not quest names, percent completion, unique quests or an invented denominator.
3. **Progression:** passed on 5 ordered stages from one playthrough at
   https://github.com/ostkk/cyberpunk-2077-save. All displayed totals are nondecreasing and each
   changes. The 4 stages at https://github.com/riggs249/cyberpunk2077-save-file are checked
   separately; they never extend or inflate the primary proof chronology.
4. **Source text:** passed. Only Continue?'s own seven-language `_labels.json`
   labels are used. Place, chapter and objective remain null: metadata LocKey keys
   require localized text in RDAR archives, which this reader does not decode.
   No game-specific translation or total is invented.
5. **Runtime safety:** passed by synthetic malformed/truncated/oversized,
   duplicate-field, nesting, numeric-type, privacy, symlink/junction, discovery,
   seven-language and read-only tests plus guarded local real-stage goldens.
   Runtime and icon generation use Python stdlib only, no network or subprocess.
   Source file and parent reparse points are rejected, with pinned no-follow
   descriptors on POSIX and identity checks on Windows in `_engines`.

## Independent golden values

| stage | level | streetCred | finishedQuests tokens | playTime seconds | whole seconds | entropy bits/byte |
|---|---:|---:|---:|---:|---:|---:|
| stage_01 | 20 | 35 | 36 | 72930.3364244 | 72930 | 4.5486 |
| stage_02 | 31 | 50 | 108 | 123263.2429342 | 123263 | 4.6630 |
| stage_03 | 36 | 50 | 129 | 161597.8639621 | 161597 | 4.6796 |
| stage_04 | 43 | 50 | 194 | 194962.3835021 | 194962 | 4.7185 |
| stage_05 | 50 | 50 | 264 | 213295.0749163 | 213295 | 4.7233 |

## Separate cross-check

| stage | level | streetCred | finishedQuests tokens | playTime seconds | whole seconds | entropy bits/byte |
|---|---:|---:|---:|---:|---:|---:|
| stage_01 | 60 | 50 | 197 | 304995.6467756 | 304995 | 4.4968 |
| stage_02 | 60 | 50 | 198 | 307037.0470044 | 307037 | 4.4970 |
| stage_03 | 60 | 50 | 199 | 308365.4529733 | 308365 | 4.4910 |
| stage_04 | 60 | 50 | 200 | 309577.4385568 | 309577 | 4.4954 |

All five primary stages have playthroughID `5fd225bc61b9d872`.
Patch 2.x / Phantom Liberty cross-check stages have ID `658403f3d7fb0ab7`, level
60 and Corporate lifepath; quest token counts 197 -> 200 and time increase.
Primary lifePath is StreetKid throughout; difficulty changes Easy -> Story, but
neither is accepted as displayed progress. Recognized enum fields are listed by
field ID in `unproven`; enum values and arbitrary strings are never returned.
The reader never opens `sav.dat`. No max-level or street-cred total is assumed.

## Save SHA-256 and public provenance

Real public saves were used locally, never committed. Source URLs and stage
identities are also recorded in ignored `stages/SOURCE.md`. Exact identities:

| local relative file | SHA-256 |
|---|---|
| `stages/stage_01/metadata.9.json` | `48236ccbd39249dab2d2c72cb808224ce3dedfcff3b8fce002b3ea940e4745c7` |
| `stages/stage_02/metadata.9.json` | `4c6d32f08c321e49be03cabdec9aae0062dc1e65b4e413f3c9c475a305799a36` |
| `stages/stage_03/metadata.9.json` | `ff60e85fbff6081a8568ba700a660e12ef478db33a0f65a01ff58586378f4979` |
| `stages/stage_04/metadata.9.json` | `5869f1c46a605bc8a36f74b7ae7719c50134204c839a2ea033777ef0b689ffd8` |
| `stages/stage_05/metadata.9.json` | `21e1f667fb0dbefc002441b25b9d90a917cf5950e273f105f128cac8b56f4c57` |
| `stages/crosscheck_riggs249/stage_01/metadata.9.json` | `f56788989893acb47d5f40948bf9ba446c9851759c6997466ab0c88cdae35e73` |
| `stages/crosscheck_riggs249/stage_02/metadata.9.json` | `13af967a032310b90c22540d5b24ca62475fb23447a564c3c953d8e44575c0c3` |
| `stages/crosscheck_riggs249/stage_03/metadata.9.json` | `8184841ccaefa4a2e28d3da6257c50a19e9551ff6cff50b6485b94087272df1a` |
| `stages/crosscheck_riggs249/stage_04/metadata.9.json` | `eee13d363cb1feda6449fce0bb49b84cd98573855b33126963e6e9ee0d126ab1` |

## Contract and verification

`fact_sources` links stable fact IDs to proven field IDs, as required by the card
contract and unchanged proof gate. `field_sources` records the exact source paths
(`SaveData/...` or `Data/metadata/...`), including LastArea when resolved. Whole
seconds are truncated and displayed as H:MM:SS; names and personal text never
escape. The original 256x256 white RGBA icons are generated at 4x supersampling
from geometric predicates, with no copied artwork.

Run `python tools/run_game_tests.py cyberpunk2077` and
`python tools/gate/check_cards.py cyberpunk2077` with these ignored stages present.
See verification.txt for the executed commands, counts and any host skips.
