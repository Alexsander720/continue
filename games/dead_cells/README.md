# Dead Cells (`588650`)

## Where the saves are
- `save/user_<slot>.dat` in the folder of the game, on Windows and on Linux.
- The copy of the Steam Cloud: `<Steam>/userdata/<account>/588650/remote/`

The card shows the slot that was saved last. Saves of 2018 and of today's version are read.

## What the card shows
**Where you stopped:** the biome of the run, "Toxic Sewers", and how many boss cells are switched on, "2 Boss Stem Cells activated".
Between two biomes it is the passage. Without a run in progress there is no place.

**Facts:** runs and wins, how long this run lasts and the gold in it, enemies killed and cells earned in all runs.

**Progress:** runes, boss cells, biomes, weapons, skills, mutations and outfits, each out of all there is. Things of an add-on count for
those who have it.

Health, scrolls and weapons in hand are not shown: the save keeps them as they were at the entrance to the biome.

## Files
- `tables.py` takes the names in six languages and the lists of everything that can be unlocked out of `res.pak`. Nothing is run. The
  game has no Ukrainian: names stay English there, common words are ours.
- `proof.md` says what backs every field, `SOURCE.md` where the stages come from.
