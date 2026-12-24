# Slay the Spire: what proves each field

- **AppID:** `646570`
- **Format:** JSON. Runs and profiles may be mixed with the letters `key` and written as Base64 (`SaveFileObfuscator`).
- **Stages:** five saves of one player from October to December 2024, four cross checks (see `SOURCE.md`).

| Card | Field | Stages 1 to 5 | Why it is right |
|---|---|---|---|
| Place | `level_name` | Exordium, The Beyond, Exordium, The City, The Beyond | The class of the act; `DungeonTransitionScreen` shows the same two lines |
| Hero, floor | name of the file, `floor_num` | Watcher 4, 49, 3, 23; Silent 50 | Grows inside a run, starts again with the next |
| Boss | `boss` | The Guardian, Donu and Deca, The Guardian, Bronze Automaton, Time Eater | One boss for every act; `getEncounterName` gives its name |
| Room | `current_room` | Merchant, Rest, Enemy, Elite, Boss | The class of the room; `RunHistoryPathNodes` gives its name |
| HP | `current_health`, `max_health` | 69/72, 63/98, 72/72, 15/72, 84/84 | The heart of the top panel |
| Gold | `gold` | 233, 384, 117, 88, 163 | The purse of the top panel |
| Ascension | `ascension_level` | 1, 1, 2, 2, 3 | The flame of the top panel |
| Keys | `has_ruby_key`, `has_emerald_key`, `has_sapphire_key` | 0, 1, 0, 1, 3 | Three before the last boss, only when `is_final_act_on` |
| Victories | `WIN_COUNT` of four heroes | 10, 10, 11, 11, 15 | Up by one with the won run; 20 a year later |
| Unlocked ascension | `ASCENSION_LEVEL` | Watcher 1, 1, 2, 2, 3; Silent 1, 1, 1, 1, 3; Ironclad 4, 4, 4, 4, 5; Defect 4 | A victory on the highest level opens the next one |

## Proven by the code
- **20 levels:** `CharacterOption` cuts `ASCENSION_LEVEL` at 20.
- **Cards and relics:** `UnlockTracker` writes 1 for everything seen. The statistics page prints `getCardsSeenString()` and
  `getRelicsSeenString()`: seen out of `CardLibrary.totalCardCount` and `RelicLibrary.totalRelicCount`. `tables.py` takes the
  same lists, 370 cards and 178 relics; a profile that has seen everything has exactly these cards.
- **Percentage:** `STSSaveSlots` keeps `COMPLETION`, the number beside the profile's name. `UnlockTracker` counts it:
  ascension levels 30%, unlocks 25%, achievements 35%, cards 5%, relics 5%. The only profile here with this file has 0.1%.
- **The profile in use:** `DEFAULT_SLOT` in the same file; `SaveHelper.slotName` puts `1_` or `2_` in front.
- **The last run:** `RunHistoryScreen` reads `runs/<slot_>HERO/<time>.run`. `victory` says "Victory!", `killed_by` names the
  fight, and neither of them means the run was abandoned.

## When the boss is not shown
A save made in the treasure room behind the boss, or right after the fight with it, still holds the beaten boss. The next
act chooses its own, so the card leaves the line out until then.
