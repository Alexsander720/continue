# Hollow Knight (`367520`)

## Where the saves are
- Windows: `%USERPROFILE%/AppData/LocalLow/Team Cherry/Hollow Knight/user1.dat` to `user4.dat`, the same folder inside Proton.
- The native Linux version: `~/.config/unity3d/Team Cherry/Hollow Knight/`

The card shows the slot that was saved last. The copies the game puts next to them (`user1_1.5.78.dat`, `user1.dat.bak1`) are
not read.

## What the card shows
**Where you stopped:** the zone, as in the save menu of the game. A game in the Steel Soul mode says so, and says when it is over.

**What waits for you:** after a death the Shade stays where you fell, with all your Geo. The card names its zone and the sum until
the Shade is beaten.

**Facts:** the percentage, masks out of 9, soul vessels out of 3, the nail by its name, Geo, the time played.

**Hallownest:** Dreamers out of 3, bosses out of 15, warrior dreams out of 7, charms out of 40, grubs out of 46, the Hunter's Journal,
trials of the Colosseum of Fools out of 3, Pantheons out of 5.
**Powers:** abilities out of 7, spells out of 6, nail arts out of 3, Essence out of 2,400.
A counter appears with the first thing found. In the Godseeker mode, where everything is given at the start, only the Pantheons count.

## Files
- `tables.py` takes the categories, totals and zones out of the code of the game and compares our words with the achievements Steam
  lists. The names of the zones and nails are in English and Russian; other languages show the English ones, because the game keeps
  its texts packed and the script does not open them.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
