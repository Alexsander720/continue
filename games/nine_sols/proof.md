# Nine Sols: what proves each field

- **AppID:** `1809540`
- **Format:** `flags.sav` is a deflated msgpack list: a version, the data of the slot as JSON (`SaveSlotMetaData`) and
  `{id of a flag: its fields}`. The first versions wrote both documents as text with AES and base64 around it.
- **Stages:** six saves of one playthrough, one cross check of the format (see `SOURCE.md`).

| Card | Field | Stages 1 to 6 |
|---|---|---|
| Zone | `atSceneGuid`, an id of `GameLevelMapData` | Agrarian Hall, Boundless Repository, Grotto of Scriptures (East), Ancient Stone Pillar, Empyrean Dist. (Sanctum), Four Seasons Pavilion |
| Story completed | `finishedCreditRoll`, `secondTimePlay`, `trueEndTriggered`, `badEndTriggered` | only stage 6 (`secondTimePlay`) |
| Left in this area | flags of the map of the zone | stage 5: resources 2 |
| Level, skill points, Jin | `level`, `skillPointLeft`, `gold` | 7, 10, 26, 28, 30, 30; 2, 0, 1, 0, 0, 1; 1,699, 918, 513, 3, 40, 42 |
| Deaths | `deathCount` | 3, 7, 147, 224, 191, 201 |
| Time played | `playTime`, seconds | 2 h 26 min to 24 h 42 min |
| Sol Seals | 8 of `ItemData`, `acquired` | 1, 2, 5, 6, 8, 8 |
| Minibosses | 13 of `ScriptableDataBool`, `field` | 2, 3, 10, 11, 11, 13 |
| Resources | 150 of `ScriptableDataBool`, `field` | 19, 32, 70, 77, 93, 144 |
| Information | 46 of `ScriptableDataBool`, `field` | 11, 14, 28, 30, 35, 44 |
| Database | 74 of `EncyclopediaItem`, `unlocked` | 18, 24, 43, 45, 54, 65 |
| Skills | 36 of `SkillNodeData`, `acquired` | 11, 14, 29, 30, 32, 34 |
| Jades | 28 of `JadeData`, `acquired` | 4, 5, 13, 13, 16, 28 |
| Arrows | 9 of `PlayerWeaponData`, `unlocked` | 1, 1, 5, 5, 7, 9 |
| Poisons | 15 of `ReceiveItemData`, `acquired` | 0, 1, 11, 11, 12, 15 |

The totals are the ones the achievements of the game ask for. The saves keep the achievements as well, and in all six stages an
achievement is there exactly when its counter is full: minibosses, jades, arrows and poisons in stage 6, skills and the pair of
resources and information in none (`test_the_counters_agree_with_the_achievements_in_the_save`).

## Proven by the code
- **Zone:** `SaveSlotUIButton` writes the title of the map data of `atSceneGuid` on the slot and, when a scene has none, the title of
  the root node in `lastTeleportPointPath`.
- **Counters of the map:** `MapDescriptionPanel` adds up `GameLevelMapData.variableEntries` of a zone and of the rooms behind its
  doors (`ZDoorMaps`), by three tags. It shows them once `bindingMemoryEntry`, the chip with the map data, is acquired. The totals of
  the card are the sum over all zones that have such a panel; rooms that no map shows are not counted.
- **Database:** `CollectionUnlockProgressViewer` counts `unlocked` in the collections of characters and objects. Two more collections
  of the files, enemies and scenes, are not on that screen.
- **Skills:** the collection the achievement counts. The tree itself has 76 nodes, the rest are not in the released game.
- **Arrows:** a better arrow takes the place of the old one, which loses `acquired` and keeps `unlocked`.
- **Drops of the last death:** `PlayerDeadRecord.StorePlayerDataBeforeDead` writes the scene (`DeadScene`), the Jin (`ContainMoney`) and
  sets `HasDeadRecord`; `RestoreToPlayer` clears it. The map marks the zone whose `sceneID` is the same. In all six stages the drops had
  been picked up, so the tests use saves made field by field.
- **After an ending:** `StartMenuLogic` opens the boss mode when any slot has one of the four flags. `secondTimePlay` is set when a
  finished game goes on from the copy made before the point of no return.
- **Battle Memories:** `memoryMode`. The mode begins from a ready set of flags with everything unlocked, and the map is closed in it.

## Left out
The names of seals, jades and skills: long lists that say less than the counters. Root nodes: the list of the game holds nodes that
cannot be reached. Gifts for Shuanshuan: the game never says how many there are.
