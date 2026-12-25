# Life is Strange: Double Exposure (`1874000`)

## Where the saves are
`Documents/My Games/LifeIsStrangeDoubleExposure/Steam/Saved`, the same folder inside Proton. A slot is three files:
`SaveSlot_<n>_header.sav`, `SaveSlot_<n>.sav` and `PhotoSave_<n>.sav`. The card shows the slot that was written last; the copies with
`_backup` in the name are left alone.

## What the card shows
**Where you stopped:** the scene as the chapter menu calls it ("By the Horns"), the chapter ("Chapter 2: Penumbra") and the line that
says what happens in the scene ("Max seeks answers about the cow skull.").

**Facts:** how many of the 29 scenes are behind you, or that the story is completed; the collectible photos of every chapter you have
reached, "3/3" out of the 20 there are; while the photo of this scene is missing, the game's own hint where it lies; the last major choice
you made and what happened to Chloe, in the words of the game's own list of choices; how many pictures you took.

## Files
- `tables.py` takes the words, the scenes, the photos and the choices out of the installed game. `tools/unreal_io.py` reads its files; it
  needs the module `ooz` (`pip install pyooz`), the plugin does not.
- `proof.md` says which stages back every field, `SOURCE.md` who made the saves.
- `test_reader.py` writes its own slots byte by byte.
