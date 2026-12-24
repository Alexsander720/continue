# Nine Sols (`1809540`)

## Where the saves are
`%USERPROFILE%/AppData/LocalLow/RedCandleGames/NineSols/saveslot0/flags.sav` and the other slots next to it, the same folder inside
Proton. The first versions of the game wrote `flags.txt` and `meta.txt` instead; they are read too.

The card shows the slot that was saved last. `saveslot0_BeforeNoReturnPoint` is a copy that the game keeps for itself and is not read.

## What the card shows
**Where you stopped:** the zone, by the title the game writes on the save slot. After an ending the card says that the story is
completed, and in the boss mode it says Battle Memories.

**What waits for you:** after a death your drops stay where you fell; the card names the zone and the sum of Jin until you pick them
up. Otherwise it says what is left in the zone you are in: resources, information, minibosses. As in the game, only after you
have the map chip of that zone.

**Facts:** level, skill points that are not spent yet, Jin, deaths, the time played.

**New Kunlun:** Sol Seals out of 8, minibosses out of 13, resources out of 150, information out of 46, pages of the database out of 74.
**Status:** skills out of 36, jades out of 28, arrows out of 9 (three arrows, three levels each), poisons brought to Shennong out of 15.
A counter appears with the first thing found. Battle Memories, where everything is given at the start, shows only the zone and the time.

## Files
- `tables.py` takes the zones, the counters of the map, the collections and the words out of the installed game, in all seven
  languages of the card, and stops when the totals are no longer the ones the proof speaks about.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
