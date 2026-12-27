# Where the demo comes from

The cards on the website are real: `tools/build_site_cards.py` gives a save to the plugin's reader and writes down what
the plugin answers in three languages (`cards.js`). The look of the card, the code that fits it and the table of games
are cut out of the plugin and of `docs/supported-games*.md` by the same tool (`plugin-card.css`, `plugin-card.js`,
`catalog.js`). None of these files is edited by hand.

## Saves

Under each card the page says whose save it is and links to the place where the author shared it; the same line is the
field `source` in `cards.js`. An entry without an author is a save of the project's owner, `made: 1` one played only for
the tests. The achievements are those of the same account, if known. The times "story" and "100 %" are from
[HowLongToBeat](https://howlongtobeat.com/) on 25 December 2026.

Personal save files are not committed. Selected game text used by cards is shipped with provenance in
`plugin/py_modules/ddsaves/data/`; see [game text sources](../docs/game-text-sources.md).

## Backgrounds

Short silent loops, 720p and H.264. Two are the owner's own gameplay recorded by Steam: God of War Ragnarök and TEKKEN 8.
The website includes attributed silent trailer excerpts; the release ZIP packages contain no third-party video or music.
The remaining loops are pieces of publishers' trailers:

| Game | Trailer |
|---|---|
| Clair Obscur: Expedition 33 | [BANDAI NAMCO Europe](https://www.youtube.com/watch?v=lws5GGYV3gg) |
| Hogwarts Legacy | [PlayStation](https://www.youtube.com/watch?v=1O6Qstncpnc) |
| Hollow Knight | [Steam](https://store.steampowered.com/app/367520/) |
| Inscryption | [GameTrailers](https://www.youtube.com/watch?v=PRFC-biNfWA) |
| It Takes Two | [PlayStation](https://www.youtube.com/watch?v=2AysHTv7X8k) |
| Life is Strange 2 | [Steam](https://store.steampowered.com/app/532210/) |
| Little Nightmares | [Steam, "Launch Trailer UNRATED"](https://store.steampowered.com/app/424840/) |
| Marvel's Spider-Man 2 | [PlayStation](https://www.youtube.com/watch?v=wOJaeD0Si04) |
| Nine Sols | [Steam, "Release Trailer"](https://store.steampowered.com/app/1809540/) |
| REANIMAL | [PlayStation](https://www.youtube.com/watch?v=mUymvhAXOnM) |
| SILENT HILL 2 | [PlayStation](https://www.youtube.com/watch?v=pyC_qiW_4ZY) |
| Slay the Spire | [Steam, "Launch Trailer"](https://store.steampowered.com/app/646570/) |
| UNDERTALE | [Steam, "UNDERTALE Trailer"](https://store.steampowered.com/app/391540/) |
| Until Dawn | [PlayStation Asia](https://www.youtube.com/watch?v=tO6bx5e8R7s) |

A game without a loop shows its library picture from Steam. Covers, logos and these pictures are Steam's library art.
All of it belongs to the owners of the games and is here only to show what the plugin does with it.
