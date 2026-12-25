# It Takes Two (`1426210`)

## Where the save is
`%LOCALAPPDATA%/ItTakesTwo/SaveData.Nuts`, on the Steam Deck the same folder inside Proton. There is one file for both players. It is one
JSON object, not encrypted. Until the first checkpoint it holds only settings, and there is no card.

## What the card shows
**Where you stopped:** the part of the chapter and the chapter under the game's own names: "Spaced Out", "Rose's Room".

**Chapter** out of the seven that can be played.
**Minigames of this chapter** and **Minigames:** how many you have found, here and in the whole game.
**Total wins:** who has won more minigames, May or Cody.

**Left in this chapter** names the minigames that are still to be found. It is off until you switch it on.

Names come in the languages of the game. In Ukrainian the chapters keep their English names; the few words around them are ours.

## Files
- `tables.py` takes the lists and the names out of the installed game. It stops when the game has another number of anything.
- `proof.md` says what backs every field, `SOURCE.md` where the stages come from.
