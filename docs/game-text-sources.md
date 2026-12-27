# Where the names inside the games come from

A place, a quest or a chapter on the card is written the way the game itself writes it. For that Continue? carries small tables in `plugin/py_modules/ddsaves/data/`. They hold only the names a card can show, not the text of the whole game.

- New and re-extracted tables name the installed source files and their SHA-256 in `_source`, and for most names also the key inside the file. Legacy tables can lack source hashes; see the exceptions below.
- If a game has no text in your language, its names stay in English. Continue? does not translate them on its own.
- New tables are made only from files that are not encrypted.
- The texts belong to the makers of the games, see [NOTICE.md](../NOTICE.md).

## Languages

An empty cell means the game has no official text in that language or it could not be checked; "part" means that some names are still in English.

| Game | en | ru | uk | de | es | pt-br | zh-cn | Taken from |
|---|---|---|---|---|---|---|---|---|
| Alan Wake | ✓ | ✓ | | ✓ | ✓ | | | `string_table.bin` in the `ep999` archives |
| Balatro | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `Balatro.exe` |
| Celeste | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `Content/Dialog` |
| Clair Obscur: Expedition 33 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | `Game.locres` of every language, tables of maps, quests and things, rules of the achievements |
| Crash Bandicoot N. Sane Trilogy | ✓ | | | ✓ | ✓ | | | `permanent_pc.pak`, `L100_Hub.pak`, `L200_Hub.pak`, `L300_Hub.pak` |
| Cult of the Lamb | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `resources.assets` |
| Cyberpunk 2077 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | `onscreens.json` of every language, `cooked_journal.journal`, `tweakdb_ep1.bin` |
| Dead Cells | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `res.pak/data.cdb`, `lang/*.mo` |
| DEATH STRANDING DIRECTOR'S CUT | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | Continue?-authored seven-language save-header UI states; not extracted game text |
| Fran Bow | ✓ | ✓ | | ✓ | ✓ | ✓ | | `globalgamemanagers`, `resources.assets`, the scenes, `Assembly-CSharp.dll` |
| Ghost of Tsushima DIRECTOR'S CUT | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `lang_*_text.xpps`, `game.sprig.xpps`, `tsu.xpps` |
| God of War Ragnarök | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `r_lang_*.wad`, `quests_main.dcb`, `mapmaster.dcb` |
| Hades | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `HelpText.*.sjson`, `Content/Scripts` |
| Hades II | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | `HelpText.*.sjson` and three more, `Content/Scripts` |
| Hogwarts Legacy | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `MAIN-*.bin`, `PhoenixShipData.sqlite` |
| Hollow Knight | ✓ | ✓ | | | | | | Legacy en/ru zone and nail table; code and Steam achievement schema for counters |
| Inscryption | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `resources.assets` |
| It Takes Two | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `Nuts.locres`, `DefaultChapterSelect.ini` |
| Life is Strange 2 | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `.locres` of the five episodes |
| Life is Strange: Double Exposure | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `Global_Localization` of the game and of the five chapters, `GameData`, `DA_EP*_PlayerChoices` |
| Little Nightmares | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `Game.locres`, `LocalizedLevelNames` and `CollectiblesList` of the game and of its Enhanced Edition |
| NieR:Automata | ✓ | | | | | | | `data002.cpk`, `data009.cpk` |
| Nine Sols | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | `data.unity3d` |
| REANIMAL | ✓ | ✓ | | | | | | `Game.locres` |
| Sally Face | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `resources.assets` |
| SILENT HILL 2 | ✓ | part | part | part | part | part | part | `Game.locres` |
| SILENT HILL f | ✓ | ✓ | | ✓ | ✓ | ✓ | part | `Game.locres` |
| Slay the Spire | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | `desktop-1.0.jar` |
| Marvel's Spider-Man 2 | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `d/localization` |
| Stardew Valley | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `StringsFromCSFiles.*.xnb` |
| Uncharted: Legacy of Thieves | ✓ | ✓ | | | | | | `text2.psarc` |
| Undertale | ✓ | part | | | | | | `data.win` (rooms in Russian from fan translation) |
| Until Dawn | ✓ | ✓ | | ✓ | ✓ | ✓ | ✓ | `Game.locres`, tables of clues and totems |

Some games write the place into the save themselves, in the language you play in, and need no table for it: Horizon Forbidden West, The Last of Us Part II. Uncharted does so too; its table only turns a Russian title into an English one and back when Steam speaks the other language.

## Special cases

- **DEATH STRANDING DIRECTOR'S CUT.** `plugin/py_modules/ddsaves/data/death_stranding_dc.json` contains Continue?-authored UI states in seven languages for save-header labels; it is not extracted game text.

- **Names in capitals.** Games that write their places in capitals (Hades, Hades II, SILENT HILL 2, Until Dawn, the sides of Celeste) are shown in normal letters: "The CROSSROADS" becomes "The Crossroads". The words themselves do not change.
- **Hollow Knight.** The names of zones and nails are the legacy English/Russian table shipped since 0.1.0, with no recovered source hash; no language is added. The hashes in `_source.files` cover `Assembly-CSharp.dll` and the Steam achievement schema used for counters, not those legacy names. Our own words on the card use the same nouns as the achievements of the game in Steam.
- **Clair Obscur: Expedition 33.** The files have no Chinese names of the achievements: three of them come from the achievements on Steam. The names of three counters are our own words in every language.
- **God of War Ragnarök.** The game has no Ukrainian. The names of its counters in Ukrainian are our own words, and so are "Left here" and the heading above the favors in every language; places, quests and goals stay in English. The Russian "Legendary Chests" are written out in full: the map of the game cuts the word short.
- **Ghost of Tsushima DIRECTOR'S CUT.** The game has no Ukrainian. The names of its counters in Ukrainian are our own words; the names of places, tales and titles stay in English.
- **Little Nightmares II.** The archive of the game is encrypted, so it stays closed. The names of the chapters, the hats and the counters are our own words in all seven languages. They use the same nouns as the achievements of the game in Steam.
- **Sally Face.** One goal has Russian text in every language of the game, the English one included, and two achievements with 18 descriptions differ from the game's own texts. Those stay in English.
- **SILENT HILL 2.** The card joins the name of the building and the name of the save point. Both parts are the game's own.
- **UNDERTALE.** The game itself has only English and Japanese; Russian names of the 33 save-point rooms are kept from the Russian fan translation, while items stay in English.

## Make a table again

You need your own installed copy of the game and three libraries that Continue? itself does not use: `UnityPy`, `pyooz` and `lz4`.

```console
python tools/refresh_reader_i18n.py silent_hill_2 --game-root <game folder>
```

Without `--write` the tool only compares and changes nothing. `--help` lists the games it knows. God of War Ragnarök has a tool of its own, `tools/god_of_war_tables.py`; newer readers keep their generator beside the proof, in `games/<slug>/tables.py`.
