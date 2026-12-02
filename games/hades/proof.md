# hades evidence record

Status: live public runtime reader; task owner explicitly authorized the shared runtime export and minimal official text subset. Real public saves and full extracted tables remain local and ignored. No game was launched, Steam restarted or processes killed. No commits or pushes.

## Five acceptance gates

1. **Format:** SGB1 v16: magic at 0, checksum at 4 (not authenticated by this header-only reader), version u32 at 8, timestamp u64 at 12, location UTF-8 byte length u32 at 20, location at 24, then runs/active_meta_points/active_shrine_points u32 and god_mode/hell_mode u8. Header read is capped at 4096 bytes. The compressed Lua payload is never parsed, decrypted or decompressed.
2. **Semantics:** The public header counters are mapped to runs, active allocated meta points (Darkness), and active shrine points (Heat). This is not a claim of lifetime Darkness earned or spendable wallet balance. Mode flags are validated but hidden. Old blueprint claims of raw headerless luabins do not describe these real SGB1 files and have been replaced.
3. **Progression:** Seven backups of ONE public playthrough. Runs and active meta points increase throughout. Heat is explicitly nonmonotonic: 0 -> 0 -> 0 -> 1 -> 0 -> 1 -> 2. Darkness may also decrease if allocations are refunded. All stages have Location_Home. Therefore place is shown as decoded official context but stays unproven; it is deliberately NOT added to proven. This resolves the task request to mark constant place proven in favor of its stricter unchanged-field proof rule, without weakening the gate.
4. **Source text:** minimal verbatim subset from six official local game-language files. Ukrainian is absent: `_source.fallbacks` is `{"uk":"en"}`; no game translation is invented. Seven UI locales have complete parity. Source identities are listed below and in runtime JSON. Continue? supplies its own interface labels for runs/day/play time.
5. **Runtime safety:** stdlib only, read-only snapshots; bounded file and directory reads; symlink and Windows reparse ancestor rejection via existing safe-open helpers. Malformed, duplicate, nested, truncated and out-of-range data fail closed. XML rejects DTD/entities and bounds nesting/elements. Golden expectations are independently supplied public-stage values, not copied from reader output. Portable symlink tests can skip if Windows privileges are unavailable; reparse paths also have synthetic regression coverage. See verification.txt for actual runs and limits.

## Golden values

| stage | runs | active meta points | Heat | location |
|---|---:|---:|---:|---|
| stage_01_runs11 | 11 | 2326 | 0 | Location_Home |
| stage_02_runs12 | 12 | 2713 | 0 | Location_Home |
| stage_03_runs13 | 13 | 2811 | 0 | Location_Home |
| stage_04_runs18 | 18 | 5027 | 1 | Location_Home |
| stage_05_runs20 | 20 | 5666 | 0 | Location_Home |
| stage_06_runs28 | 28 | 7741 | 1 | Location_Home |
| stage_07_runs30 | 30 | 8463 | 2 | Location_Home |

## Unproven and limits

place (constant), god_mode and hell_mode. No clear count, bosses, completion percent, invented totals or arbitrary save text are displayed.

First min(200 KiB, file size) entropy in stage order: 7.0432, 7.0365, 7.0491, 7.0223, 7.0316, 7.0164, 7.0584 bits/byte. This is a mixed open header plus opaque/compressed payload; entropy alone is not an encryption finding. Runtime uses only the plain header.

## Public save source

https://github.com/caomao0424/hades_save

Already-staged public GitHub backups supplied with this task; no network downloads or executable content used. No live in-game HUD comparison was performed in this task. Hashes bind the proof to exactly these supplied bytes. `SOURCE.md` repeats the source and scope. SHA-256 is content identity, not a license or authenticity signature.

## Stage SHA-256

- `stages/stage_01_runs11/Profile1.sav`: `db50c362494777e524a8197c9336a907a77bcdb6862bcebda8a461efae2f882a`
- `stages/stage_02_runs12/Profile1.sav`: `46f373ea60e86259fa1c426b36489ef52491dc53393a6889b2675fb1fc6d0c60`
- `stages/stage_03_runs13/Profile1.sav`: `0059dbc138572c2f872eaf3eeccc12f212c6e4154a1fd98b6b696fcbbd891a5d`
- `stages/stage_04_runs18/Profile1.sav`: `1d5194d202c9b86f43f5f8b49ed5928c864277782d034e2b6f75fae1e7af84bc`
- `stages/stage_05_runs20/Profile1.sav`: `8be87a7bcc9da4d0eb0b55b5f6e6118994c5ac054e4d8b73484cbff3691e666a`
- `stages/stage_06_runs28/Profile1.sav`: `4bba49c7d188703287e4909c8a544d14189a409c8075a506bf3db1832aac157f`
- `stages/stage_07_runs30/Profile1.sav`: `a32b5a9bf83ea1e3f9e63c028589fb0943662040b01a8a409031a60d3b8c5366`

## Official source SHA-256

- `en` `Content/Game/Text/en/HelpText.en.sjson`: `3e9236427492819d19ec6a3240933c0a713f705568eeb4b080770d87a5a284d5`
- `ru` `Content/Game/Text/ru/HelpText.ru.sjson`: `e5b1407d663a2c5d227bd355cabc4237df24898a5205585b6dbc7ade4eddcefb`
- `de` `Content/Game/Text/de/HelpText.de.sjson`: `82abc8ae1d507247dc15965e27a7eca2990e31ac9a16e4f020832dfd3b5e8210`
- `es` `Content/Game/Text/es/HelpText.es.sjson`: `50708e749538fd2524e690b08e68e77f5208573330681edf950c5c33793fba39`
- `pt-br` `Content/Game/Text/pt-BR/HelpText.pt-BR.sjson`: `c8dc2860a9f472bf4e1b8126f1196352f6a1b8eb8497c5f8df1e53154dae752a`
- `zh-cn` `Content/Game/Text/zh-CN/HelpText.zh-CN.sjson`: `0dc218bc3b8fc2e564dfbcc915d54fbfbf4059bc2767a72e909c462a9aec5417`

## Discovery and reproduction

%USERPROFILE%/Saved Games/Hades/Profile[0-9]*.sav and its Saves/ subdirectory. Proton: proton_user(1145360) / Saved Games/Hades (and Saves/). Backups .bak* are excluded. Explicit .sav file or directory is accepted.

```console
python games/hades/tables.py "<local Hades installation>"
# Reproduce from the staged local extraction:
python games/hades/tables.py --extract games/hades/data/hades_extract.json
python tools/run_game_tests.py hades
python tools/gate/check_cards.py hades
```
