# Add a game

A card shows only what was proven on real saves, so every new game starts with them. There are three ways to help. Pick the one that suits you.

| Way | What you need | What comes out |
|---|---|---|
| [Send your saves](#send-your-saves) | Two to four saves of one playthrough | Someone else can write the reader |
| [One JSON file](community-readers.md) | A save in an open format; no programming | A card for you at once, and for everyone if you share the file |
| [A full reader](#write-a-full-reader) | Python and the installed game | A game that Continue? reads by itself |

[Games that already work](supported-games.md)

## Send your saves

1. Open the page of the game, then the settings: on the Deck the Continue? panel in Quick Access, on the PC **Settings → Game card → This game**. Press **Collect save for game request**. The button is there for every game that Continue? does not read itself. A ZIP appears on the Desktop or in Downloads.
2. Play on. After a new chapter, a found item or a finished quest collect the save again. Rename the first ZIP before that: an existing file is never replaced.
3. Put the ZIPs into [Discussion #6](https://github.com/Alexsander720/continue/discussions/6) in the order you played, and write what the game showed each time: the chapter, the place, how much you had found.

One save is not enough. A 7 may be the chapter, the difficulty or the volume of the music. Only a second save shows which number moved when you did.

The ZIP holds the saves under plain numbers and a list with their sizes and checksums. It has no folder names and no user names. The saves themselves are unchanged and may contain something personal, so look through them before you post. Nothing is sent by itself.

### From a terminal

The same collector works without the settings, from the source code or from the unpacked PC package:

```bash
python pc/collect_save.py 123456 --dry-run
```

`123456` is the number of the game in the address of its Steam page. `--dry-run` only lists what would go into the ZIP. Without it the ZIP is made; `--out` chooses the folder. On Windows the command may be `py` instead of `python`.

If the save is not found, or settings are found instead of it, name the folder yourself:

```bash
python pc/collect_save.py 123456 --save-dir "/path/to/the saves"
```

One ZIP takes up to 200 files and 32 MB. If there is more, the collector stops and says so instead of leaving something out.

## Write a full reader

A full reader is for saves that are packed or have a format of their own. Read [AGENTS.md](../AGENTS.md) first: it says what a finished card looks like and what counts as proof. The rules are the same for people and for coding agents.

1. Make the folder of the game:

   ```bash
   python tools/new_game.py <slug> --appid <STEAM_APPID> --name "<Exact Steam title>"
   ```

2. Put copies of two or more saves into `games/<slug>/stages/`, named in the order you played. Git ignores this folder.
3. Write the reader, or hand it to an agent (see below).
4. Run the checks:

   ```bash
   python -I tools/run_game_tests.py <slug>
   ```

   ```bash
   python tools/gate/check_cards.py <slug>
   ```

   ```bash
   python tools/scan_private.py
   ```

5. Open a pull request. The tests on GitHub do not have your saves, so tests that need them must skip themselves (`@unittest.skipUnless`), and at least one test has to use a small made-up save.

### A prompt for coding agents

```text
Read AGENTS.md and CONTRIBUTING.md first.
Write a save reader for <Game> (Steam appid <APPID>) in games/<slug>/.
My saves are in games/<slug>/stages/, in the order I played: stage1, stage2, stage3. Never commit them.
Prove every field on the card with these saves and write the evidence into proof.md and stages.json.
What is not proven goes into "unproven" and stays off the card.
Add tests with a made-up save, so that they also run without mine.
At the end run:
  python -I tools/run_game_tests.py <slug>
  python tools/gate/check_cards.py <slug>
  python tools/scan_private.py
```

### Which format is it

Every reader is one file in `plugin/py_modules/ddsaves/`. Look at one that reads the same kind of save.

| Save | How to recognise it | Readers to look at | What helps |
|---|---|---|---|
| Unreal Engine | Starts with `GVAS` | `until_dawn.py`, `dispatch.py`, `silent_hill_f.py` | `gvas.py` |
| JSON | Starts with `{` | `graveyard_keeper_2.py`, `inscryption.py`, `cyberpunk2077.py` | `parse_json_safe` in `_engines.py` |
| XML | Starts with `<` | `celeste.py`, `stardew_valley.py` | |
| Lines of text, INI | Opens in a text editor | `undertale.py`, `death_stranding_dc.py` | `parse_ini_kv` in `_engines.py` |
| Unity with Adventure Creator | `.save` with a long Base64 text | `sally_face.py`, `fran_bow.py` | `_nrbf.py`: it reads the .NET format without running anything from it |
| SQLite | `SQLite format 3` in the first bytes, or after a header | `hogwarts_legacy.py` | `open_sqlite_ro` in `_engines.py`: it leaves no files next to the save |
| Packed with zlib or LZ4 | `78 9c`, or a small header before unreadable bytes | `balatro.py`, `life_is_strange_2.py`, `cult_of_the_lamb.py` | |
| MessagePack | Bytes with short readable names between them | `nine_sols.py` | `msgpack_unpack` in `_common.py` |
| A format of the game itself | None of the above | `god_of_war_ragnarok.py`, `ghost_of_tsushima.py`, `hades.py` | `read_bytes` in `_common.py`: it stops at a size limit |

### Where the saves are

- **Windows game on the Deck or on Linux:** `proton_user(APPID)` looks through every Steam library, the microSD card too.
- **Linux version of a game:** `deck_home()` gives the home folder. Name the folders of the saves in `NATIVE_DIRS`, otherwise the reader cannot see them: on Linux it runs in a sandbox (when available) (`plugin/py_modules/reader_sandbox.py`).
- **Steam Cloud folder:** `steam_userdata(APPID, sub)`.

[One JSON file](community-readers.md) · [Rules for readers](../AGENTS.md) · [Contributing](../CONTRIBUTING.md) · [README](../README.md)
