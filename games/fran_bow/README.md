# Fran Bow (`362680`)

The card shows the chapter and its title, what Fran put into her purse last (newest first), and the picture the game
itself keeps next to the save. Evidence: [proof.md](proof.md).

## Where the saves are

- **Windows:** `%USERPROFILE%/AppData/LocalLow/Killmonday Games AB/Fran Bow/FranBow_<slot>.save`
- **Steam Deck / Linux, native version:** `~/.config/unity3d/Killmonday Games AB/Fran Bow/`
- **Proton:** `steamapps/compatdata/362680/pfx/drive_c/users/steamuser/` followed by the Windows path, in every Steam
  library

Slot 0 is the autosave the game writes after each change of room, the others are the player's own; the newest file
wins. `FranBow_<slot>.jpg` beside it is the picture. Nothing is ever written there.

## What is shown

- `chapter`, `place`: number and title of the chapter as on the game's own title cards ("Chapter 2: Part I",
  "Curiosity Symptoms"). The save names a room; which chapter a room belongs to comes from the game's scene list.
- `purse`: up to three names, `+N` for the rest.
- `save_picture`: checked and copied by `plugin/py_modules/save_picture.py`.

## What is not

- **No objective.** The game does not store one, so none is made up.
- **No room names.** The game has none in its texts; the picture shows the spot instead.
- **No play time or percent.** Neither is in the save.

German, Spanish, Brazilian Portuguese, Russian and English names are the game's own. It has no Ukrainian or Chinese
text, so those two languages show the English one.

## Rebuild

```console
python games/fran_bow/tables.py "<Steam library>/steamapps/common/Fran Bow"
python games/fran_bow/generate_icons.py plugin/assets/game_icons/362680
python tools/run_game_tests.py fran_bow
python tools/gate/check_cards.py fran_bow
```

The gate reads names from the ignored `games/fran_bow/data/`; copy `fran_bow.json` there first.
