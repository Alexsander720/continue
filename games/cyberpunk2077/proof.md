# Cyberpunk 2077: what proves each field

- **AppID:** `1091500`
- **Format:** `metadata.9.json`, plain JSON; everything is in `Data/metadata`.
- **Stages:** five descriptions of one playthrough, and four of another player with Phantom Liberty to check them against (`SOURCE.md`).

| Card | Field | Stages 1 to 5 |
|---|---|---|
| Place | `locationName` | Arroyo, North Oak, Arroyo, Little China, Biotechnica Flats |
| Tracked job | `trackedQuest` | Sinnerman; Down on the Street; Nocturne Op55N1; Gig: Bloodsport; Quadra Type-66 "Javelina" |
| Objective | `trackedQuestEntry` | Sit and wait for Bill Jablonsky; Meet with Takemura; Meet Hanako at Embers; ... |
| Main job | `mainQuest` | Down on the Street in 1 and 2, Nocturne Op55N1 from 3 on; shown when another job is tracked (1, 4, 5) |
| Level | `level` | 20, 31, 36, 43, 50 |
| Street Cred | `streetCred` | 35, 50, 50, 50, 50 |
| V's lifepath | `lifePath` | Streetkid; Corpo in the other playthrough |
| Gigs | `finishedQuests` | 4, 21, 25, 38, 65 of 72; 41 of 81 with the expansion |
| Assaults in progress | the same | 10, 33, 39, 73, 101 of 114 |
| Reported crimes | the same | 1, 13, 13, 19, 26 of 26 |
| Suspected organized crime | the same | 3, 6, 7, 10, 14 of 17 |
| Cyberpsychos | the same | 1, 9, 10, 12, 16 of 17 |
| Watson | the same | 11, 36, 39, 55, 58 of 59 |
| Westbrook | the same | 2, 4, 8, 29, 29 of 30 |
| City Center | the same | 0, 0, 0, 6, 17 of 17 |
| Heywood | the same | 1, 1, 2, 4, 30 of 31 |
| Santo Domingo | the same | 4, 14, 15, 24, 40 of 40 |
| Pacifica | the same | 0, 0, 2, 3, 12 of 13 |
| Badlands | the same | 0, 18, 18, 19, 20 of 36 |
| Dogtown | the same | 3 of 8 in the other playthrough |
| Body, Reflexes, Technical Ability, Intelligence | `strength`, `reflexes`, `technicalAbility`, `intelligence` | 10 to 20, 10 to 20, 8 to 20, 6 to 7 |
| Cool | `cool` | 4 in all five; 16 in the other playthrough |
| Play time | `playTime` | 72 930 to 213 295 seconds |

Every gig and every scanner hustle that the nine lists of finished jobs name is in the table. The only other name of that kind is
`ma_wat_kab_10`, a hidden stash without a counter.

## Proven by the files of the game
Nothing of what `tables.py` reads is encrypted.
- **Names:** the description has the number of a text (`LocKey#10959`), and the texts of the game are lists of such numbers. The names of the
  places are those of the records of districts in `tweakdb_ep1.bin`. "Unknown", the name of cyberspace, is left out.
- **Objectives:** `trackedQuestEntry` is a path in the journal of the game (`cooked_journal.journal`), which has the line for it.
- **What counts for a district:** the quest graphs add one to `wat_achievement`, `wbr_achievement` and so on when a gig or a hustle ends, and
  another node gives the achievement at 59, 30, 17, 31, 40, 13 and 36 (Dogtown: 8). A gig has the node in a graph of its own; the small
  activities of a part of the city share one, and `tables.py` goes back from it to all of them. The numbers agree in all eight
  districts. The game also has a graph that repairs the counter of Santo Domingo in old saves: it lists the same 40.
- **Whose job it is:** the districts follow the game and not the names of the files: `sts_pac_wwd_05` counts for Santo Domingo, `sts_hey_rey_09`
  for Westbrook.
- **Gigs:** 69 count for the districts. Three more came with patch 1.5 ("Concrete Cage Trap", "Nasty Hangover", "Desperate Measures"), and
  "Waiting for Dodger" of the expansion counts for no achievement either; they are jobs like the others, so they are among the 72 and 81.
  "Hothead" has a page in the journal and no quest, so nobody can do it.
- **Kinds of hustles:** the pin of each on the map. Cyberpsychos are the jobs of that type in the journal, 17 like in the achievement.
- **Lifepath:** never changes in a playthrough; the three names are those of the first page of the game.

## Left out
Difficulty and the look of V: the player knows them. Side jobs: the journal has no list the game itself would count. Vehicles, tarot
graffiti and money are only in `sav.dat`.
