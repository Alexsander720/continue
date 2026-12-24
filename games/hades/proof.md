# Hades: what proves each field

- **AppID:** `1145360`
- **Format:** `SGB1`, version 16. An open header (time, region, attempts, Darkness spent in the Mirror, Heat) and then the state of the
  game itself: one LZ4 block of luabins with the tables the scripts of the game work with.
- **Stages:** seven saves of one playthrough (see `SOURCE.md`). All of them were made in the House.

| Card | Field | Stages 1 to 7 |
|---|---|---|
| Attempt | header | 12, 13, 14, 19, 21, 29, 31 |
| How it ended | `CurrentRun.EndingRoomName`, `Cleared` | Styx, [redacted], [redacted], Styx, escaped, escaped, Champions of Elysium |
| Weapon, aspect | `CurrentRun.WeaponsCache`, `TraitCache` | spear, spear, fists, sword, Aspect of Achilles, Aspect of Nemesis twice |
| Next prophecy | `GameState.QuestStatus` and what each one asks for | Wanton Ransacking 9, 10, 11 of 12; A Simple Job 24 of 30 twice; God of the Sea 11 of 13 twice |
| Escapes | `GameState.TimesCleared` | 0, 0, 0, 1, 3, 8, 9 |
| Best time | `GameState.WeaponRecordsClearTime` | none three times, 25:22, 25:22, 25:14, 25:14 |
| Heat | header | 0, 0, 0, 1, 0, 1, 2 |
| Cerberus petted | `GameState.NumCerberusPettings` | 1, 2, 3, 5, 13, 14, 14 |
| Prophecies | `GameState.QuestStatus` | 4, 4, 4, 7, 7, 8, 8 of 55 |
| Codex | `CodexStatus`, first paragraph open | 86, 86, 87, 91, 92, 102, 102 of 121 |
| Keepsakes | `GameState.Gift`, level of the person | 8, 8, 8, 10, 10, 20, 22 of 25 |
| Companions | the same at level 7 | none in any stage, of 6 |
| Infernal Arms | `GameState.WeaponsUnlocked` | 4, 4, 5, 6, 6, 6, 6 of 6 |
| Aspects | `GameState.WeaponUnlocks` | 0, 0, 0, 0, 2, 6, 6 of 18 |
| Mirror of Night | `GameState.MetaUpgrades`, `MetaUpgradeState` | 9, 9, 10, 10, 10, 11, 12 of 24 |
| River denizens | `GameState.TotalCaughtFish` | 0, 0, 0, 0, 1, 9, 9 of 18 |
| Resources | `GameState.Resources` | rise and fall, they are spent in the House |

The header counts as many finished attempts as the state remembers one by one in `RunHistory`, in every stage.

## Proven by the code
The scripts of the game lie next to it as plain text.
- **Region:** the location in the header is that of the next room (`RoomManager.lua`), and `Location_Home` after a death
  (`DeathLoop.lua`).
- **How an attempt ended:** `RunHistoryScreen.lua` writes the `ResultText` of the last room, or of the room it inherits from, and another
  text when `Cleared` is set. The name the game itself crosses out stays crossed out.
- **An attempt that lasts:** the caches of weapons and traits are written when it ends (`RunManager.lua`, `RecordRunStats`), so before that
  the reader looks at `Hero.Weapons` and `Hero.Traits`. No stage was made inside an attempt; the tests use saves made field by field.
- **Prophecies:** `QuestLogScreen.lua` shows what has `Unlocked`, `Complete` or `CashedOut` in `QuestStatus` and ticks off the conditions of
  `QuestData.lua` one by one. The card counts the same lines. Variants of one prophecy ("..._A", "..._B") count once.
- **Keepsakes and companions:** a person gives them at the levels named in `GiftData.lua`.
- **Mirror of Night:** every talent has two sides. The level of the side in use is in `MetaUpgrades`, that of the other one in
  `MetaUpgradeState`.
- **Totals:** counted from the scripts by `tables.py`, not typed in.

## Left out
Boons, hammers and the map of an attempt: they are gone when it ends. God Mode and Hell Mode: the player knows them. The epilogue and
relationships: the game never says how many steps there are.
