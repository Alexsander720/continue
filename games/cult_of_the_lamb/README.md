# Cult of the Lamb (`1313140`)

## Where the saves are
- **Windows:** `%USERPROFILE%/AppData/LocalLow/Massive Monster/Cult Of The Lamb/saves/`
- **Steam Deck (Proton):** `steamapps/compatdata/1313140/pfx/drive_c/users/steamuser/AppData/LocalLow/Massive Monster/Cult Of The Lamb/saves/`

Every slot is two files: `meta_N.mp`, what the list of save slots shows, and `slot_N.mp`, the world. Slots from 10 on are
copies the game makes before it adds the expansion. Versions of 2024 wrote the same as `meta_N.json` and `slot_N.json`.

## What the card shows
- **The day** as the headline, under it the open quest: the title of its group and the sentence from the quest list. A
  quest pinned to the corner of the screen goes first.
- **Facts:** completion, Woolhaven (only after the expansion has begun), followers, play time.
- **Collection:** bishops, tarot cards, relics, follower forms, fleeces, doctrines, robes and lore, each "x of y" the way
  the menus of the game count them.

The names of the cult, of followers and of animals are typed by the player. They never leave the reader, and a quest that
cannot be told without such a name is skipped for the next one.

## Files
- `tables.py` takes the words, quests, names and lists out of the installed game. It needs `ilspycmd` (the numbers of the
  fields are in the code) and `UnityPy` (the lists of relics, robes and forms are objects of Unity). The game has no
  Ukrainian: names stay English there, the general words are ours.
- `proof.md` says which saves back every field and where the code of the game says the same.
