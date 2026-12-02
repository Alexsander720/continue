# Celeste evidence record

Status: proven and exported to the public runtime by explicit task authorization.
AppID `504230`. No real save or full extracted localization is part of the patch.

## Five acceptance gates

1. **Format:** passed. The staged files are plaintext XML SaveData.
   Entropy below is measured over the first min(file size, 200 KiB). No encryption
   or DRM is bypassed. The parser operates only on bounded in-memory snapshots.
2. **Semantics:** passed. The golden table below was mapped directly from raw
   source fields, independently of reader output. The research blueprint's earlier static inspection of
   `Celeste.SaveData`, `AreaKey` and `Dialog.Time` establishes Int64 TimeSpan ticks,
   Int32 totals, and LastArea ID/Mode attributes. Ten million ticks are one second.
   LastArea resolves only via official AREA entries, with official B/C mode text.
3. **Progression:** passed on 2 ordered stages from one playthrough at
   https://github.com/Chamalomg/Celeste_saves. All displayed totals are nondecreasing and each
   changes. The 3 stages at https://github.com/KeysmashPro/Celeste are checked
   separately; they never extend or inflate the primary proof chronology.
4. **Source text:** passed. Only 11 official area names, JOURNAL_MODE_BSIDE,
   JOURNAL_MODE_CSIDE, STAT_BERRIES and STAT_DEATHS are shipped from the six staged
   official dialog exports. The earlier blueprint records these export identities
   from the installed Steam game; this task selects their exact Cleaned values.
   Ukrainian game strings explicitly reuse English (`_source.fallbacks`). The play
   time label comes from Continue?'s seven-language `_labels.json`, not the game.
   `tables.py` regenerates this minimal subset from a game installation; no full
   archive is emitted. NOTICE.md declares this third-party text subset.
5. **Runtime safety:** passed by synthetic malformed/truncated/oversized,
   duplicate-field, nesting, numeric-type, privacy, symlink/junction, discovery,
   seven-language and read-only tests plus guarded local real-stage goldens.
   Runtime and icon generation use Python stdlib only, no network or subprocess.
   Source file and parent reparse points are rejected, with pinned no-follow
   descriptors on POSIX and identity checks on Windows in `_engines`.

## Independent golden values

| stage | strawberries | deaths | Time ticks | whole seconds | LastArea | entropy bits/byte |
|---|---:|---:|---:|---:|---|---:|
| stage_01_a1d73c4 | 7 | 407 | 70622590000 | 7062 | 3/Normal | 4.7187 |
| stage_02_c2f9a09 | 177 | 16281 | 2136380140000 | 213638 | 7/CSide | 4.7344 |

## Separate cross-check

| stage | strawberries | deaths | Time ticks | whole seconds | LastArea | entropy bits/byte |
|---|---:|---:|---:|---:|---|---:|
| stage_01_65a2cfa | 104 | 13983 | 1836592450000 | 183659 | 10/Normal | 4.7867 |
| stage_02_7de0dcb | 104 | 14557 | 1891717330000 | 189171 | 5/CSide | 4.7742 |
| stage_03_b1603fc | 104 | 15455 | 1973509770000 | 197350 | 10/Normal | 4.8003 |

The primary series is the same save history at commits `a1d73c4` and `c2f9a09`;
LastArea changes from 3/Normal to 7/CSide. Cross-check commits are `65a2cfa`,
`7de0dcb`, `b1603fc`; strawberries stay 104 in this separate series, so it does
not independently prove the strawberry field. Deaths/time and LastArea corroborate
schema and formatting. Names, assists, flags, jumps, dashes, unlocks, golden
berries and all other fields remain excluded; no denominators are displayed.

## Official source SHA-256

| installed relative source | SHA-256 |
|---|---|
| `Content/Dialog/English.txt.export` | `fbaf5007136b2593a8b1ecdb58077c09eb9c0ffeb5a91cb2c50d984fbe288a99` |
| `Content/Dialog/Russian.txt.export` | `02095a0343ac5ce7d34559ccc63f3b043d91b1378a2a48f69abf15a334a84377` |
| `Content/Dialog/German.txt.export` | `95a2a31bad44465b0cf3bc0c3b3e9e9d9186dd9ed87c05fe4eed35e911d85380` |
| `Content/Dialog/Spanish.txt.export` | `a5a086d98a944bab39bf882f16282e5b9da94755b2c4e88329981071170b9cc1` |
| `Content/Dialog/Brazilian Portuguese.txt.export` | `3b46a40d711a5c847e1392d4957ca32fb89e87489dd8291dc809d22f8454ced3` |
| `Content/Dialog/Simplified Chinese.txt.export` | `5daeaa3c84e7946c47d551064b0d66af2c666bae00c032d7b2722f20fbacd497` |

## Save SHA-256 and public provenance

Real public saves were used locally, never committed. Source URLs and stage
identities are also recorded in ignored `stages/SOURCE.md`. Exact identities:

| local relative file | SHA-256 |
|---|---|
| `stages/stage_01_a1d73c4/0.celeste` | `e22f08f756b0a7b82744dccd55fff28b318c4efcb3d6148e0bf14141e9707051` |
| `stages/stage_02_c2f9a09/0.celeste` | `bc7581dc0cdfaa3b0df6a8c73099d5c7d36ad7a9dbd01350bf52470c56335ec4` |
| `stages/crosscheck_keysmash/stage_01_65a2cfa/0.celeste` | `ef32f34978e48be08e0bc2a332b20f5776fdc526266ff5bd3c273eefc726be81` |
| `stages/crosscheck_keysmash/stage_02_7de0dcb/0.celeste` | `532befca5f3ef336bd1d6e90a976db31b3352953005846f96a8590cd607da813` |
| `stages/crosscheck_keysmash/stage_03_b1603fc/0.celeste` | `9fd07edcb62875dcdc59337d865796c690054460710b4bbeac12714acc2aa5aa` |

## Contract and verification

`fact_sources` links stable fact IDs to proven field IDs, as required by the card
contract and unchanged proof gate. `field_sources` records the exact source paths
(`SaveData/...` or `Data/metadata/...`), including LastArea when resolved. Whole
seconds are truncated and displayed as H:MM:SS; names and personal text never
escape. The original 256x256 white RGBA icons are generated at 4x supersampling
from geometric predicates, with no copied artwork.

Run `python tools/run_game_tests.py celeste` and
`python tools/gate/check_cards.py celeste` with these ignored stages present.
See verification.txt for the executed commands, counts and any host skips.
