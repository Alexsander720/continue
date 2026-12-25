# Clair Obscur: Expedition 33 (`1903340`)

## Where the saves are
`%LOCALAPPDATA%/Sandfall/Saved/SaveGames/<steam id>/EXPEDITION_*.sav`, the same folder inside Proton. The card shows the slot that was
written last. `SavesContainer.sav` next to them is only the list of the slots.

## What the card shows
**Where you stopped:** the map and the last rest point you used on it ("Stone Wave Cliffs - Basalt Waves"), the act, and the task of the
story in the words of the game. After the end: "Epilogue: A Life to Love" with the ending you chose.

**Facts:** the levels of the party (those who walk with you first), the stage of the story out of 17.

**Collections:** journals out of 49, music records 33, Lost Gestrals 9, Nevron quests 10, Gestral Games 5, Monoco's collection of feet 49.
**Relationships:** Lune, Maelle, Sciel, Monoco and Esquie, each out of 7. **Esquie:** swimming, coral reefs, flying, diving; an ability he
doesn't have yet is dim.

**At the end:** Chroma, Pictos, weapons, New Game+, play time.

## Files
- `tables.py` takes the words, the steps of the story and the rules of the counters out of the installed game. `tools/unreal_io.py` reads
  its files; it needs the module `ooz` (`pip install pyooz`), the plugin does not.
- `proof.md` says which stages back every field, `SOURCE.md` who made the saves.
- `test_reader.py` puts its own saves together.
