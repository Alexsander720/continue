# Dead Cells: what proves each field

- **AppID:** `588650`
- **Format:** a header with a checksum, one zlib stream, parts one after another; the objects in them are written by the public library
  [hxbit](https://github.com/HeapsIO/hxbit), which puts the names of all fields into the file. Nothing is encrypted.
- **Stages:** seven, in order, one player, the build of 2018-08-06.

| Card | Field | Stages 1 … 7 |
|---|---|---|
| Runs | `UserStats.runs` | 5, 8, 12, 21, 26, 34, 38 |
| Enemies killed | `UserStats.monsters[].killed`, all together | 729 … 5,859 |
| Cells earned | `UserStats.cellsEarned` | 164, 282, 501, 785, 947, 1,374, 1,623 |
| Gold of the run | `pr.Game.data.money` | 0, 6,000, 6,982, 3,165, 2,060, 6,000, 1,813 |
| Time of the run | `pr.Game.data.gameTimeS` | 0, 0, 68 s, 0, 0, 0, 0 |
| Runes | `ItemMetaManager.permanentItems` | 2, 3, 3, 4, 4, 4, 4 |
| Biomes | `UserStats.biomes[].reached` | 7, 7, 8, 8, 8, 8, 8 |
| Weapons, skills, mutations | `ItemMetaManager.itemProgress[].unlocked` | 11, 5, 13 … 17, 8, 14 |
| Biome of the run | `pr.Game.data.mainLevel` | the Prisoners' Quarters in all seven: proven by the code |
| Wins, boss cells, outfits | see below | the same in all seven: proven by the code |

## Today's version
The game is a program for the HashLink machine, and its instructions lie in `deadcells.exe` as a plain resource. They were read, not
run; the names below are the names in them. Version 35, build 2026-06-16.

- **The file** (`Save.packData`, `Save.readSave`): `DE AD CE 11`, 1, the SHA-1 of the file with this field set to zero (the game refuses
  a wrong one), the build, its date, then a mask: bit N says that part N of `tool.SaveContent` is there. Part 0 is the player, 1 the game as
  it stands, 2 the run at the entrance to the level, 8 the add-ons; 4, 5 and 6 are marks without data. The build of 2018 wrote 0 to 3.
- **The run** (`Save.gameExists`, `Save.syncGameData`): at the entrance to a level the game writes part 2 alone, later part 1 as well. The card
  takes part 1 if it is there. `GameData.sync` runs only at the entrance, so health, scrolls and the cells in hand are old in the middle of
  a level and are not shown; the gold and the clock are not.
- **Boss cells** switched on: `User.br_numActivated`, that is `User.bossRuneActivated`, or `CustomGameData.numBossCells` in a custom run. Owned:
  `User.br_numGot`, permanent things with the tag `BossRune`.
- **Unlocked** (`ItemMetaManager.hasUnlockedItem`): the add-on is installed, and the thing costs nothing (without the tag
  `NeedManualUnlock`) or its `unlocked` is set. A blueprint that is not paid for yet does not count.
- **Wins** (`UserStats.runsCompleted`): the line "Total number of games finished" of the progress panel.

`test_reader.py` holds the classes of this version field by field and writes saves in them, with a writer that shares nothing with the reader.

## Totals
`tables.py` applies the rules of the game to its tables.

- **Weapons, skills, mutations:** what the custom mode lists, `CustomGame.createItemWrapper`: everything of the group that can drop. 90, 44 and 56
  without add-ons, 122, 56 and 56 with all five. Three weapons that every player gets at the start (rusty sword, bow, wooden shield) do not count.
- **Outfits:** what the Tailor shows, `User.countUnlockedSkin`: 86, with all add-ons 150.
- **Biomes:** main levels that are on the map of the world, 20 and 37. The two versions of Dracula's Castle count as one; passages do not count.
- **Runes:** permanent things with the tag `MetaKey`, 9. The two moves of the Richter mode carry the same tag and are left out.
- **Boss cells:** 4, and the fifth with Rise of the Giant.
