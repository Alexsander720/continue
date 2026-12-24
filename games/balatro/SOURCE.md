# Where the stages come from

The saves themselves stay on the author's machine (`stages/` is ignored by git); `stages.json` keeps their hashes.

## Stages of the proof: `lab_*`
A copy of the game was started from a folder of its own: no Steam libraries beside it, `APPDATA` pointing to an empty
folder, no window on the screen. A short Lua file calls the functions behind the game's own buttons (choose a deck, play a
hand, cash out, buy, leave the shop) and copies the save files after every step. One profile went through:

1. Red Deck, White Stake: antes 1 and 2, every round.
2. Blue Deck, Green Stake: a won run up to ante 9.
3. The challenge "The Omelette": won.
4. Ghost Deck, Red Stake: ante 1, then a lost run.

To get through the later antes the script lowers the score a blind asks for right before the hand that beats it. The stages
were copied before that moment, so the goals in them are the game's own.

## Cross checks
- `stage_01` - `stage_03`: three commits of a public profile backup, `https://github.com/jamesshenry/dotfiles`
  (`cdebf4da` 2025-05-30, `d4bf6a7f` 2025-06-10, `6cf5e280` 2025-07-03).
- `crosscheck_owner`: a separate profile with 30 wins and 4,522 rounds.
