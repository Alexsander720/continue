# Little Nightmares II (`860510`)

## Where the saves are
`%LOCALAPPDATA%/Helios/Saved/SaveGames/`, the same folder inside Proton, and in the folder of the game `Helios/Saved/SaveGames/` and
`EnhancedEdition/Helios/Saved/SaveGames/`: the places Steam's cloud takes the files from. `ProgressionMetaData_<slot>.sav` holds the numbers of a slot,
`MetaData.sav` the hats and the remains of the whole profile; on Steam the number of the account stands in both names. The card takes the slot
that was written last and the profile next to it. The files are not encrypted. The Enhanced Edition is a second program under the same
AppID and calls everything the same.

## What the card shows
**Where you stopped:** the chapter.

**Remains here** and **Remains:** found in this chapter and in the whole game, out of 18.
**Hats:** a picture of every hat you have, and how many of the nine that the achievement counts.
**Hand in hand:** how long Mono has held Six by the hand.
**Deaths.** Off until you switch them on: enemies defeated, things broken and the play time.

Nothing is shown before it is found: no empty places for hats, no line for remains before the first one.

## Files
- `tables.py` writes the words. The archive of the game is encrypted and stays closed, so they are our own, in all seven languages, with the
  nouns that the achievements use on Steam. The script stops when Steam says them in another way.
- `proof.md` says what backs every field, `SOURCE.md` where the stages come from.
