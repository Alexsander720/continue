# Little Nightmares: what proves each field

- **AppID:** `424840`, Enhanced Edition `2149010`
- **Format:** GVAS, class `AtlasMetaState`: a list of names, each with a list of texts. Not encrypted.
- **Stages:** two saves of one playthrough, both in the expansion, and a slot of the first chapter to check them against (`SOURCE.md`).
  That it is one playthrough is written in the saves: the best time of the base game, `FP`, is the same to the last digit.

| Card | Field | Stage 1 | Stage 2 | Cross check |
|---|---|---|---|---|
| Chapter | `CPL` | The Depths | The Residence | Prison |
| Nomes, in the game | `C` | 13 of 13 | 13 of 13 | 1 of 13 |
| Statues, in the game | `C` | 10 of 10 | 10 of 10 | 2 of 10 |
| Bottles, in the game | `C` | 5 of 15 | 15 of 15 | 0 |
| In this chapter | `C` and `CPL` | bottles 5 of 5 | bottles 5 of 5 | Nomes 1 of 3, statues 2 of 2 |
| Deaths | `TD` | 82 | 150 | 18 |
| Play time | `TPT`, seconds | 9706 | 19450 | 1892 |

## Proven by the files of the game
- **Names of the chapters:** the table `LocalizedLevelNames` gives every map the key of its name, `Game.locres` the name in each language.
- **What lies where:** the table `CollectiblesList` has four groups (Nomes, statues, and the bottles of the three parts of the expansion)
  and names the chapter of every thing. The names in `C` are the `UniqueName` of that table. The totals are the lengths of its groups.
- **Deaths and play time:** the program fills `TD` from `GetTotalTimesDied` and `TPT` from `GetTotalPlayTime`.
- **Words of the counters:** "Hugged Nomes", "Smashed Statues" and "Recovered Flotsam" are the texts of the list of chapters.

## The Enhanced Edition
There is no save of it among the stages. Its open files have the same maps, the same table of finds with the same names and the same keys of the
texts, which `tables.py` checks, and its program the same class `AtlasMetaState` with the same short names of the fields. A slot that looks
different would show no card rather than a wrong one.

## Not shown
`C` also names the lanterns that were lit. How many there are is written in none of the open tables, so they are left out rather than shown
without an end. The level "The Hull" has no list of finds in
the game; the card has none there either.
