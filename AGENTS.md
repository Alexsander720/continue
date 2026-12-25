# Add a game to Continue?

Rules for AI coding agents (Claude Code, Codex, Gemini CLI and others) and for the people who drive them.
Read the whole page before you start. The goal is one new game whose card tells the truth.

Is the save plain JSON, INI, XML, SQLite, MessagePack or an Unreal `GVAS` file? Then the game may not need code at all:
[one JSON file](docs/community-readers.md) can be enough. This page is for a full reader in Python.

## What a finished card looks like

The God of War Ragnarök card is the measure:

| Line | On the card | Where it comes from |
|---|---|---|
| Place | Svartalfheim – Jarnsmida Pitmines | the save |
| Quest | Beyond Ragnarök | the save |
| What to do | The realms are safe. For now. But there is much to do… | the save has a number, the words are in the game's journal |
| This place | everything found, or what is still left here | the save and the lists of the game's own map |
| Counters with icons | **Favors of the Nine Realms:** ravens 41/48, draugr holes 6/6, Hel tears 5/6, lindwyrms 6/6, stags 4/4, berserkers 10/12, flowers 7/9 | done: the save; total and name: the files of the game |
| Number | Hacksilver 612,180 | the hero's wallet in the save |

So a card answers, in this order:

1. **Where am I?** The place, chapter or level, in the words of the game.
2. **What was I doing?** The current quest or goal, if the save has it. If it does not, leave it out. Never guess it from the chapter.
3. **How far am I?** The few numbers that matter in this game, best as counters "done / total", each with its own icon. The card colours a finished counter by itself.

Put the facts in the order of their importance. A card starts with the main ones only: on the Steam Deck they should take two lines, with one row of counters. Mark everything else `"extra": True`. It is not lost: the player finds each line in the settings with its value and switches it on, alone or all together.
Every line has a switch of its own, so two lines of one game never carry the same name. One fact holds one group of counters.
A story game without numbers has pictures instead: the things in the pocket and the achievements of the chapter, as in Sally Face and Fran Bow.

Do not spoil the story. A thing that appears later gets its name on the card only after the player has met it.

Leave out the same thing said twice, values that are equal in every save, internal names such as `CH_03_B`, and anything you could not prove.
Three facts that are right are better than ten that may be.

## What you deliver

```bash
python tools/new_game.py <slug> --appid <STEAM_APPID> --name "<Exact Steam title>"
```

creates the folder with everything that belongs to one game:

```
games/<slug>/
  reader.py       read(path_or_dir) -> card; standard library only, reads and never writes
  tables.py       makes the tables with names and totals from the files of the installed game
  stages.json     the saves used as proof, in the order they were played
  icons.json      one entry for every fact or counter: what its icon shows
  proof.md        the evidence for every field
  README.md       where the saves are, what is proven, what is not
  test_reader.py  expected values that you checked in the game, not copied from the reader
```

`<slug>` is lowercase with underscores: `nine_sols`, `until_dawn`. One pull request is one game.
The folder does not change the plugin. After a review the maintainer moves the reader into it.

## The card

```python
def read(path_or_dir=None) -> dict:
    return {
        "place": "MEMENTO MORI",        # or None
        "chapter": None,
        "objective": None,              # the current goal, only if the save names it
        "progress": {...},              # every field you decoded
        "facts": [                      # in the order of the card
            {"id": "silver", "icon": "silver", "value": "387 502", "extra": True},   # off until the player wants it
            {"id": "favors", "groups": [{"kind": "fav", "label": "...", "people": [
                {"key": "ravens", "name": "...", "done": 36, "total": 48, "value": "36/48"},
            ]}]},
        ],
        "proven": ["place", "silver", "ravens_killed"],
        "unproven": ["difficulty"],     # decoded, but not proven: never shown
        "fact_sources": {"silver": "silver", "ravens": "ravens_killed"},  # id of a fact or key of a counter -> proven field
    }
```

