# Slay the Spire (`646570`)

## Where the saves are
The game writes into its own folder, on Windows and on the Steam Deck alike:
`steamapps/common/SlayTheSpire/{saves,preferences,runs}/`

- `saves/HERO.autosave` exists only while a run is on.
- `preferences/STS…` is the profile: victories, ascension levels, the cards and relics seen.
- `runs/HERO/<time>.run` is the run history.

The second and the third profile put `1_` and `2_` in front of every name. The card shows the profile the game opens with.

## What the card shows
**During a run:** the act, the hero and the floor, the boss at the top of the map; the room you stand in, HP, gold, the
ascension level and, once the final act is open, the keys.

**Between runs:** the hero of the last run and the line of the run history: "Slain on Floor 51 by Donu and Deca".

**Always:** victories of all heroes, the percentage of the profile (from 1% on), the highest open ascension level of every
hero out of 20, and the compendium: cards and relics seen out of all there are.

The name of the profile is never shown.

## Files
- `tables.py` takes the names out of `desktop-1.0.jar` in all seven languages. Which cards and relics count, and which
  name belongs to a fight, is written only in the code, so it also reads three classes as bytes. No Java is needed.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
