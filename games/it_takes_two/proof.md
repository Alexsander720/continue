# It Takes Two: what proves each field

- **AppID:** `1426210`
- **Format:** `SaveData.Nuts`, one JSON object with a byte order mark; every value is a text. Not encrypted.
- **Stages:** two saves with the same id of a profile, four days apart, and a finished save of another player (`SOURCE.md`).

| Card | Key | Stage 1 | Stage 2 | Cross check |
|---|---|---|---|---|
| Part of the chapter | `LastSaveChapter` | Spaced Out | A Blast from the Past | Rehearsal |
| Chapter | the group of that row | 3 of 7 | 4 of 7 | 7 of 7 |
| Minigames of the chapter | `Minigame.<id>` | 1 of 7 | 0 of 2 | 5 of 5 |
| Minigames | `Minigame.<id>` | 5 of 25 | 8 of 25 | 25 of 25 |
| Wins of May | `MinigameCounter.<id>_MayWinsData` | 5 | 5 | 2 |
| Wins of Cody | `MinigameCounter.<id>_CodyWinsData` | 2 | 8 | 6 |

## Proven by the files of the game
- **Chapters and their parts:** `DefaultChapterSelect.ini` lists 8 groups and 62 rows, 25 of them minigames. Seven groups start with a row of
  the list. The eighth, "Basement", has no row at all and cannot be chosen, so the card counts seven.
- **Minigames of a chapter:** the script `ChapterSelectPickerWidget.as` draws the page "Chapter Select" and counts, group by group, the rows
  whose minigame is unlocked. The card does the same. `MinigameComp.as` unlocks a minigame when the players come upon it, so the number says
  "found", not "won".
- **Wins:** the same script keeps two numbers for every minigame and player, the wins and the best score. The scoreboard of the game calls
  the first one "Total Wins". The card adds them up.

## Not shown
- `LastSaveProgressPoint` is the exact checkpoint. The game has no name for it.
- `FurthestUnlockedChapter` may be far ahead of the place where you play.
- `HavePlayed` says only that a minigame was started.
