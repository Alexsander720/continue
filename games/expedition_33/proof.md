# Clair Obscur: Expedition 33: what proves each field

- **AppID:** `1903340`
- **Format:** GVAS of Unreal Engine 5, not encrypted. The card reads eleven fields of it.
- **Stages:** eight of one playthrough and five cross checks of two other players, see `SOURCE.md`. The rules were also tried on 36 more
  saves of the same players.

| Card | Field | Stages 1 to 8 | Cross checks |
|---|---|---|---|
| Place | `MapToLoad`, and `LastUsedSavePoint` when it lies on that map | Spring Meadows, The Continent, Gestral Village, Stone Wave Cliffs, Monoco's Station, Old Lumière, Monolith Peak, Lumière | the maps the players name |
| Chapter | the act that begins with the last finished step of the story | I, I, I, I, II, II, II, III | I, I, III, III, Epilogue |
| Objective | the step that is going on after the last finished one | another one in every stage | the last save has none |
| Story | finished steps of `Main_GoldenPath` | 1, 2, 3, 6, 8, 9, 13, 15 of 17 | 6, 6, 15, 16, 17 |
| Levels | `CurrentLevel` of the party; Gustave leaves it after the first act | 1, 6, 40, 43, 62, 93, 139, 145 together | 66, 89, 353, 374, 374 |
| Journals | things in the bag | 0, 1, 1, 1, 1, 1, 2, 2 of 49 | 6, 9, 31, 32, 32 |
| Feet Collection | `UnlockedSkills` of Monoco | 0, 0, 0, 0, 0, 3, 3, 3 of 49 | 0, 0, 22, 22, 22 |
| Relationships | `Relationship_Level` | 0, 0, 0, 0, 1, 1, 1, 1 together | 0, 0, 22, 22, 22 |
| Esquie | `WorldMapCapacities` and his relationship | 0, 0, 0, 0, 1, 1, 2, 3 of 4 | 0, 0, 3, 3, 3 |
| Music records | things in the bag | 0 | 5, 6, 13, 15, 16 of 33 |
| Nevron quests | `QuestStatus` of ten quests | 0 | 2, 3, 5, 5, 5 of 10 |
| Lost Gestrals | amount of one thing in the bag | 0 | 1, 1, 4, 4, 4 of 9 |
| Gestral Games | prizes in the bag | 0 | 1 of 5 everywhere |
| Pictos, weapons | things in the bag | 0, 4, 5, 9, 11, 11, 16, 17 and 1, 4, 7, 7, 8, 9, 13, 13 | up to 111 and 60 |
| Chroma | `Gold` | goes up and down: it is spent | the same |
| Play time | `TimePlayed` | 11 min to 2 h 39 min | up to 29 h 2 min |

## Proven by the files of the game
Nothing of what `tables.py` reads is encrypted.
- **Totals** are the conditions of the game's own achievements (`DA_Achievement_*`): a number of things of one kind (journals, music
  records), a number of one thing (Lost Gestrals), a number of skills (Monoco), quests that are completed *or failed* (Nevrons), a prize
  of every game, level 7 of a relationship. `tables.py` counts the journals and the records in the lists of things as well
  and stops when the two numbers differ.
- **The story:** `DT_MainQuestData` says for every step which act begins when it is done. A step may stay "started" for ever when the
  story goes on without it, so only a step after the last finished one is the objective. The text of step 15 is just "…", the card shows
  no objective then.
- **The ending** is the step `EpilogueMaelle` or `EpilogueVerso` of the quest of the epilogue; its title is the one of the title screen.
- **Diving** has no ability of its own: the achievement for all abilities asks for level 6 of the relationship with Esquie.
- **Rest points** have a name in `DT_LevelData` beside the map they belong to. A save has no point where the player stands.
- **New Game+** is `FinishedGameCount`, the same field as in `DT_NewGamePlusParameters`. No public save has it, so a test covers it.

## Left out
- Totals of Pictos and weapons: the tables hold things that are not in the game.
- Difficulty: the player knows it. Expedition Flags and unspent points: the game shows them at once.
