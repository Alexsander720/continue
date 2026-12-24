# Hades II: what proves each field

- **AppID:** `1145350`
- **Format:** `SGB1`, version 18. An open header (time, region, finished nights, Fear, Grasp, all Kudos ever earned) and then the state of
  the game itself: one LZ4 block of luabins with the tables the scripts of the game work with.
- **Stages:** seven saves of one playthrough (see `SOURCE.md`). 1, 4 and 5 were made at the Crossroads, 2, 3, 6 and 7 during a night.

| Card | Field | Stages 1 to 7 |
|---|---|---|
| Region | header | Crossroads, Oceanus, Fields, Crossroads, Crossroads, Ephyra, Ephyra |
| Night | header | 5, 16, 28, 36, 45, 75, 89 |
| How it ended | `CurrentRun.RunResult`, `EndingRoomName`, `ActiveBounty` | failed in Oceanus; prevailed; Trial of Brawn: cleared (1, 4, 5) |
| Location | `CurrentRun.RunDepthCache` | 15, 27, 5, 9 (2, 3, 6, 7) |
| Health | `CurrentRun.Hero.Health`, `MaxHealth` | 105 / 105, 100 / 100, 25 / 30, 34 / 34 (2, 3, 6, 7) |
| Magick | `CurrentRun.Hero.Mana`, `MaxMana`, `ReserveManaSources` | 70 / 70, 90 / 90, 50 / 50, 54 / 54 (2, 3, 6, 7) |
| Gold Crowns | `GameState.Resources.Money` | 497, 162, 258, 385 (2, 3, 6, 7) |
| Death Defiance | `CurrentRun.Hero.LastStands` | 1, 2, 4, 3 (2, 3, 6, 7) |
| Weapon, aspect | `WeaponsCache`, `TraitCache`, or those of the hero | staff, axe, blades, Aspect of Circe, axe, Aspect of Selene, Aspect of Charon |
| Forget-Me-Not | `GameState.StoreItemPins`, `Resources` | none, then six different things; in the last stage everything for it is there |
| Next prophecy | `GameState.QuestStatus` and what each one asks for | Mindful Craft 12 of 14 (1) |
| Nights prevailed | `GameState.ClearedUnderworldRunsCache`, `ClearedSurfaceRunsCache` | 0, 0, 3, 8, 9, 13, 14 and 0, 0, 0, 1, 2, 7, 7 |
| Best times | `GameState.FastestUnderworldClearTimeCache`, `FastestSurfaceClearTimeCache` | 20:14, 16:58, 16:58, 15:35, 15:35 from stage 3; 21:55, 21:55, 18:33, 18:33 from stage 4 |
| Fear | header | 0, 0, 0, 1, 0, 5, 5 |
| Frinos petted | `GameState.FrogPetRunCount` | 0, 2, 9, 15, 20, 34, 40 |
| Prophecies | `GameState.QuestStatus` | 1, 10, 19, 28, 33, 47, 52 of 89 |
| Incantations | `GameState.WorldUpgradesAdded` | 7, 20, 36, 41, 56, 75, 77 of 88 |
| Arcana | `GameState.MetaUpgradeState`, `Unlocked` | 7, 13, 21, 25, 25, 25, 25 of 25 |
| Grasp | `GameState.MaxMetaUpgradeCostCache` | 12, 18, 26, 28, 29, 30, 30 of 30 |
| Nocturnal Arms | `GameState.WeaponsUnlocked` | 1, 5, 6, 6, 6, 6, 6 of 6 |
| Aspects | the same table | 0, 0, 1, 6, 6, 12, 12 of 18 |
| Keepsakes | `GameState.GiftPresentation` | 2, 17, 23, 24, 28, 32, 32 of 33 |
| Familiars | `GameState.FamiliarsUnlocked` | 0, 0, 2, 4, 5, 5, 5 of 5 |
| Bonds | `GameState.TextLinesRecord` | 0, 0, 0, 0, 0, 1, 10 of 33 |
| Book of Shadows | `GameState.CodexEntriesUnlockedCache` | 21, 54, 88, 103, 127, 152, 154 of 168 |
| Fish | `GameState.FishCaught` | 0, 4, 11, 13, 20, 25, 25 of 27 |
| Chaos Trials | `GameState.PackagedBountyClears` | 0, 0, 1, 3, 5, 17, 20 of 34 |
| Resources | `GameState.Resources` | rise and fall, they are spent at the Crossroads |

In every stage the header agrees with the state: as many finished nights as `RunHistory` holds one by one, the same Grasp, and as many
Kudos as `LifetimeResourcesGained` has. The Kudos of the card are the ones that are left.

## Proven by the code
The scripts of the game lie next to it as plain text.
- **How a night ended:** `ShowRunHistory` (`RunHistoryLogic.lua`) writes the text of the result (`RunHistoryData.lua`), after a defeat the
  `ResultText` of the last room or of the room it inherits from, for a walk through Oblivion the `DreamResultText`, for a trial its name
  first. The number of a night is one more than the nights before it.
- **A night that lasts:** the caches of weapons and traits are written when it ends, so before that the reader looks at `Hero.Weapons` and
  `Hero.Traits`.
- **The two bars:** `HUDLogic.lua` rounds health up and Magick down, and takes away from the maximum what a boon holds in reserve
  (stage 3: 40 of 130 Magick).
- **Forget-Me-Not:** `ResourceLogic.lua` keeps the marks in the order they were made and shows the last one first. What a thing costs is in
  the script of its shop. A boon can be marked too; it has no price, so the card goes on to the next mark.
- **Prophecies:** the list shows what has `Unlocked`, `Complete` or `CashedOut` in `QuestStatus` and ticks off the conditions of
  `QuestData.lua` one by one. The card counts the same lines. What to do is said only where the game itself says it.
- **Alternate aspects:** `GameData.AllWeaponAspects`, the list of the prophecy about them, without the six that come with their weapons.
- **Keepsakes, Grasp:** the totals 33 and 30 are also those of the two achievements about them (`AchievementData.lua`).
- **Bonds:** `GameData.AllBondForgedEvents`, the talks in which a bond is forged.
- **Frinos:** `FamiliarPresentation.lua` counts him once a night.
- **Totals:** counted from the scripts by `tables.py`, not typed in.

## Left out
Boons, hammers and the map of a night: they are gone when it ends. God Mode and Hell Mode: the player knows them. Reagents, seeds and
ores: more than thirty kinds, and the Forget-Me-Not already names the ones that are missing. Tools and decorations: the game never says
how many there are.
