# Add a game with one JSON file

Continue? can learn a game from a small description: where its save is and which values belong on the card. No Python and no waiting for a release. Keep the file for yourself, or [share it](#share-it-with-everyone), and everyone who switches on **Games added by the community** gets the game too.

## In five steps

1. Copy the save twice, at different moments of one playthrough.
2. Compare the two copies. Run commands from the repository root. First compare the local copies, then explicitly select the changed paths you checked in the game:

   ```bash
   python tools/inspect_save.py save_stage1.json save_stage2.json
   python tools/inspect_save.py save_stage1.json save_stage2.json --place world.region --include player.level --include player.gold --root documents --path MyGame/save.json --out 999999.json
   ```

   Instead of `999999` use the number of your game from the address of its Steam page. You can also start from a [template](../examples/community_readers/README.md): there are six, for the usual formats.
3. Review every field, label and name against the game, then preview both local stages:

   ```bash
   python tools/validate_community_reader.py 999999.json --save path/to/save_copy
   ```
   Schema-only validation reports `schema_ok: true`, `preview_ok: null`, `ok: true`. With `--save`, a readable card reports `preview_ok: true`; inspect `matched_fields` and `missing_fields` for partial cards. A null card reports `no_card_from_sample`, `preview_ok: false`, `ok: false` and exits nonzero. Check format, extraction paths and map values locally. A partial card can succeed while some requested fields are missing; neither result proves correctness. No raw save bytes or full local paths are included in the validator report.

4. Put `999999.json` into Downloads and open the page of the game. On the Deck open the Continue? panel in Quick Access, on the PC **Settings → Game card → This game**, and press **Add a game description (JSON)**. The button is there for every game that Continue? does not read itself.
5. Open the page of the game again.

Continue? keeps the file in `community_readers` in its data folder: `%LOCALAPPDATA%\Continue\data` on the PC, `~/homebrew/data/Continue` on the Deck. You can also put it there and edit it there by hand.

A built-in reader always comes first, even when its save is missing. Then comes your own file, and only then the shared list. If your own file has a mistake, the page shows no card instead of quietly taking the game from the list, so you notice that something has to be fixed.

## Choose the contribution route

Structured save → one JSON definition → local preview → Downloads import → share the definition and non-sensitive observations. Keep saves on your computer. Custom formats that need code use the [Python scaffold](add-a-game.md).

| Format | Runtime reads | Inspector compares | Inspector generates |
| --- | --- | --- | --- |
| JSON / INI / XML | Yes | Yes, bounded | Yes, selected drafts |
| GVAS / SQLite | Yes | Yes, bounded | No; use manual templates/schema |
| MessagePack / regex text | Yes | No | No; use manual templates/schema |

The inspector does not prove a field. `--include <path>` is repeatable; `--place <path>` and `--objective <path>` select headings. Paths must be changed candidates. Automatic suggestions require `--auto-draft`; review them before use. Known ordinary labels are reused; unknown labels contain an English **Review label** placeholder, not invented translations. Review notes stay outside the installable JSON. Extra facts after the first three default to `extra: true`.

Flattening is bounded to 20,000 scalar fields, depth 12 and 64 entries per JSON/GVAS list. SQLite compares at most 32 tables and 32 rows per table; XML text is bounded too. Warnings report truncation and skipped XML attribute candidates. XML element drafts use plain paths; review attribute extraction manually against the schema. SQLite inspector `table[0].column` paths identify diagnostic row positions; runtime uses `table.column`, not row indices. GVAS/SQLite authors can adapt a [manual template](../examples/community_readers/README.md) using the schema below.

## Two working examples

The games and the saves here are made up. Put in the number of your game and the real path of its save.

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

The cards show `Forest` and `Level: 7`, or `Reach the village` and `Chapter: 2`. For XML such as `<save><chapter>2</chapter></save>`, use `format: "xml"` and extraction path `save/chapter`.

## What the file may contain

The name of the file is the number of the game: digits only, without a leading zero, from 1 to 4294967295. The keys of the top level:

| Key | Needed | What it is |
| --- | --- | --- |
| `version` | yes | `1` |
| `format` | yes | `json`, `ini`, `xml`, `regex`, `gvas` (Unreal Engine), `sqlite` or `msgpack`. Saves packed with `gzip` or `zlib` and text in UTF-16 are read as they are |
| `root` | yes | The folder the path starts from, see [below](#allowed-save-roots) |
| `path` | yes | The save inside that folder |
| `slot_pattern` | no | A mask with one `*`, for example `"SaveSlot*.sav"`: the newest file in the folder of `path` that fits is taken, so the card does not stick to one slot |
| `account_dir_wildcard` | no | `true` when the path has a folder named after the Steam account. Write `YOUR_STEAM_ID` in its place; Continue? finds the folder of the person who is signed in and skips the others |
| `place` | no | Where the player is: the heading of the card |
| `objective` | no | What to do next |
| `facts` | no | Up to 32 lines of the card |
| `name`, `author` | for the shared list | The exact title on Steam (up to 120 characters) and your name (up to 60) |

Any other key is an error.

### Taking a value out of the save

`place`, `objective` and every fact say where their value is:

| Key | What it does |
| --- | --- |
| `path` | The way to the value, see the next table. A value that is missing, or is a list or an object, leaves the line out |
| `map` | Turns ids into words: `{"forest": "Forest"}`. Keys are always text, also for numbers (`"3"`) and for yes or no (`"true"`). A value that is not in the list leaves the line out |
| `prefix`, `suffix` | Text right before and after the value |

| Format | Path |
| --- | --- |
| `json`, `gvas`, `msgpack` | Keys with dots, places in a list from zero: `slots.0.chapter`. `-1` is the last entry. A key that contains dots itself is found as well |
| `ini` | `section.key`; `root.key` in a file without sections |
| `xml` | With the outer element and `/`: `save/player/level`, an attribute as `save/player/@level` |
| `sqlite` | `table.column` |
| `regex` | No path but a `pattern`, see [below](#regular-expressions) |

A fact also has:

| Key | Needed | What it is |
| --- | --- | --- |
| `id` | yes | A short English name that never changes: small letters, digits and `_`, starts with a letter, up to 64 characters |
| `label` | yes | What the player reads |
| `extra` | no | `true` if the card says enough without this line. It is off until the player switches it on or chooses **Everything** |
| `count` | no | Counts entries instead of showing one value, see below |

Labels, prefixes, suffixes and the words of a `map` are either one text or one text per language: `{"en": "Level", "ru": "Уровень"}`. English is needed, `ru`, `uk`, `de`, `es`, `pt-br` and `zh-cn` are optional, up to 512 characters each. Numbers of five or more digits are written the way the player's language writes them: `31225` becomes `31,225`.

### Counting

`"count": true` counts everything in the list or object at `path` (`json`, `gvas` and `msgpack` only). An object narrows it down: `key_prefix` counts keys that start with a text, `is` compares the entry, and `field` compares one value inside each entry. `"path": "$"` is the whole save and works only together with `count`.

- `{"id": "chapters", "label": "Chapters finished", "path": "chapters", "count": {"field": "state", "is": "Finished"}}`
- `{"id": "side_stories", "label": "Side stories", "path": "$", "count": {"key_prefix": "SideContent.Complete.", "is": "true"}}`

### Regular expressions

With `format: "regex"` every value has a `pattern` instead of a `path`, for example `"level\\s*=\\s*(\\d+)"`, and the group in brackets is the value. Exactly one group is needed. What works: plain characters, `.`, sets such as `[a-z]`, `\d`, `\s`, `\w` and their capital forms, `\n`, `\t`, `\r`, `\f`, `^` and `$` (start and end of the file), and `*`, `+`, `?` after one character. What does not: `|`, `{2,5}`, repeated groups, looking around, back references and lazy quantifiers. A pattern has up to 128 characters, the save up to 256 KiB of UTF-8. The longest match that begins first wins. The search takes a bounded time whatever the pattern is.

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

A path is relative and uses `/`. Absolute paths, `..`, `.`, empty parts, backslashes, wildcards, device names, alternate data streams and spaces or dots at the end of a name are refused. A description cannot name a folder of its own, a variable of the system, an address on the network or code. If several folders fit, the first save that can be read is taken.

## Limits

- A description is up to 64 KiB, a save up to 16 MiB, also after unpacking.
- Only ordinary files are read. Links, junctions and reparse points are refused anywhere in the path, for the description and for the save. If the Documents folder of Proton is a link, choose another root.
- `slot_pattern` looks at up to 256 files, `account_dir_wildcard` at up to 64 folders whose names are numbers.
- An XML file with a DTD or its own entities is refused. SQLite is opened for reading only.
- Nothing is decrypted, nothing is run, no game is started, and no file of the game or of Steam is changed. The save is copied into memory first and the finished card is checked like the cards of the built-in readers.

The values of a description are the word of its author; they are not marked as proven. Check them against several saves, take names and totals from your own copy of the game, and keep personal saves and copied tables out of what you share. A game that needs more than this format can do gets a reader in Python: [Add a game](add-a-game.md).

## Share it with everyone

Shared definitions live in [`community_readers/`](../community_readers/README.md), one file per game. Continue? downloads them as one list when the player switches on **Games added by the community** (in the panel on the Deck, under **Library** on the PC), looks for changes once a week and names the author in the settings of that game.

- **Without Git:** open a [community reader issue](https://github.com/Alexsander720/continue/issues/new?template=community_reader.yml) and paste the JSON.
- **With a pull request:** add `community_readers/<appid>.json`, run `python tools/build_community_catalog.py`, and commit both files.

Before sharing, add `name` and `author`, and check every field against at least two saves from different moments of one playthrough: the value must change the way the game itself does. Games with a built-in reader are not accepted, neither are personal saves, account numbers in `path` (use `YOUR_STEAM_ID` with `account_dir_wildcard`), or names that the game does not use.

The switch downloads one file from GitHub and sends nothing about you or your games. [What exactly happens](SECURITY.md#opt-in-list-of-community-definitions-community_catalogpy).
