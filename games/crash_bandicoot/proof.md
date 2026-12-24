# Crash Bandicoot N. Sane Trilogy: what proves each field

- **AppID:** `731490`
- **Format:** IGB, the open object format of the engine (Alchemy), not encrypted. The numbers of the load screen stand first, as a table of
  names and values; the objects of the save follow, and the file describes their classes itself.
- **Stages:** five saves of one playthrough of the third game, and seven slots of two other players to check them against (`SOURCE.md`).

| Card | Field | Stages 1 to 5 |
|---|---|---|
| Place | `previous_level_name` | none, Toad Village, Under Pressure, Tiny Tiger, Dingodile |
| Game of the trilogy | the same, or the number of the slot | Crash Bandicoot 3: Warped; the other two games in the cross checks |
| Completion | `percent_complete` | 0, 1, 4, 10, 19 % |
| Lives | `life_count` | 4, 6, 14, 11, 6 |
| Crystals | `crystal_count` | 0, 1, 2, 5, 10 of 25 |
| Gems | `gem_count` | 0, 0, 2, 4, 6 of 47 |
| Relics | `sapphire_count`, `gold_count`, `platinum_count` | 0, 0, 0, 0, 1 of 31 |
| Levels | `CZoneInfoUserSession`, times finished | 0, 1, 2, 5, 10 of 31 |
| Bosses, next boss | the same | 0, 0, 0, 1, 2 of 5; Tiny Tiger until stage 3, then Dingodile, then Dr. N. Tropy |
| Found on this level | `CZoneInfoUserSession`, mask and relic | crystal in stage 2; crystal and gem in stage 3 |
| Best time | `CZoneInfoUserSession`, times | 0:29.22 on Hot Coco in a cross check |
| Keys | `key_count` | 2 of 2 in the first game of a cross check |
| Colored gems | the masks of all levels | 6 in the first game, 5 in the second and third of the cross checks |

## The save agrees with itself
The load screen and the levels are two separate places of the file. Counted level by level, the gems, crystals, keys and relics of every
slot of the three players give exactly the numbers of the load screen, and every relic is the one that the best time deserves by the game's
own list of times. `test_reader.py` repeats both counts when the stages are there.

## Proven by the files of the game
- **Names:** `permanent_pc.pak` holds the names of the levels and the hints of the loading screen in English, German and Spanish; the names
  are the same in all three, apart from two bosses and the hubs.
- **What lies in a level:** the portals of the hubs (`L100_Hub`, `L200_Hub`, `L300_Hub`) show the player which gems a level has. The crystal lies
  in every level of the second and third game that is not marked as secret. The two keys are objects of the levels "Sunset Vista" and "Jaws
  of Darkness".
- **The 47th gem of the third game** lies in the hub itself, the reward for the relics.
- **The mask of a level** follows the list `EZoneCollectibleType` of the game's scripts: clear, blue, green, purple, red, yellow and orange gem,
  second clear gem, crystal, key.
- **Relic times:** three numbers in the description of every level, in hundredths of a second.
- **The totals** agree with the achievements: 26 gems in the first game (the 27th came later with "Stormy Ascent"), 42 in the second, and
  26, 27 and 30 relics.

## Not shown
Every time record has the three initials the player typed. They are personal and never leave the reader. The hint is shown only while its gem
or crystal is missing; none of the saves above stands on such a level, so `test_reader.py` covers it with saves it builds itself.
