# Balatro: what proves each field

- **AppID:** `2379780`
- **Format:** Lua tables packed with raw DEFLATE (`engine/string_packer.lua`). They are parsed as data; nothing is executed.
- **Stages:** 13 saves of one profile taken inside a round, 12 more as cross checks (see `SOURCE.md`).

| Card | Field in the save | First stage | Last stage | Why it is right |
|---|---|---|---|---|
| Place | `GAME.round_resets.ante`, `GAME.win_ante` | Ante 1/8 | Ante 1/8 of the third run | Goes 1, 2, 4, 8 within a run and starts again |
| Chapter | `BLIND.config_blind`, or the first of `blind_choices` that still stands | Small Blind | The Window | The same name the game writes on the blind |
| Objective | `BLIND.chips`, or the amount of the next blind | 300 | 600 | See below |
| Deck, stake | `BACK.key`, `GAME.stake` | Red Deck, White Stake | Ghost Deck, Red Stake | Change with the run |
| Money | `GAME.dollars` | $4 | $0 | Earned and spent |
| Jokers | cards in `cardAreas.jokers`, `config.card_limit` | 0 / 5 | 2 / 5 | Grow with every purchase |
| Hands | `GAME.current_round.hands_left` | 4 | 3 | One less after every hand |
| Wins | `career_stats.c_wins` | 0 | 1 | Up once, with the won run |
| Collection | `progress.discovered` | 2 / 340 | 27 / 340 | Up with every new card |
| Challenges | `progress.challenges` | 0 / 20 | 1 / 20 | Up with the won challenge |
| Joker Stickers | `progress.joker_stickers` | 0 / 1,200 | 9 / 1,200 | Up with the won run |
| Deck Stake Wins | `progress.deck_stakes` | 0 / 120 | 3 / 120 | Up with the won run: green counts for white and red too |
| Best ante, rounds | `high_scores.furthest_ante`, `career_stats.c_rounds` | 1, 1 | 9, 33 | Never go down |

## The score to beat
Inside a round the game keeps the number itself. In the shop and on the page where a blind is chosen it does not, so the
reader counts it the way `get_blind_amount` does: a table for antes 1-8, a formula from ante 9 on, times the blind's own
factor and the deck's scaling.

- The number counted before a round is the number the game then writes: 450, 600, 800, 1,200, 1,600 on White Stake;
  900, 2,600, 8,000, 20,000 on Green Stake; The Needle asks for a single amount, Cerulean Bell for a double one.
- The game's own function was called for antes -1 to 40, all three speeds of growth and four factors: 480 numbers, no
  difference.

## Between rounds
`GAME.facing_blind` is set only while a round is played. Right after a boss is beaten the save still holds the old blind and
already the next ante; the card then shows the small blind of that ante (`lab_43_blue_won`).
