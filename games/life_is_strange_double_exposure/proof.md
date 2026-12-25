# Life is Strange: Double Exposure: what proves each field

- **AppID:** `1874000`
- **Format:** the header and the slot begin with the MD5 of what follows, then come the records of the studio (`PBL`), not encrypted. The
  album is GVAS of Unreal Engine 5.
- **Stages:** two points of one playthrough, see `SOURCE.md`. A slot of the maintainer from the first minutes of the game gives the zeros.

| Card | Field | Stage 1 | Stage 2 |
|---|---|---|---|
| Place, chapter, objective | the chapter and the scene in the header | By the Horns, chapter 2 | Back Together Again, chapter 5 |
| Story | the list of scenes in the slot, up to the scene of the header | 7 of 29 | 29 of 29, `End_Episode_5` follows |
| Collectibles | the variables `ds_unlocked_<photo>` of the scenes | 3/3 and 1/5 | 3/3, 5/5, 4/5, 2/4, 3/3 |
| Choices | a variable named after the question, its text is the id of the answer | 3 of 14 | 14 of 14 |
| Photos | different names in `PhotoData` of the album | 11 | 33 |

## Proven by the files of the game
Nothing of what `tables.py` reads is encrypted.
- **Scenes:** `GameData` is the list behind the chapter menu: 28 scenes with a title, a line about the scene and the photos that lie in
  it. One more scene, "Where Do We Go From Here?", has a title and a line but no place in the menu. The other 20 scenes of the saves
  carry the title of one of these 29 (`…_SCENENAME`), so the card counts them together.
- **Photos to find:** `GameData` and the album of the player's menu (`BP_Collectibles_TabUI`) name the same 20; the album has a hint for
  each. The achievements ask for all photos of every chapter.
- **Choices:** `DA_EP<n>_PlayerChoices` is the list behind the screen after a chapter: every question and every answer has an id. The major
  ones are those with a large picture (`T_choice_ep<n>_mayor_*`), three or four in a chapter and one in the last. All 17 answers
  found in the stages belong to their questions.

## Left out
- `Timeline` in the header, the world Max is in: a slot is written when a scene begins, and there it says nothing new.
- The states of the objectives (`OBJ_*`): at the beginning of a scene none is going on yet. The card tells what the scene is about.
- The store at the end of a slot: its photos and achievements belong to the player, not to this playthrough.
- A total for the pictures: the album has 45 of them, but some exclude each other.
