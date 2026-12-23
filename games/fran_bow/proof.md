# Evidence record: Fran Bow

Status: **proven (chapter, its title, things in the purse)**. Steam build 11189293, Unity 2021.3.16f1.

## Format

`FranBow_<slot>.save` is an Adventure Creator save: `Binary`, base64 of a .NET BinaryFormatter `AC.SaveData`, `||`, base64
of a `List<AC.SingleLevelData>`. Entropy of the first 200 KB is 4.0 to 5.0 bits per byte; nothing is encrypted. The decoder
is the bounded, data-only one that Sally Face already uses. Both streams must be complete, so a save the game is still
writing is refused.

## How the stages were made

All nine files were written by the game's own autosave, by unmodified game code. It ran in a separate copy without a
window and with its own save folder, and a small helper started the same interactions a click starts. Stages 1 to 3 are one
continuous stretch of the first rooms. Later chapters were opened from the game's own chapter selection (stages 4, 6, 7
and 9) or by its own cut scenes (5 and 8), not by playing everything in between: they prove which title belongs to which
room and that each save decodes, not the pace of a real playthrough. The purse of those stages is what the game itself puts
there for the chapter.

| stage | room in the save | chapter card | things in the purse, in the save's order |
|---|---|---|---|
| 1 | Franroom | 1, My Sober Day | none |
| 2 | Franroom | 1, My Sober Day | golden hook |
| 3 | kitchen | 1, My Sober Day | golden hook, cinnamon bun |
| 4 | forestentry | 2 Part I, Curiosity Symptoms | green crayon |
| 5 | catbed | 2 Part II, Double Personality | matches, green crayon, the book, worn ticket, bloody knife |
| 6 | stationroom | 3, Vegetative State | the same five |
| 7 | portroom | 4 Part I, My Imaginary Friend | family picture, matches, green crayon, bloody knife, the book, Palontras's box |
| 8 | crashsite | 4 Part II, Doctor's Prescription | matches, green crayon, the book, worn ticket, bloody knife |
| 9 | franhomeroom | 5, The House of Madness | none |

Hashes are in `stages.json`; the files stay out of Git.

## Where the names come from

- **Rooms and chapters.** `globalgamemanagers` lists the build's 145 scenes, sorted into folders `Ch1` to `Ch5`. The game
  splits chapters 2 and 4 with title cards shown in cut scenes, so the parts, the minigames and the rooms before a title
  card follow the scene changes found in the game's own action lists. Two of them are easy to get wrong: `hole` and `thecog` can
  only be entered from the twins' house (Part II, although they lie outside its folder), and the title card of chapter 3 is
  shown on the way to `boatroom`, after the four bridge rooms of `Ch3/Intro`.
- **Titles.** Lines 8761 to 8773 of the speech manager in `resources.assets`, with the game's translations. Chapter 3 has a
  title but no line for its number; the number is written like the game's other undivided ones ("Chapter 5:").
- **Things.** The inventory manager gives id and name, the speech manager the translations. The game shows `altLabel` where
  it is set, and so does the table. 28 entries marked `dont translate!!!` are never given to the player and are left out.
- **English** is the column the game uses for players who choose English, not the source text of the lines.
- **Newest first** is safe: the game appends a thing to the end of the list when Fran picks it up (stages 2 and 3).

## Not shown

Coins, Mr. Midnight, seasons and flags of single puzzles are in the save too, but their meaning was not checked against the
screen, so they are not decoded into the card.
