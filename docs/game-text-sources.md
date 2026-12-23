# Installed reader localization audit

Audit date: 2026-12-02. Sources were read only from the two installed Steam
libraries supplied for this task. Installation directories alone do not prove
that a game's base files are still present. No game, Steam process, save, or
installed file was modified. No encryption was encountered in the assets used.

Only existing public card keys were extended. No complete localization archive
is included. Runtime readers still require only the standard library.

| Game | Source / result |
| --- | --- |
| Alan Wake | `localization/{de,es}/ep999-{000,002,003}-{de,es}.{bin,rmdp}`, `locale/{de,es}/string_table.bin`. Added `de` and `es` to 24 episode/level leaves (`episodes.json`) and 9 collectible labels (`collectibles.json`). Existing `en`/`ru` retained; `uk`, `pt-br`, and `zh-cn` fall back to English (no official `uk`/`pt-br`/`zh-cn` Simplified Chinese archive present). |
| Inscryption | `Inscryption_Data/resources.assets`, TextAsset CSVs. Added `de`, `es`, `pt-br`, `zh-cn` to 287 existing leaves: cards, challenges, statistics, mode and regions. Existing `en`/`ru` retained. No Ukrainian TextAsset; `uk` falls back to English. One existing unlocalized internal card keeps its English fallback. |
| Sally Face | `Sally Face_Data/resources.assets`, serialized SpeechManager and its language list. Added `de`, `es`, `pt-br`, `zh-cn` to 171 leaves: five episodes, objectives, inventory, and matching achievement text. No Ukrainian language; `uk` falls back to English. |
| SILENT HILL 2 | `SHProto/Content/Paks/SHProto-Windows.pak`, `SHProto/Content/Localization/Game/{de,es-ES,pt-BR,zh-Hans}/Game.locres`. Added `de`, `es`, `pt-br`, `zh-cn`; retained existing `en`, `ru`, `uk`. Missing individual official entries use English. |
| Marvel's Spider-Man 2 | `toc` and the LZ4-compressed DSAR archive `d/localization`, asset `0xbe55d94f171bf8de`. Added `de`, `es`, `pt-br`, `zh-cn` to 364 existing mission, objective, district and difficulty leaves across three tables. No Ukrainian resource; `uk` falls back to English. |
| Slay the Spire | Installed; existing table already supports all seven target languages. No change. |
| Expedition 33 | Only Russian patch PAK/IoStore files remain; base multilingual PAK is absent. No upgrade. |
| It Takes Two | Only Russian text/audio patch PAKs remain; base multilingual archives are absent. No upgrade. |
| Until Dawn | Directory contains leftover screenshots/logs, no `Bates-Windows.pak` or localization assets. No upgrade. |
| REANIMAL | Directory contains configuration/loader leftovers, no game PAK or localization assets. No upgrade. |
| Life is Strange 2 | Directory contains only an install VDF; episode localization PAKs are absent. No upgrade. |
| Fran Bow (added 2026-12-23) | `Fran Bow_Data/globalgamemanagers` (scene list) and `resources.assets` (Adventure Creator inventory and speech managers), Steam build 11189293. Seven chapters and 139 things in `en`, `ru`, `de`, `es`, `pt-br`; the game has no Ukrainian or Chinese text, so both fall back to English. |
| God of War Ragnarök | Installed `exec/wad/pc_le/r_lang_*.wad` includes English, Russian, German, Spanish, Brazilian Portuguese and Simplified Chinese, but no Ukrainian WAD. The public reader has no runtime JSON table: it reads the title from the save header and uses existing inline panel labels. Adding a new table and save-title-ID lookup would be a separate reader feature; no new game strings were invented here. |

The remaining public inventory readers had no matching base installation in
either library during the initial sweep: Hollow Knight, Undertale, Little Nightmares (including
the alternate app ID), NieR:Automata, Little Nightmares II, Hogwarts Legacy,
Uncharted: Legacy of Thieves, Nine Sols, Life is Strange: Double Exposure,
Horizon Forbidden West, The Last of Us Part II, and Graveyard Keeper 2.
Hollow Knight Silksong is a different game and was not used as Hollow Knight data.

## Extraction and fallback details

Each added display leaf has a `_source.i18n` pointer to the localization key,
TextAsset CSV ID, or SpeechManager offset and language. `_source.resources`
records relative installed paths and SHA-256 hashes of both containers and
extracted localization resources. Spider-Man's TOC spans identify locales;
German, Spanish and Brazilian Portuguese IDs also match the named soundbank
archive locale bytes. Simplified Chinese is locale 21, distinct from Traditional
Chinese at locale 22; the installed English localization names both scripts.

Inscryption region names are exact substrings of the game's color-highlighted
dialogue spans, excluding their terminal period. Case and grammatical form are
preserved: there is no capitalization or nominative-form translation. Existing
English/Russian names are unchanged.

SILENT HILL 2 combines building and save-point strings on its card. New
`place_parts` leaves retain each localization string verbatim; the reader joins
them at display time. The original English/Russian/Ukrainian combined names are
unchanged. Photos and auxiliary UI with no upgraded official table entry use
their existing English fallback outside Russian.

Sally Face's Steam achievement text does not always exactly match its
SpeechManager. Two achievement titles and 18 descriptions retain English
fallback outside Russian. Goal `5841` contains Russian text in every shipped
language cell, including English. Goal `4343` has the identical Russian wording
and a valid bilingual goal record; its source translations repair that corrupt
alias. This is recorded in `_source.goal_aliases`, without translating text.

`_common.select` uses English for an explicitly unknown locale and keeps Russian
as the unset default. The legacy `_common.lang()` invalid-code behavior remains
unchanged. Sally Face and SILENT HILL 2 no longer route every non-English locale
through Russian auxiliary text. Both edited readers use LF line endings.
The SILENT HILL 2 hash in `tests/pc/r14_reader_icons.json` is updated; that existing
inventory has no Sally Face entry.

## Reproduce from an installed copy

Install authoring-only dependencies `UnityPy`, `pyooz` (module `ooz`), and `lz4`
in your extraction environment. Pass the root directory of your own game:

```console
python tools/refresh_reader_i18n.py alan_wake --game-root <game-directory> --write
python tools/refresh_reader_i18n.py inscryption --game-root <game-directory> --write
python tools/refresh_reader_i18n.py sally_face --game-root <game-directory> --write
python tools/refresh_reader_i18n.py silent_hill_2 --game-root <game-directory> --write
python tools/refresh_reader_i18n.py spider_man_2 --game-root <game-directory> --write
```

Omit `--write` to verify without writing. A repeat extraction should add zero
leaves; conflicting existing translations are an error. PAK directory/member
hashes are verified, and encrypted indexes/members are refused. All output paths
are fixed to this checkout's selected public tables, never the game directory.

The new `tests/pc/test_readers_7lang_i18n.py` checks every upgraded leaf in all
seven languages, source metadata, unknown/missing-locale fallback, cache-safe
locale switching, real display paths in all four readers, and Cyrillic leakage
in English, German, Spanish, Brazilian Portuguese and Simplified Chinese.
The integration inputs are synthetic; existing save-proof claims are unchanged.
The contribution proof gate is for `games/<slug>` additions and does not apply
to these existing public runtime-table updates.
