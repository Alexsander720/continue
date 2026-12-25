# Until Dawn: what proves each field

- **AppID:** `2172010`
- **Format:** `SaveGame<n>.sav`, an Unreal GVAS file, not encrypted.
- **Stages:** four saves of one player from the fifth to the ninth chapter, and three saves of other players (`SOURCE.md`).

| Card | Field of the save | Prey | Psychosis | Revelation | Despair | Other players |
|---|---|---|---|---|---|---|
| Episode | `GameSaveVersionData.ChapterNameKey` | Prey | Psychosis | Revelation | Despair | Haunted, Resolution, Repentance |
| Alive | `GlobalStateSaveData.StateBools`, `Callforward<Name>Dead` | 8 | 8 | 8 | 8 | 8, 4, 8 |
| Clues | `GameSaveData.ClueTracker` | 35 | 37 | 70 | 75 | 13, 79, 79 |
| Totems | `GameSaveData.TotemTracker` | 16 | 18 | 25 | 28 | 10, 36, 36 |
| Butterfly effects | `GameSaveData.ButterflyTracker` | 9 | 11 | 19 | 20 | 6, 22, 22 |

## Proven by the files of the game
- **Found or not:** the lists hold every clue and totem from the start; `Locked` is one that is not found yet. The other four words say whether you
  have looked at it.
- **79 clues and their lines:** `DT_ClueData` has 79 rows, `DT_ClueLineData` sorts them into three lines of 20, 27 and 32.
- **36 totems and their kinds:** `DT_TotemData` has 36 rows, `DT_TotemCollections` six kinds of six.
- **22 events:** `DT_ButterflyEvents` has 22 rows. The save lists only those that have already happened.
- **The eight friends:** one switch each. The card shows nobody at all if a switch is missing or stands there twice.

A finished save of another player holds 79, 36 and 22, the same numbers as the tables.

## Not shown
- The number of the chapter: `LevelData.Act` counts something else and no file explains it.
- What a butterfly effect will lead to, and what a totem foretells: that is the story.
