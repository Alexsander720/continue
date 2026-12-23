# Community JSON save readers

Add a game with one JSON file: no Python code, no waiting for a release. Keep it on your own machine, or [share it](#share-a-definition-with-everyone) so that everyone who switches on **Games added by the community** gets it.

Put a UTF-8 definition named `<appid>.json` in **`<data_dir>/community_readers/`**, alongside Continue?'s other runtime data. On PC, `data_dir` is the install's `data` directory; on Deck, it is Decky's runtime data directory for Continue. Create `community_readers` yourself if needed. Reopen the game page after editing a definition.

When a game has more than one source, the order is: built-in reader, your own file, the shared list. A mistake in your own file shows no card instead of silently falling back to the list, so you see that it needs fixing.

The appid must contain ASCII digits only, with no leading zero, in the range 1–4294967295. Built-in readers always take precedence, even if their save is missing or their reader fails. Community definitions cannot replace them. Invalid definitions or missing/unsupported saves produce no community card.

## Starter templates, Save Inspector & validator CLI

Six ready-to-adapt, 7-language templates live in [`examples/community_readers/`](../examples/community_readers/README.md). Supported declarative formats are `json`, `ini`, `xml`, `regex`, Unreal Engine `gvas`, `sqlite`, and `msgpack` (with transparent bounded `gzip`/`zlib` decompression and `UTF-16` support). Generate a reader from two saves on the command line:

```bash
python tools/inspect_save.py save_stage1.json save_stage2.json --root documents --path MyGame/save.json --out 999999.json
```

Validate any custom definition (and preview the card against a save copy) before launching Steam, or import `<appid>.json` directly from Downloads/Desktop via `import_community_reader`:

```bash
python tools/validate_community_reader.py path/to/<appid>.json --save path/to/save_copy
```

## Two working examples

These examples use fictional games and synthetic saves. Replace `999999` with your game's appid and choose its actual relative save path. Do not use a built-in reader's appid.

For `Documents/Indie/save.json` containing `{"player":{"level":7,"area":"forest"}}`, save this as `community_readers/999999.json`:

```json
{
  "version": 1,
  "format": "json",
  "root": "documents",
  "path": "Indie/save.json",
  "place": {"path": "player.area", "map": {"forest": "Forest"}},
  "facts": [{"id": "level", "label": {"en": "Level", "ru": "Уровень", "uk": "Рівень"}, "path": "player.level"}]
}
```

For `Documents/Indie/progress.ini` containing `[Progress]` followed by `chapter=2` on the next line:

```json
{
  "version": 1,
  "format": "ini",
  "root": "documents",
  "path": "Indie/progress.ini",
  "objective": {"path": "Progress.chapter", "map": {"2": "Reach the village"}},
  "facts": [{"id": "chapter", "label": "Chapter", "path": "Progress.chapter"}]
}
```

The cards show `Forest` and `Level: 7`, or `Reach the village` and `Chapter: 2`. For XML such as `<save><chapter>2</chapter></save>`, use `format: "xml"` and extraction path `save/chapter`. XML works without ElementTree, using stdlib Expat; DTDs and custom entities are rejected.

## Format and bounds

The only top-level keys are `version` (currently `1`), `format`, `root`, `path`, optional `slot_pattern`, optional `account_dir_wildcard`, optional `place`, optional `objective`, optional `facts` (up to 32), and optional `name` (the game, up to 120 characters) and `author` (you, up to 60 characters). The last two are required for the shared list. Unknown keys are rejected. `place` and `objective` are extraction objects; each fact additionally requires a unique English `id` (`a-z`, digits and underscores; starts with a letter, up to 64 characters) and `label`.

- **`slot_pattern`** (optional string, e.g. `"SaveSlot*.sav"`): single-directory filename glob with exactly one `*` (only `[A-Za-z0-9_.-*]`, max 256 scanned files, symlinks rejected). When set, Continue? automatically selects the newest matching slot file in `path`'s parent directory instead of locking onto one slot number.
- **`account_dir_wildcard`** (optional boolean): when `true`, a single literal `YOUR_STEAM_ID` segment in `path` dynamically resolves against numeric-only (`[0-9]{1,20}`) user directories (max 64, symlinks rejected, newest first) so shared readers work for every Steam user without editing paths. Folders of the other Steam accounts of the device are skipped, so a card shows the save of the person who is signed in.

Each extraction object contains `path` (or `pattern` for regex), and may contain `map`, `prefix`, and `suffix`. JSON, GVAS, and MessagePack paths use dotted keys and zero-based list indexes, for example `slots.0.chapter`; `-1` is the last entry of a list, and a key that itself contains dots is found as well. INI paths use `section.key` (headerless files fall back to `root.key`; interpolation is disabled). SQLite paths use `table.column` (strictly read-only `mode=ro`). XML paths include the document root and use `/`, with optional leaf attributes (`save/player/@level`), without XPath expressions or wildcards. Missing paths and non-scalar values are omitted. A `map` uses string keys, including for numeric source values (`"3"`) and booleans (`"true"`), and omits unknown enum values. Prefix and suffix concatenate directly with the mapped/extracted value.

A fact in a JSON, GVAS or MessagePack save can count entries instead of showing one value. `"count": true` counts everything in the list or object at `path`. An object narrows it down: `key_prefix` counts keys that start with a text, `is` compares the entry, and `field` compares one value inside each entry. `"path": "$"` stands for the whole document and works only together with `count`.

- `{"id": "chapters", "label": "Chapters finished", "path": "chapters", "count": {"field": "state", "is": "Finished"}}`
- `{"id": "side_stories", "label": "Side stories", "path": "$", "count": {"key_prefix": "SideContent.Complete.", "is": "true"}}`

Labels, mapped values, prefixes and suffixes accept either a string or a language dictionary with required `en` fallback and optional `ru`, `uk`, `de`, `es`, `pt-br`, `zh-cn` entries. Each text is limited to 512 characters. The current Continue? language is selected automatically.

`format: "regex"` uses `pattern` instead of extraction `path`, for example `"level\\s*=\\s*(\\d+)"`. It returns capture group 1. Patterns are limited to 128 characters, and UTF-8 input to 256 KiB. The supported subset is concatenation of literals, `.`, character classes, `\d`, `\s`, `\w` (and their uppercase inverses), escaped punctuation, `\n`/`\t`/`\r`/`\f`, anchors `^`/`$`, and `*`/`+`/`?` on single-character atoms. Exactly one non-nested capture is required. Alternation, counted repetition, quantified groups, lookaround, backreferences and lazy/possessive modifiers are rejected. Matching uses a bounded finite-state engine, never Python's backtracking matcher for a full pattern, and selects the leftmost longest match. Anchors refer to the whole file.

## Allowed save roots

| `root` | Base directory |
| --- | --- |
| `documents` | User's `Documents`, also the game's Proton user `Documents` |
| `appdata` | User's `AppData/Roaming`, also the game's Proton equivalent |
| `localappdata` | User's `AppData/Local`, also the game's Proton equivalent |
| `locallow` | User's `AppData/LocalLow` (most Unity games), also the game's Proton equivalent |
| `saved_games` | User's `Saved Games`, also the game's Proton equivalent |
| `linux_data` | User's `~/.local/share` |
| `linux_config` | User's `~/.config` |
| `proton` | Discovered Steam libraries: `steamapps/compatdata/<appid>/pfx/drive_c/users/steamuser`; path must start with `AppData`, `Documents` or `Saved Games` |
| `remote` | Discovered Steam installations: `userdata/<numeric uid>/<appid>/remote` |

Paths are literal relative paths with `/` separators. Absolute paths, `..`, `.`, empty components, backslashes, wildcards, device names, alternate data streams and trailing spaces/dots are forbidden. Definitions cannot supply a root directory, environment substitution, network address or Python import. Symlinks, junctions and reparse points are rejected in every component of both definition and save paths, including ancestors of allowed roots. If Proton's Documents is a link, use an unlinked supported location instead. The first readable matching save in root discovery order is used.

Definitions are limited to 64 KiB; saves to 16 MiB. Files are opened read-only and copied into a bounded memory buffer before parsing. Only regular files are accepted. Output goes through `reader_sandbox.validate_card()`. No save, game file or Steam file is modified; no game is launched. Bounded `gzip` and `zlib` streams are transparently decompressed (capped at 16 MiB); encrypted saves are unsupported — this format never decrypts or executes anything.

Community declarations are not verified built-in readers: their values are not automatically marked `proven`. Verify field meanings against multiple saves, use names/totals from your own game files, and keep personal saves and copyrighted tables out of contributions. To contribute a verified Python reader, follow [Add a game](add-a-game.md).

## Share a definition with everyone

Shared definitions live in [`community_readers/`](../community_readers/README.md), one file per game. Continue? downloads them as a single list when the player switches on **Games added by the community** (Quick Access on the Deck, Library in PC Settings; off by default), checks for changes once a week, and names the author in that game's settings.

- **Without Git:** open a [community reader issue](https://github.com/Alexsander720/continue/issues/new?template=community_reader.yml) and paste the JSON.
- **With a pull request:** add `community_readers/<appid>.json`, run `python tools/build_community_catalog.py`, and commit both files.

Before sharing, add `name` and `author`, and check every field against at least two saves from different moments of one playthrough: the value must change the way the game itself does. Games with a built-in reader are not accepted, neither are personal saves, account numbers in `path` (use `YOUR_STEAM_ID` with `account_dir_wildcard`), or names that the game does not use.

The switch downloads one file from GitHub and sends nothing about you or your games. [What exactly happens](SECURITY.md#opt-in-list-of-community-definitions-community_catalogpy).

## SFW mode

Quick Access and PC Settings offer **SFW mode (hide 18+ games)**, off by default. It removes Continue?'s card, live background and theme music for games with cached Steam content descriptor 3 or 4, an explicit adult flag, or an appid in `sfw_hidden_appids`. Steam's own static artwork remains visible. PC Settings also lets you add the current game to this manual list; on Deck the list can be edited in Continue?'s settings JSON, for example `"sfw_hidden_appids": [999999]`. Manual entries take effect while SFW mode is enabled. Missing metadata does not classify a game as adult; older description caches are refreshed when that description is next requested, with the old description kept if offline. Use a manual entry for games whose metadata is unavailable.
