# Stardew Valley (`413150`)

## Where the saves are
- Windows: `%APPDATA%/StardewValley/Saves/<farm>_<number>/SaveGameInfo`; under Proton the same inside its Windows folder.
- The native Linux version: `~/.config/StardewValley/Saves/`

The card shows the farm that was saved last. Only `SaveGameInfo` is read, the small file the list of saves in the game is made of.
What lies only in the big save (gifts to the museum, golden walnuts, special orders) is not shown.

## What the card shows
**Where you stopped:** the date as the list of saves writes it, "Day 18 of Spring, Year 1", and the newest quest of the journal
with its objective: "Smelting", "Use your furnace to smelt a Copper Bar."

**Facts:** gold; the lowest floor of the mines out of 120 and the floor of the Skull Cavern once you have been there; the rooms of
the Community Center out of 6 (not for members of Joja).

**Skills:** the five of them out of 10.

**Collections:** things shipped, fish, artifacts, minerals, dishes cooked and things crafted, great friends and stardrops, each out
of all the game has.

The names of the player, the farm and the animals are never shown.

## Files
- `tables.py` takes the words in six languages, the quests and the lists of every collection out of the files of the game; `xnb.py`
  reads their format. Nothing is run. The game has no Ukrainian: names stay English there, common words are ours.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
