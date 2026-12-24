# Hades (`1145360`)

## Where the saves are
`%USERPROFILE%/Saved Games/Hades/Profile1.sav` to `Profile4.sav`, the same folder inside Proton. While an escape attempt lasts the game
writes `Profile1_Temp.sav` next to it. The card shows the file that was written last.

## What the card shows
**Where you stopped:** the House of Hades with the way the last attempt ended, in the words of the Security Log ("Escape attempt 31:
slain by the Champions of Elysium"), or the region and the chamber of the attempt that is not over yet.

**What waits for you:** a prophecy of the Fated List whose reward you have not taken, else the one you are closest to, counted as the
list counts it ("Closest prophecy: God of the Sea, 11 / 13"). A prophecy the list does not show yet is never named.

**Facts:** the weapon and its aspect, successful escapes, best time, Heat, how often Cerberus was petted; inside an attempt also health,
Charon's Obol and Death Defiance.

**Collected in the House:** prophecies out of 55, codex entries out of 121, keepsakes out of 25, companions out of 6, Infernal Arms out
of 6, alternate aspects out of 18, talents of the Mirror of Night out of 24, river denizens out of 18.
**Resources:** Darkness, Gemstones, Chthonic Keys, Nectar, Ambrosia, Titan Blood, Diamonds.

When a new version of the game writes its state in a way the reader does not know, the card still has the region, the number of the
attempt and the Heat.

## Files
- `tables.py` takes the names, the rules of the prophecies and the collections out of the scripts and texts of the installed game, in
  six languages, and stops when the totals are no longer the ones the proof speaks about. The game has no Ukrainian: names stay
  English there, ordinary words are ours.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
