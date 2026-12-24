# Stardew Valley: what proves each field

- **AppID:** `413150`
- **Format:** plain XML, the class `Farmer` of the game.
- **Stages:** two mornings of one farm (version 1.5.6), the same farm played on in the lab (1.6.15), two cross checks (before 1.3).

| Card | Field | Stages 1, 2, 3 | Cross checks |
|---|---|---|---|
| Date | `dayOfMonthForSaveGame`, `seasonForSaveGame`, `yearForSaveGame` | Spring 17, Spring 18, Fall 1 of year 1 | Fall 1, Fall 2 of year 2 |
| Quest and objective | `questLog` | Deeper In The Mine; Smelting; Blackberry Basket | A Soldier's Star |
| Gold | `money` | 1,477; 3,549; 15,549 | 208,525; 164,870 |
| Mines, Skull Cavern | `deepestMineLevel` | 11; 11; 120 and 13 | 120 and 31 |
| Community Center | `mailReceived`: `ccPantry` and five more | 0; 0; 2 | 3 |
| Skills | `farmingLevel` and four more | 2 1 1 4 1; the same; 6 5 5 7 7 | 10 9 8 9 8 |
| Shipped | `basicShipped` | 13; 13; 59 | 68; 69 |
| Fish | `fishCaught` | 16; 16; 45 | 34 |
| Artifacts, minerals | `archaeologyFound`, `mineralsFound` | 2, 3; 2, 3; 15, 20 | 21, 42 |
| Cooking | `cookingRecipes`, `recipesCooked` | 0; 0; 17 | 1 |
| Crafting | `craftingRecipes` | 5; 6; 42 | 17 |
| Great friends | `friendshipData`, before version 1.3 `friendships` | 0; 0; 3 | 0 |
| Stardrops | seven letters | 0; 0; 4 | 3 |
| Play time | `millisecondsPlayed` | 3 h 28 min; 3 h 40 min; 33 h 40 min | 37 h 18 min; 37 h 32 min |

## The game says the same
A small program (not part of this repository) loads `Stardew Valley.dll` of version 1.6.15 without starting the game: no window, no
Steam, no folder of saves. The game's own `SaveSerializer` reads each record, its own `SaveMigrator_1_6` brings the old ones up to date, and
then its own code is asked: `Utility.getDateStringFor`, the title and the objective of every quest in six languages,
`getFarmerItemsShippedPercent`, `getFishCaughtPercent`, `getCookedRecipesPercent`, `getCraftedRecipesPercent`, `getMaxedFriendshipPercent`,
`numStardropsFound`. The answers are written down in `test_reader.py`; the card gives the same for every record.

The third stage is made there too: on the record of stage 2 the program calls what the game calls while one plays: `gainExperience`,
`shippedBasic`, `caughtFish`, `foundArtifact`, `foundMineral`, `cookedRecipe`, `completeQuest`, `addQuest`. The floor, the money, the date, the
friendship points and the letters are set by hand. The game writes the record itself, so it also shows the form of version 1.6, in which the things
of a collection are texts instead of numbers.

## Proven by the code
- **The date:** the record is written before the season changes, so the last evening of summer is "day 29". `Utility.getDateStringFor`
  makes the first day of fall out of it, and so does the card.
- **The journal** (`QuestLog`) shows the last quest of the list first. Jobs from the board have no number and texts made on the spot; the card
  leaves them out, as well as finished quests that wait for their reward. "27/28 people greeted" is `total` without those who are still in
  `whoToGreet`; the slimes and the lost things have their own lines too (`SlayMonsterQuest`, `LostItemQuest`).
- **The mines** end at `MineShaft.bottomOfMineLevel`, 120. Deeper floors are the Skull Cavern, counted from there.
- **The Community Center** is `Game1.hasCompletedCommunityCenter`: six letters. A member of Joja gets the same letters for money, so the
  card shows no rooms then.
- **What belongs to a collection:** the pages of `CollectionsPage` and the functions above. Great friends are ten hearts, or the eight that a
  villager you may marry gives before the wedding.

## Totals
`tables.py` applies the same rules to `Data/Objects`, `Data/CookingRecipes`, `Data/CraftingRecipes` and `Data/Characters`: 154 things to ship, 72
fish, 42 artifacts, 53 minerals, 81 dishes, 149 things to craft (the wedding ring does not count), 34 friends. Things of mods are not counted.
