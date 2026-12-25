# Little Nightmares II: what proves each field

- **AppID:** `860510`
- **Format:** GVAS, class `HeliosSave`: lists of named values ("chalkboards"). Not encrypted.
- **Stages:** five saves of one finished profile whose owner went back into every chapter, in the order of their play time (`SOURCE.md`).

| Card | Field | Stages 1 to 5 |
|---|---|---|
| Chapter | `SaveSlotName` | Transmission, Wilderness, School, Pale City, Hospital |
| Deaths | `Deaths` | 290, 310, 336, 401, 419 |
| Hand in hand | `TimeHandHeld`, seconds | 91, 91, 200, 201, 239 |
| Enemies defeated | `EnemiesKilled` | 91, 91, 96, 135, 144 |
| Things broken | `BrokenItems` | 145, 174, 177, 187, 193 |
| Play time | `CurrentPlayTime`, seconds | 33385, 36575, 40207, 43669, 46802 |
| Remains here | `Collectibles/1` | none in this chapter, 4 of 4, 6 of 6, 4 of 4, 4 of 4 |
| Remains | `Collectibles/1` | 18 of 18 |
| Hats | `Collectibles/0` | 9 of 9, and the Nome's hat, which the achievement does not count |

## Proven by the save itself
The profile keeps what every achievement still needs, as lists of the same names (`AchievementReferences`).

- **Remains of a chapter:** the lists of "find all remains" for the Wilderness, the School, the Hospital and the Pale City have 4, 6, 4 and 4
  names, and together they are the list for all 18. The names carry the chapter as well (`KID_SCHOOL_LOCKER`), except `KID_1`, which stands in
  the list of the Pale City.
- **Hats that count:** the list for all hats has nine names. Mono's own paper bag and the two hats that were sold apart are not in it; they are
  shown as pictures and do not change the number.
- **Names of the numbers:** `Deaths`, `BrokenItems`, `EnemiesKilled`, `TimeHandHeld` and `CurrentPlayTime` are the names in the file.

## Words
The names of the chapters are the nouns of the achievements on Steam ("Find all the glitching remains in the school"). The save calls a hat by
a word such as `MASK_MAILMAN`; the card says it in the player's language.

## Not proven here
All five saves have everything found, so no stage shows a number of finds growing. `test_reader.py` covers the way there with files it builds.
