# Crash Bandicoot N. Sane Trilogy (`731490`)

## Where the saves are
`%APPDATA%/Crash Bandicoot(TM) N. Sane Trilogy/`, the same folder inside Proton, and the Steam copies in `userdata/<id>/731490/remote/`.
Every slot is a file of its own, `ALCHEMYXSAVE_0.sav` to `ALCHEMYXSAVE_11.sav` (also `SAVE_*.sav`): 0 to 3 belong to the first game, 4 to 7
to the second, 8 to 11 to the third. The card shows the slot that was written last; a slot that was never played gives way to one that was.
The files are not encrypted.

## What the card shows
**Where you stopped:** the last level or boss, which game of the trilogy it belongs to and, while the gem or crystal it speaks about is still
missing, the hint of the game's own loading screen: "Bone Yard", "Crash Bandicoot 3: Warped", "Unlock a new path by earning the Red Gem
elsewhere."

**Facts:** completion, the next boss, lives, the best time on that level and the time for the next relic.

**On this level:** the crystal, the gems, the key and the relic that lie there; what is not found yet is dimmed.
**Collectibles:** levels, crystals, gems, relics (and how many of them are sapphire, gold and platinum), keys and bosses, out of all there
are in that game.
**Colored gems:** as in the menu of the game, once you have the first one.
**Trilogy:** how far the other two games are.

The initials of the time records never leave the reader.

## Files
- `tables.py` takes the names of the levels, the hints, what lies in each level and the times of the relics out of the installed game. It
  stops when the sums differ from the numbers the achievements ask for. `tools/alchemy.py` reads the archives; no other module is needed.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
