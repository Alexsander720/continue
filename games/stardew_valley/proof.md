# stardew_valley evidence record

Status: live public runtime reader; task owner explicitly authorized the shared runtime export and minimal official text subset. Real public saves and full extracted tables remain local and ignored. No game was launched, Steam restarted or processes killed. No commits or pushes.

## Five acceptance gates

1. **Format:** Plain XML Farmer SaveGameInfo, maximum 2 MiB. Direct-child scalar paths yearForSaveGame, seasonForSaveGame, dayOfMonthForSaveGame, money, millisecondsPlayed. Explicit full SaveGame also supports year/currentSeason/dayOfMonth/player fields under the same cap. Automatic discovery only opens fast SaveGameInfo metadata, never full farm files.
2. **Semantics:** Year >= 1, season 0..3 and day 1..28 are required. Gold and millisecondsPlayed must be nonnegative integers. Played seconds are millisecondsPlayed // 1000. The official StringsFromCSFiles.Utility.cs.5680..5683 season names and Debris.cs.624 gold label supply display text. The place combines official season text with the validated day; its change is day progression, not evidence of a season change.
3. **Progression:** Two consecutive days of ONE Bob farm: day 17 -> 18, gold 1477 -> 3549, millisecondsPlayed 12514352 -> 13239072. Day, gold, play_seconds and formatted place change. Year and mine depth do not qualify as proven. Gold is explicitly nonmonotonic (wallet balance); day-of-month resets at a season boundary.
4. **Source text:** minimal verbatim subset from six official local game-language files. Ukrainian is absent: `_source.fallbacks` is `{"uk":"en"}`; no game translation is invented. Seven UI locales have complete parity. Source identities are listed below and in runtime JSON. Continue? supplies its own interface labels for runs/day/play time.
5. **Runtime safety:** stdlib only, read-only snapshots; bounded file and directory reads; symlink and Windows reparse ancestor rejection via existing safe-open helpers. Malformed, duplicate, nested, truncated and out-of-range data fail closed. XML rejects DTD/entities and bounds nesting/elements. Golden expectations are independently supplied public-stage values, not copied from reader output. Portable symlink tests can skip if Windows privileges are unavailable; reparse paths also have synthetic regression coverage. See verification.txt for actual runs and limits.

## Golden values

| stage | year | season | day | gold | millisecondsPlayed | play_seconds |
|---|---:|---:|---:|---:|---:|---:|
| stage_01_8185606_SaveGameInfo_old | 1 | 0 | 17 | 1477 | 12514352 | 12514 |
| stage_02_8185606_SaveGameInfo | 1 | 0 | 18 | 3549 | 13239072 | 13239 |

## Unproven and limits

year and deepestMineLevel (constant across the Bob pair). No names, farm names, favoriteThing, relationships, completion totals or personal text are returned.

Metadata entropy: 4.9294 and 4.9591 bits/byte, measured over the first min(200 KiB, file size). Open XML; no compression or encryption bypass.

## Public save source

https://github.com/Bob4372/Stardew-saves

Already-staged public GitHub backups supplied with this task; no network downloads or executable content used. No live in-game HUD comparison was performed in this task. Hashes bind the proof to exactly these supplied bytes. `SOURCE.md` repeats the source and scope. SHA-256 is content identity, not a license or authenticity signature.

## Stage SHA-256

- `stages/stage_01_8185606_SaveGameInfo_old/SaveGameInfo`: `720c58b7afd933798817ed99ac90d48d1681061f01709ac1c7f49f2955f08f52`
- `stages/stage_02_8185606_SaveGameInfo/SaveGameInfo`: `1c9ec99fe782d160cfc1c3ee009fb30ccd03db7fcb7cd9f953813b54fd402ff3`

## Official source SHA-256

- `en` `Content/Strings/StringsFromCSFiles.xnb`: `94086e31dffa2b1f4c8e9a2045a5eeae6a7d810730d6ed44c1d30bd09e1df1b0`
- `ru` `Content/Strings/StringsFromCSFiles.ru-RU.xnb`: `37aecdad722ea8f2e98630c686bda3535c787b0350691e9c1da663c74a321ee4`
- `de` `Content/Strings/StringsFromCSFiles.de-DE.xnb`: `ae0f9f05a3d78087d4deb79cc8389ea43e124f3a72bde7dbad9366cd309941ad`
- `es` `Content/Strings/StringsFromCSFiles.es-ES.xnb`: `ef58980684b77822417711688cd0c275838b5a6f6e9be48f5f058ed33fc17a2e`
- `pt-br` `Content/Strings/StringsFromCSFiles.pt-BR.xnb`: `88cd126ca1087a21d041dc88456e61634ae403ceab67645bd5de74980a9b3b25`
- `zh-cn` `Content/Strings/StringsFromCSFiles.zh-CN.xnb`: `3c156bd8103baf641c35e7e147841eaf275d5baa293203bafbd91a8107f5d612`

## Discovery and reproduction

%APPDATA%/StardewValley/Saves/*/SaveGameInfo. Proton: proton_user(413150) / AppData/Roaming/StardewValley/Saves/*/SaveGameInfo. Native Linux/Deck: deck_home() / .config/StardewValley/Saves/*/SaveGameInfo. Explicit save file, farm directory or saves root is accepted.

```console
python games/stardew_valley/tables.py "<local Stardew installation>" --runtime-output plugin/py_modules/ddsaves/data/stardew_valley.json
# Reproduce from staged local extractions:
python games/stardew_valley/tables.py --from-extracted games/stardew_valley/data --runtime-output plugin/py_modules/ddsaves/data/stardew_valley.json
python tools/run_game_tests.py stardew_valley
python tools/gate/check_cards.py stardew_valley
```

## Cylon cross-check (separate farm; excluded from Bob chronology)

Source: https://github.com/sethuster/game-stardewvalley_saves .
Old: Year 2 / season 1 / day 29 / gold 208525 / ms 134221552.
Current: Year 2 / season 2 / day 2 / gold 164870 / ms 135153680.
The old snapshot contains day 29, outside the requested 1..28 domain, so the
runtime intentionally returns an empty card for it. This is documented rather
than silently normalizing or loosening validation. The current snapshot is valid.
The raw pair corroborates that gold can decrease, but is not extra proof for
Bob's playthrough and does not prove support for out-of-range dates.
Hashes of both files are in stages.json cross_checks:
- `stages/crosscheck_cylon/Cylon_154554063_SaveGameInfo/SaveGameInfo`: `44940cbaf6e4850988a84caeb4bb6dc8b5a0c570e4b8734a9dcf75a5ba6d3f34`
- `stages/crosscheck_cylon/Cylon_154554063_SaveGameInfo_old/SaveGameInfo`: `3389c417461e8de366a258062d5b899d1d420e27a5dcf0a3dd309e1d2eec29bd`
