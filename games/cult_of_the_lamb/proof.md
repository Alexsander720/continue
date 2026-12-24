# Cult of the Lamb: what proves each field

- **AppID:** `1313140`
- **Format:** the byte `E`, a random AES key and first block of 16 bytes each, then AES-128-CBC. The key lies in the open
  in front of the data, nothing is broken or guessed. Inside is MessagePack packed as LZ4 blocks (`Lz4BlockArray`); a
  value has no name, only the number of its attribute `[Key(n)]`. Versions of 2024 wrote plain JSON with names.
- **Saves:** one playthrough of the maintainer from day 374 to day 500, versions 1.4.4, 1.5.16 and 1.5.25. The hashes are
  in `stages.json`, the files stay on the maintainer's computer.

| Card | Field | Day 374 | Day 378 | Day 499 | Day 500 |
|---|---|--:|--:|--:|--:|
| Headline | `MetaData.Day` | 374 | 378 | 499 | 500 |
| Completion | `MetaData.PercentageCompleted` | 93% | 95% | 98% | 98% |
| Woolhaven | `MetaData.DLCPercentageCompleted` | | | 80% | 82% |
| Followers | `MetaData.FollowerCount` | 28 | 24 | 38 | 37 |
| Play time | `MetaData.PlayTime` | 75 h 58 min | 76 h 53 min | 91 h 12 min | 91 h 15 min |
| Bishops | `MetaData.Dungeon1Completed` … `Dungeon4Completed` | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 |
| Tarot Cards | `PlayerFoundTrinkets` | 49 / 66 | 49 / 85 | 75 / 85 | 75 / 85 |
| Relics | `PlayerFoundRelics` | 54 / 72 | 54 / 72 | 72 / 72 | 72 / 72 |
| Follower Forms | `FollowerSkinsUnlocked` | 69 / 69 | 70 / 101 | 111 / 114 | 111 / 114 |
| Fleeces | `UnlockedFleeces` | 11 / 11 | 11 / 25 | 23 / 25 | 24 / 25 |
| Doctrines | `DoctrineUnlockedUpgrades` | 48 / 48 | 48 / 56 | 55 / 56 | 55 / 56 |
| Robes | `UnlockedClothing` | 24 / 24 | 24 / 36 | 31 / 36 | 31 / 36 |
| Lore | `LoreUnlocked` | 15 / 15 | 15 / 15 | 21 / 28 | 27 / 28 |
| Quest | `Objectives`, `TrackedObjectiveGroupIDs` | | none open | Build Bell Fountain | Build Bell Fountain |

Only the number of followers may go down: they come, die and leave.

## Where the totals come from
They are counted the way the game counts them, not looked up:

- **Tarot:** `UITarotCardsMenuController.tarotsTotalCount`. All cards, without those for two players until the first of
  them is found, without those of the expansion until it is on.
- **Relics:** `UIRelicMenuController.relicsTotalCount`. The relics of the expansion belong to the total from the start.
- **Follower forms:** `UIFollowerFormsMenuController`. A hidden form is counted once it is found.
- **Robes:** `UITailorMenuController`, the ordinary and special ones and those of Woolhaven. Robes of paid packs are left out.
- **Fleeces:** the list in `CompletionCalculator`. One place of the expansion is filled by either of two fleeces.
- **Doctrines:** `DoctrineUpgradeSystem.GetDoctrinesForCategory`, six categories and Winter.
- **Lore:** `LoreSystem.LoreCount`, 15 tablets and 28 once the seasons have begun.

## Proven by the code
No save at hand is old enough to have a bishop alive, so nothing changes there: `SaveInfoCard` draws one cross for each of
the four fields. It also shows the percentage of Woolhaven only when `ActivatedMajorDLC` is set, and so does the card.

A quest is a kind and its fields. `ObjectivesData` lists 43 kinds; the reader knows the 27 whose `Text` can be built from
the save and the texts of the game alone. The others need a name typed by the player or a text that has none, and are
skipped. The sentence, its numbers and the order of its parts follow the `Text` of every class; `test_reader.py` has one
example of each.

## Not shown
Difficulty, deaths, structures and the state of the dungeons: they are the same in every save here, or the game shows them
nowhere as a number of the player.
