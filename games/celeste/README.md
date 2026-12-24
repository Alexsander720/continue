# Celeste (`504230`)

## Where the saves are
- Windows and Proton: `Saves/<slot>.celeste` in the folder of the game.
- The native Linux version: `~/.local/share/Celeste/Saves/`

The card shows the slot that was saved last. Backups and settings are not read.

## What the card shows
**Where you stopped:** the chapter, its side and the last checkpoint of the climb: "Mirror Temple", "Chapter 5 - Depths".
Between climbs it is the chapter the map opens with.

**Facts:** the red strawberries of this chapter (and how many there are, once the chapter is finished, as in the game) and
all deaths.

**Totals:** strawberries out of 175, golden berries out of 26, cassettes out of 8, crystal hearts out of 8 for every side.
Golden berries, cassettes and hearts appear with the first one found; the hearts of the B- and C-sides when these sides open.

The names of the player and of Theo's sister are never shown.

## Files
- `tables.py` takes the names in six languages out of the texts of the game, the berries, cassettes and checkpoints out of its
  maps and the order of the checkpoints out of `Celeste.exe`. Nothing is run. The game has no Ukrainian: names stay English
  there, common words are ours.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
