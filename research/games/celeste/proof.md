# Celeste evidence record

Steam AppID: `504230`. Research uses the installed Windows build, read-only.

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

Static inspection with the already-installed ILSpy CLI (ordinary local-tool
observations, not REA server evidence): `Celeste.UserIO.Serialize<T>` and
`Deserialize<T>` use `XmlSerializer`; `Celeste.SaveData` declares these public
serialized fields:

- `Time`: Int64 ticks, interpreted through `TimeSpan.FromTicks` by `Celeste.Dialog.Time`.
- `TotalDeaths`, `TotalStrawberries`, `TotalGoldenStrawberries`, `TotalJumps`,
  `TotalWallJumps`, `TotalDashes`, `UnlockedAreas`: Int32 values.
- `LastArea`: `Celeste.AreaKey`, with XML attributes `ID` and `Mode`.
  Mode enum identifiers are `Normal`, `BSide`, `CSide`.

These ten scalar paths are decoded only into `progress`/`unproven`. Player names,
custom names, flags and arbitrary XML text are never returned. SaveData's
constants describe different strawberry limits (including DLC and golden
variants); no denominator is used without a playthrough-specific proof decision.
No real `.celeste` stage was supplied, so serialized fixture fidelity is based
on declarations, not a real-save round trip. Stages available: **0**.

## Save paths and discovery

`Celeste.UserIO.GetHandle` constructs `Saves/<slot>.celeste`, relative to the
process working directory; backups are `Backups/<slot>.celeste`. This is the
exact path expression in this build, not an AppData save path.

Windows and Proton discovery searches `Saves/` under installed `Celeste`
directories returned by `ddsaves._common.game_dirs`, which reads Steam's library
configuration, including external libraries. Under Proton this game's directory
is still `steamapps/common/Celeste`; no fabricated compatdata AppData suffix is
added. Explicit files, save directories, and installation roots are accepted.
The working directory of an actually launched game and paths of an uninstalled
native SteamOS build were not independently observed. Multiple explicit slots
are rejected as ambiguous; automatic discovery follows the existing newest-file
policy. No drive, account name, or library root is stored here.

## Official localization

`Celeste.Dialog.LoadLanguage` prefers `.txt.export` over `.txt` when present.
`Celeste.Language.FromExport` reads .NET 7-bit UTF-8 strings, fixed metadata,
then an Int32 count of key/dialog/cleaned triples. `tables.py` independently
implements that data format and extracts the shipped `Cleaned` values, avoiding
invented markup stripping. The installed exports cover **en, ru, de, es, pt-br,
zh-cn**; no Ukrainian file is present. Unknown keys/languages return nothing.

Reproduce locally: `python games/celeste/tables.py GAME_FILES`.
The generated table stores every relative source name and exact input SHA-256.

## SHA-256 provenance

| installed relative source | SHA-256 |
|---|---|
| `Celeste.exe` | `1a1e117add967c0f26ad470a49d4ff442435209265bf1fdda623821d797e80b5` |
| `Content/Dialog/English.txt.export` | `fbaf5007136b2593a8b1ecdb58077c09eb9c0ffeb5a91cb2c50d984fbe288a99` |
| `Content/Dialog/Russian.txt.export` | `02095a0343ac5ce7d34559ccc63f3b043d91b1378a2a48f69abf15a334a84377` |
| `Content/Dialog/German.txt.export` | `95a2a31bad44465b0cf3bc0c3b3e9e9d9186dd9ed87c05fe4eed35e911d85380` |
| `Content/Dialog/Spanish.txt.export` | `a5a086d98a944bab39bf882f16282e5b9da94755b2c4e88329981071170b9cc1` |
| `Content/Dialog/Brazilian Portuguese.txt.export` | `3b46a40d711a5c847e1392d4957ca32fb89e87489dd8291dc809d22f8454ced3` |
| `Content/Dialog/Simplified Chinese.txt.export` | `5daeaa3c84e7946c47d551064b0d66af2c666bae00c032d7b2722f20fbacd497` |

## Gate

`python tools/gate/check_cards.py celeste` must fail with
`celeste: at least two ordered save stages are required`.
The project gate requires two; this blueprint intentionally requires three
sequential stages before reviewing promotion. It must not be bypassed.
