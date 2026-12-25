# Ghost of Tsushima DIRECTOR'S CUT: what proves each field

- **AppID:** `2215430`
- **Format:** version 334, not encrypted: a plain picture of what the game keeps in memory. The second number of the file is its length.
- **Stages:** seven slots of one playthrough. The first one, from the night of the landing, has no map yet and is a cross check.

| Card | Field | Stages 1 to 7 |
|---|---|---|
| Place | the island and the point where Jin stands, looked up in the zones of the map | none, Komoda Town, Hiyoshi, Hiyoshi, Umugi, Kushi Grasslands, Kin |
| Chapter | the tale that is tracked, or the act | Prologue; Escape Komoda; The Tale of Sensei Ishikawa; Act II; The Six Blades of Kojiro; The Conspirator; Act IV |
| Objective | the first step of that tale that is running and has a line | none; Choose your horse; Go with Sensei Ishikawa; none; Locate the Straw Hat Assassins in Toyotama; Follow Masako; none |
| Legend | finished rewards of the legend | 0, 0, 0, 4, 6, 8, 10 |
| Stances | the step that teaches each | 1, 1, 1, 3, 4, 4, 4 |
| Sakai Katana | finished upgrades | 0, 0, 0, 2, 3, 4, 6 of 6 |
| Jin's Journey | tales that are over | 0, 0, 1, 10, 14, 16, 24 of 24 |
| Tales of Tsushima | steps of the achievement | 0, 0, 0, 9, 32, 49, 60 of 61 |
| Mythic Tales | the same | 0, 0, 0, 1, 4, 4, 7 of 7 |
| Inari shrines | the same | 0, 0, 0, 2, 8, 27, 44 of 49 |
| Hot springs | the same | 0, 0, 0, 3, 8, 10, 16 of 18 |
| Haiku | the same | 0, 0, 0, 2, 3, 12, 18 of 19 |
| Bamboo strikes | the same | 0, 0, 1, 1, 6, 12, 16 of 16 |
| Shinto shrines | the same | 0, 0, 0, 2, 4, 8, 13 of 16 |
| Lighthouses | the same | 0, 0, 0, 2, 3, 4, 7 of 8 |
| Pillars of Honor | the same | 0, 0, 0, 1, 1, 7, 21 of 23 |
| Duels | the same | 0, 0, 1, 3, 9, 14, 25 of 25 |
| Occupied locations | the mark of a freed place | 0, 0, 0, 9, 21, 29, 56 of 56 |
| Sashimono banners | the same steps | 0, 0, 0, 0, 4, 13, 41 of 80 |
| Mongol artifacts | the same | 0, 0, 1, 3, 8, 16, 29 of 50 |
| Records | the same | 0, 0, 1, 2, 14, 17, 21 of 40 |
| Singing crickets | the same | 0, 0, 0, 2, 4, 8, 9 of 20 |
| Iki Island | the same | only in 7: 9 of 9, 6 of 8, 6 of 6, 5 of 5, 9 of 9, 7 of 8, 14 of 25, 4 of 30 |
| Technique points | the third number of `Talent` | 0, 0, 0, 0, 2, 1, 1; they are spent |
| Supplies, flowers | the bag | 0, 43, 289, 252, 696, 937, 2 074 and 0, 0, 9, 26, 71, 103, 13; both are spent |

The slot keeps some of these numbers a second time, among the numbers of the player, and they agree in every stage: `OmamoriSlotPiece` is
the count of Inari shrines (2, 8, 27, 44), `SamuraiPoint` the bamboo strikes of both islands (1, 1, 6, 12, 20), `HealthPiece` the hot
springs of both (3, 8, 10, 18), `CharmedCats`, `CharmedDeer` and `CharmedMonkeys` the nine sanctuaries (3, 3 and 3).

## Proven by the files of the game
Nothing of what `tables.py` reads is encrypted.
- **Steps:** `game.sprig.xpps` holds a tree of 14 207 steps with their names. A slot holds the state of each: 0 not reached, 1 waiting,
  2 finished (255 stands in the rows nobody uses). A name is written as a number, see `name_hash()` in `tools/sucker_punch.py`; all names of the
  tree give the numbers that stand in the slot.
- **What counts:** the condition of the achievement, or every step that adds to the number the achievement asks for. The totals are those
  of the game. Six Tales of Tsushima end in one of two ways, and the condition takes either.
- **Occupied locations:** the only list without a condition of its own; the game marks a place with `0x20` when it is freed.
- **A tale of the story is over** when it has finished steps and none that is waiting: the steps of the ways not taken stay at 0.
- **The katana** has a seventh upgrade in a second playthrough only, so the card says "of 7" there and "of 6" before.
- **Objectives** are the lines the game shows for the running step of the tracked tale. One full stop at the end of a line is left out.
- **Places:** `tsu.xpps` holds the volumes behind the names that appear when you enter a place. The card takes the smallest one around
  the point; the region comes from the borders of the counties.

## Left out
Charm slots: they follow from the Inari shrines, which the card counts. Health and resolve: the player sees them at once. Play time: the
slot has none.
