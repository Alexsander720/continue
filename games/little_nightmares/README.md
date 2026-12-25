# Little Nightmares (`424840`)

## Where the saves are
In the folder of the game: `steamapps/common/Little Nightmares/Atlas/Saved/SaveGames/`, on Windows and on the Steam Deck. The Enhanced
Edition (`2149010`) keeps its own in `%LOCALAPPDATA%/Little Nightmares Enhanced Edition/Saved/SaveGames/`, or the same folder inside Proton;
each of the two games shows only its own. Both places are the ones Steam's cloud takes the files from. Every slot is a pair of files: `<account>_SaveSlot<n>.sav` holds the
world, `<account>_SaveSlot<n>_meta.sav` the few texts that the list of saves shows. The card needs only the second one, of the slot that was
written last. The files are not encrypted.

## What the card shows
**Where you stopped:** the chapter under the game's own name: "Prison", "The Residence".

**In this chapter:** the Nomes and statues that lie in it, or the bottles in the three chapters of the expansion, as in the list of chapters
of the game.
**Collectibles:** the same for the whole game, out of 13 Nomes, 10 statues and 15 bottles. A kind appears after its first find.
**Deaths**, and the play time, which is off until you switch it on.

Names come in the languages of the game: English, Russian, German, Spanish, Brazilian Portuguese and, from the Enhanced Edition, Chinese. In
Ukrainian the chapters keep their English names; the few words around them are ours.

## Files
- `tables.py` takes the names and the lists of finds out of both installed games. It stops when a game has another number of anything.
- `proof.md` says what backs every field, `SOURCE.md` where the stages come from.
