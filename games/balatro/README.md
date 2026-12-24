# Balatro (`2379780`)

## Where the saves are
- **Windows:** `%APPDATA%/Balatro/<profile>/{profile,save,meta}.jkr`; `settings.jkr` names the profile in use (1-3).
- **Steam Deck (Proton):** `steamapps/compatdata/2379780/pfx/drive_c/users/steamuser/AppData/Roaming/Balatro/`

`save.jkr` exists only while a run is on. The game removes it when the run is lost.

## What the card shows
**During a run:** the ante ("Ante 2/8"), the blind being played or the next one, the score it asks for; the deck and the
stake (or the challenge), money, jokers, hands left in the round, wins.

**Between runs:** the deck and the stake picked for the next run; wins, best ante, rounds.

**Always:** the four counters of the game's own profile page: Collection, Challenges, Joker Stickers, Deck Stake Wins,
with the totals the game keeps beside them.

The name of the profile is never shown.

## Files
- `tables.py` takes the names of decks, stakes, blinds and challenges out of `Balatro.exe` in six languages. The game has
  no Ukrainian, so names stay English there and only general words ("Ante", "Money") are translated.
- `draw_icons.py` draws the card backs, chips and signs: pixel art of our own in the colours of the game. A deck and a
  stake each have their picture, found by the key the save keeps (`b_blue`, `stake_8`).
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.
