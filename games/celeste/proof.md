# Celeste: what proves each field

- **AppID:** `504230`
- **Format:** plain XML, the class `SaveData` of the game.
- **Stages:** two saves of one player, three cross checks of another one (see `SOURCE.md`).

| Card | Field | Stages 1 and 2 | Cross checks |
|---|---|---|---|
| Place | `CurrentSession/Area` or `LastArea` | Celestial Resort, The Summit | Farewell, Mirror Temple, Farewell |
| Chapter, side, checkpoint | the same and `LevelFlags` | Chapter 3; Chapter 7 - C-Side | Chapter 9 - Power Source; Chapter 5 - C-Side; Chapter 9 - Event Horizon |
| Strawberries | `TotalStrawberries` without golden ones | 7, 175 | 104 |
| Golden berries | `TotalGoldenStrawberries` | 0, 2 | 0 |
| Cassettes | `AreaStats/Cassette` | 0, 8 | 8 |
| Crystal hearts, three sides | `AreaModeStats/HeartGem` | 0, 0, 0; 8, 8, 6 | 8, 8, 4 |
| Deaths | `TotalDeaths` | 407, 16,281 | 13,983, 14,557, 15,455 |
| Play time | `Time`, ten million to a second | 1 h 57 min, 59 h 21 min | 51 h, 52 h 32 min, 54 h 49 min |

## Proven by the code
- **Where "Continue" leads:** `OuiFileSelectSlot.OnContinueSelected`. A session with `InArea` goes on. Otherwise a save without a
  finished Prologue begins there, and the map opens with `LastArea`, or with `UnlockedAreas` when the session has just finished its
  chapter for the first time (`Session.ShouldAdvance`).
- **The last checkpoint:** the picture on the page "Return to Map" (`ReturnMapHint`): the last one in the list of the chapter that
  was visited in this climb (`LevelFlags`) and is open in the statistics (`Checkpoints`). A checkpoint of an earlier climb does
  not count: "Return to Map" would lose what came after it.
- **The number of the chapter:** `AreaKey.ChapterIndex` leaves out the Prologue and the Epilogue, so Core is 8 and Farewell 9.
- **Berries of the chapter:** `OuiChapterPanel` and the journal show the berries of the A-side, and how many there are only when
  `Completed` is set. The game adds a golden berry to the same number (21/20); the card counts it apart.

## Totals
`tables.py` counts what lies in the maps: 175 red berries, the number `SaveData.MaxStrawberries` knows, 25 golden berries and the
winged one, eight cassettes. With the berry on the moon it makes 202, `MaxStrawberriesDLC`. A chapter with a cassette has a heart
on each of its three sides: 24, the number `SaveData` compares with. The list of checkpoints in the program has exactly the rooms
in which the maps have a checkpoint; `tables.py` stops when they differ.

The moon berry is a secret of the game. The card does not count it among the red ones and does not tell about it.
