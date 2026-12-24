# Hollow Knight: what proves each field

- **AppID:** `367520`
- **Format:** JSON of the class `SaveGameData`, one .NET string with AES and base64 around it, as `GameManager.SaveGame` writes it.
- **Stages:** eight saves of one playthrough, one cross check of another player (see `SOURCE.md`).

| Card | Field of `playerData` | Stages 1 to 8 | Cross check |
|---|---|---|---|
| Place | `mapZone` | Dirtmouth, City of Tears, Teacher's Archives, Beast's Den, Greenpath, City of Tears, Black Egg, Ancient Basin | White Palace |
| Steel Soul | `permadeathMode` | on | off |
| Percentage | `completionPercentage` | 19, 23, 27, 28, 53, 70, 74, 96 | 110 |
| Masks | `maxHealthBase` | 5, 5, 5, 5, 6, 6, 6, 8 | 9 |
| Soul vessels | `MPReserveMax`, 33 for each | 0 up to stage 7, then 2 | 3 |
| Nail | `nailSmithUpgrades` | Sharpened, from stage 6 Channelled, at the end Coiled | Pure |
| Geo | `geo` | 44, 1,267, 2,505, 2,711, 4,773, 5,417, 5,524, 20,453 | 25,074 |
| Dreamers | `lurien`, `hegemol`, `monomonDefeated` | 0, 0, 2, 3, 3, 3, 3, 3 | 3 |
| Bosses | 15 flags `killed…` and `hornet…Defeated` | 4, 5, 7, 7, 8, 11, 11, 15 | 15 |
| Warrior dreams | 7 flags `killedGhost…` | 0, 0, 0, 0, 3, 5, 5, 7 | 7 |
| Charms | `charmsOwned` | 5, 6, 6, 6, 24, 28, 29, 38 | 40 |
| Grubs | `grubsCollected` | 9, 9, 9, 11, 19, 30, 30, 46 | 46 |
| Hunter's Journal | `journalEntriesCompleted` of `journalEntriesTotal` | never taken | 148 of 154 |
| Colosseum of Fools | 3 flags `colosseum…Completed` | 0 up to stage 5, then 1 | 3 |
| Pantheons | `bossDoorStateTier1` to `5`, `completed` | 0 | 2 |
| Abilities, spells, nail arts | 7 flags; 3 levels; 3 flags | 3, 4, 4, 4, 4, 6, 7, 7; 2, 2, 2, 2, 2, 3, 4, 5; 0 up to stage 4, 2, 3, 3, 3 | 7; 6; 3 |
| Essence | `dreamOrbs` | 0, 1, 21, 21, 407, 787, 787, 2,023 | 2,755, shown as 2,400 |
| Time played | `playTime`, seconds | 1 h 51 min to 12 h 26 min | 119 h 40 min |

The percentage is the sum of what the card counts: for all nine saves the counters, the Dream Nail, the Grimm Troupe and Godhome give
exactly the number the game has written down (`test_the_percentage_is_the_sum_of_what_the_card_counts`).

## Proven by the code
- **Categories and totals:** `PlayerData.CountGameCompletion` goes through them one by one, up to 112 %. `tables.py` takes the flags from
  there and stops when they no longer make 112. 46 grubs: `GameManager.CheckGrubAchievements`. 2,400 Essence: the achievement
  Ascension, "hear the Seer's final words".
- **Charms:** `CountCharms`. Half of the royal charm does not count until both halves are joined.
- **Masks:** `maxHealthBase` is what the save menu shows (`SaveStats`); `maxHealth` includes the masks a charm lends.
- **The Shade:** on death the script `Hero Death Anim` writes the scene (`shadeScene`), the zone (`shadeMapZone`) and all the Geo
  (`geoPool`) and calls `StartSoulLimiter`. `SceneManager` puts the Shade there for as long as `soulLimited` is on. When it is beaten,
  `Shade Control` gives the Geo back, calls `EndSoulLimiter` and writes "None". No stage has a Shade: Steel Soul knows none, and the
  other player had beaten theirs. The tests use saves made field by field.
- **Steel Soul:** `HeroController.Die` turns `permadeathMode` 1 into 2, and the save menu shows the slot as lost.
- **Godseeker:** `AddGGPlayerDataOverrides` gives everything away at the start. The save menu hides Geo and the percentage, so does the card.

## Left out
The last boss: the flags have no order. The names of charms, spells and abilities: long lists that say less than the counters.