- Ids and keys are short English words that never change. The label of an ordinary fact is `labels.<id>` in `plugin/py_modules/ddsaves/data/_labels.json`, in all seven languages. Look there first: most ordinary words (Level, Chapter, Gold, Deaths) are already in it.
- Names inside values (places, items, people) and names of counters come only from the tables that `tables.py` makes.
- Read a save by its structure, not by its words: some games write names into it in the language of the player.
- Take the folder of the save from Steam's own cloud rules (the `ufs` part of the game's entry in `appcache/appinfo`) and write it into `SOURCE.md`: a test compares the folders of all games with these rules. A folder from a forum post is often the one of another edition.
- The reader has to work on Windows and on the Steam Deck. There a Windows game keeps its files in a Proton prefix, `steamapps/compatdata/<appid>/pfx/drive_c/users/steamuser/…`. Use the helpers in `plugin/py_modules/ddsaves/_common.py` (`proton_user`, `documents_dirs`, `steam_userdata`, `newest`, `num`) and never write a drive letter, a user name or a library path into the code.
- Standard library only. Decky's Python also lacks `html.parser`, `http.server`, `socketserver` and `xml`; `tests/test_decky_stdlib_guard.py` stops them.

## Proof

1. **A field is a fact only if it changes between saves in the right direction.** Take at least two saves of one playthrough, better three to five. What should only grow must never go down. A value that is the same everywhere is unproven, however plausible it looks.
   When none of your saves can show the change, the code of the game can prove a field, if it can be read. Name the place in `stages.json`: `"proven_by_code": {"bishops": "SaveInfoCard draws a cross for every Dungeon1…4Completed"}`. A person checks such a field before it is merged.
   Saves of other players, of an older version of the game or without a run in progress go to `"cross_checks"` in the same file: the gate reads their cards too, but compares only the stages with each other.
2. **Names only from the files of the game:** its language files, data tables and enums. Not from memory, not from a wiki and not from a fan translation or a mod that lies in the same folder. If the game has no such text, the card shows nothing.
3. **No invented totals.** The 48 in "36 / 48" has to be in the data of the game.
4. **Encrypted or only compressed?** Look at the first 200 KB. Below about 6 bits of entropy per byte the format is open; above about 7.8 it is compressed or encrypted. Try zlib, zstd, LZ4 and Oodle first. If it is encrypted, stop and report the game as `blocked`.

Then run the tests of the game and the proof check:

```bash
python -I tools/run_game_tests.py <slug>
python tools/gate/check_cards.py <slug>
```

The check runs the reader on every save and stops when

- a proven field never changes, or goes down without a reason;
- a fact, or one counter in a group, does not come from a proven field;
- a word on the card is not in the tables of the game;
- text for the card is typed into the code.

A pull request without passing tests and a passing check is not reviewed.

## Hard rules

- **Saves and games are only read.** Never write to a save, to the folder of a game or to Steam's files.
- **Do not start games, restart Steam or stop programs.** Somebody may be playing.
- **Do not get around encryption or copy protection.**
- **No game content in Git:** no extracted text, pictures, sound or video, and no table made by `tables.py`. Commit the script that makes the table. Which tables the plugin carries is decided by the maintainer and written down in [NOTICE.md](NOTICE.md).
- **Saves stay on your computer.** `stages/` is ignored by Git. If you use a save from the internet, write its address and its moment into `SOURCE.md`.
- **From the internet take saves only,** never programs, trainers or scripts.
- **Do not change shared code** (`plugin/`, `pc/`) in the same pull request.

## Icons

An icon is a flat white shape on a transparent background, one subject, no text, readable at the size of a line. Its subject comes from the game: a raven for the ravens, the purse from the corner of the screen for the money.

A game with a bright look of its own keeps its colours. Undertale and Balatro have small pixel drawings, Cult of the Lamb has cartoon ones: always drawings of our own, in the few colours of the game. When a value looks different every time, the fact can name its own picture (`sfact(..., picture="b_blue")`): a Blue Deck then has a blue card back.

The thin line beside the card is a drawing from the game as well: a katana for Ghost of Tsushima, a prison chain for Dead Cells, the four suits for Balatro. If you have an idea for it, write it in the README of the game.

You do not have to draw anything. Describe every icon in `icons.json`:

```json
{"ravens": {"subject": "a raven in flight, seen from the side", "reference": "the raven icon of the favor in the journal"}}
```

## At the end

Tell the person you work for:

- what the card shows now;
- which fields are proven, and on how many saves;
- what is unproven or blocked, and why;
- what the two commands above printed.
