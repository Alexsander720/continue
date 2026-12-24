# Hades II (`1145350`)

## Where the saves are
`%USERPROFILE%/Saved Games/Hades II/Profile1.sav` to `Profile4.sav`, the same folder inside Proton. While a night lasts the game writes
`Profile1_Temp.sav` next to it. The card shows the file that was written last.

## What the card shows
**Where you stopped:** the Crossroads with the way the last night ended, in the words of the page Past Deeds ("Night 45, Trial of Brawn:
cleared"), or the region and the location of the night that is not over yet.

**What waits for you:** the newest thing you marked with a Forget-Me-Not and what is still missing for it ("Forget-Me-Not: Unraveling a
Fateful Bond, Nightshade 1 / 2, Thalamus 0 / 2"). Without one, a prophecy of the Fated List: one whose reward you have not taken, else
the one you are closest to, else the first one with the game's own words about what to do. A prophecy the list does not show yet is
never named.

**Facts:** the weapon and its aspect, the best time below and above, Fear, how often Frinos was petted; during a night also health,
Magick, Gold Crowns and Death Defiance.

**Nights prevailed:** in the Underworld and on the Surface.
**Collected at the Crossroads:** prophecies out of 89, incantations out of 88, Arcana cards out of 25, Grasp out of 30, Nocturnal Arms
out of 6, alternate aspects out of 18, keepsakes out of 33, familiars out of 5, bonds out of 33, entries of the Book of Shadows out of
168, fish out of 27, Chaos Trials out of 34.
**Resources:** Bones, Ashes, Psyche, Moon Dust, Nightmare, Nectar, Ambrosia, Kudos.

When a new version of the game writes its state in a way the reader does not know, the card still has the region, the number of the
night and the Fear.

## Files
- `tables.py` takes the names, the prices, the rules of the prophecies and the collections out of the scripts and texts of the installed
  game, in seven languages, and stops when the totals are no longer the ones the proof speaks about.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
