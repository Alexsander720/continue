# Continue? — copyright and additional terms

Continue? — Copyright (C) 2026 Doctor_Nerd (https://steamcommunity.com/profiles/76561198038135489) — https://github.com/Alexsander720/continue

This program is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version (see `LICENSE`),
with the following additional terms permitted by section 7 of that license.

## Additional terms (GNU GPL v3, section 7)

**7(b) — Author attribution.** Every copy you convey, modified or not, must keep the attribution

> Continue? by Doctor_Nerd — https://github.com/Alexsander720/continue

visible in the program's *About* screen (the "Appropriate Legal Notices" of its interactive user interface)
and in the README of your distribution.

**7(c) — Origin.** Modified versions must be clearly marked as modified (for example "based on Continue? by Doctor_Nerd")
and must not be presented as the original program or as made by its author.

**7(e) — Name and logo.** This license grants no trademark rights in the name "Continue?" or its logo.
Modified distributions must clearly identify their origin as required by 7(c) above and must not use
the name or logo to imply endorsement by the original author. This does not limit the attribution
required above or the rights granted by the GNU GPL to copy, modify and convey the program.

The project's 53 original SVG glyphs in `assets/icons/` are covered by GPL-3.0-or-later, with the notices above.
The project owner confirmed on 2026-10-13 that these glyphs were created specifically for Continue?.

Public standalone packages also include the project's existing per-game icons and character silhouettes
in `assets/game_icons/` (PC: `plugin/assets/game_icons/`). They are copied from the project's authored asset
set, with no personal save files. Game-derived character likenesses and symbols retain the respective
game owners' rights; the program license does not grant rights in the underlying game artwork.

## Not covered by the code license

- Game names, logos, artwork, music, video and text belong to their respective owners and are not licensed by
  the project's code license. The website showcase includes third-party presentation artwork and footage;
  sources are documented in `site/DEMO_SOURCES.md` and `site/img/ASSET_SOURCES.md`. Theme audio is excluded from Git.
- The source code and both packages carry small tables in `ddsaves/data/` (under `plugin/py_modules/`), so that a card can
  name a place, a chapter, an objective or a counter the way the game does. They hold only what a card can show, some
  mission descriptions included, and are not complete localization files. This text remains the property of the respective
  rights holders, outside the code license; removal requests can be submitted through the project issue tracker.
  New and re-extracted tables name in `_source` the installed source files and their SHA-256. Legacy tables can lack
  source hashes; exceptions, games and languages are listed in [Where the names inside the games come from](https://github.com/Alexsander720/continue/blob/main/docs/game-text-sources.md);
  `tools/refresh_reader_i18n.py`, `tools/god_of_war_tables.py` and `games/<game>/tables.py` make the tables again.
  Personal saves and complete text archives are not distributed.
- Steam, Steam Deck and Big Picture are trademarks of Valve Corporation. Continue? is not affiliated with Valve.
- Per-game icons and character portraits in `assets/game_icons/` (PC: `plugin/assets/game_icons/`) and item icon sets
  in `ddsaves/data/*_icons/` identify the games and in-save items and are shown for informational, non-commercial
  purposes. The underlying likenesses and symbols remain the property of the respective rights holders; removal
  requests can be submitted through the project issue tracker.
- YouTube trailers and theme music are downloaded only after the user's explicit consent, locally on the user's own PC.
  The release ZIP packages contain no third-party video or music; the website includes attributed silent trailer excerpts
  listed in `site/DEMO_SOURCES.md`. The user is responsible for following the services' terms and copyright.
  Helper programs (the pinned Python from python.org, yt-dlp, Node and FFmpeg) are third-party software
  under their own licenses; they are downloaded only with consent into the user's Continue? profile, and each archive
  is verified by checksum before use. Provided license texts (for example Node and FFmpeg) travel with the tools.

The optional media tools have separate upstream licenses:

- **Node.js** — MIT; upstream: https://nodejs.org. The downloaded runtime retains its
  license and bundled dependency notices as `LICENSE_node.txt`.
- **FFmpeg builds by BtbN** — the license depends on the selected build. The pinned
  Windows and Linux `*-gpl-*` packages use GPL v3, retained as `LICENSE_ffmpeg.txt`;
  upstream builds and their licensing details: https://github.com/BtbN/FFmpeg-Builds.
- **yt-dlp** — The Unlicense, as declared by the downloaded Python zipapp;
  upstream: https://github.com/yt-dlp/yt-dlp. Bundled dependencies retain their own licenses.

## Third-party code

A few control glyphs of the Windows PC adapter (the palette among them) are adapted from Google
Material Icons. These are separate from the 53 original Continue? SVG files above.
Their Apache-2.0 license is in `pc/assets/licenses/Material-Icons-Apache-2.0.txt` in the PC package.
Source: https://github.com/google/material-design-icons.

The PC theme parser and class translations are adapted from CSS Loader
(https://github.com/DeckThemes/SDH-CssLoader), under GPL-3.0;
the license is retained in `pc/assets/licenses/CSS-Loader-GPL-3.0.txt`.
Packaged CSS themes retain their authors' LICENSE files in each `pc/assets/themes/` folder:
Chromahon/CapyMenu and CapyInputs by Mugen (GPL-3.0, https://codeberg.org/mugen/Chromahon),
Clean Gameview, No Home Edge Fade and Switch Like Home by SuchMeme (MIT), and Round by EMERALD (MIT).
PC adaptations and bundled default options preserve the existing Big Picture appearance.

The brightness bar overlay is adapted from **decky-brightness-bar** (https://github.com/rasitayaz/decky-brightness-bar).
Redistributions must keep this notice and the following license text:

BSD 3-Clause License

Copyright (c) 2024, Raşit Ayaz
Original Copyright (c) 2022-2024, Steam Deck Homebrew

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

## Controller button prompts (PC)

The PC controller prompt subsets in `pc/assets/controller_glyphs/` are derived
from **Kenney Input Prompts 1.5A**, created/distributed by Kenney:
https://kenney.nl/assets/input-prompts . The author labels this pack
**Creative Commons CC0**; the included author notice states
"License: (Creative Commons Zero, CC0)" and links to
http://creativecommons.org/publicdomain/zero/1.0/ . Credit is optional under
the author's notice; Continue? credits Kenney voluntarily. The original notice
is included in `pc/assets/licenses/kenney-input-prompts.txt` and in the PC
package's `licenses/kenney-input-prompts.txt`.

Only Xbox, PlayStation, Steam Deck and Steam Controller prompt subsets are
included. Changes: a viewBox crop preserves the previous button footprint;
the four DualShock face prompts use blue, red, pink and green. The manifest
records the source member, original SHA256, derived SHA256 and modifications
for each SVG. No installed Steam Input artwork is redistributed.
Controller and platform names identify compatible layouts; no endorsement
by their respective owners is implied. The rest of Continue? retains its
existing GPL-3.0-or-later terms and section 7 additional permission.

## Balatro names

`plugin/py_modules/ddsaves/data/balatro.json` contains deck, stake, blind and
challenge names and short interface labels from the installed `Balatro.exe` in
English, Russian, German, Spanish, Brazilian Portuguese and Simplified Chinese.
Its source file and SHA-256 are recorded in `_source`; the generator is
`games/balatro/tables.py`. The Ukrainian interface labels are our own words,
not official game text; game names fall back to English. The game text belongs
to its respective rights holders and remains outside the code license.
No complete localization archive or personal save is distributed; no affiliation
or endorsement is implied.

## Cult of the Lamb quest and item names

`plugin/py_modules/ddsaves/data/cult_of_the_lamb.json` contains the sentences of
the quest list, the titles of quest groups and the names of places, characters,
buildings, items, meals, relics, robes and fleeces they mention, in six source
languages, extracted from the locally installed game. Cult of the Lamb and these
third-party strings belong to Massive Monster and Devolver Digital. The SHA-256
hashes of the source files and the Ukrainian-to-English fallback are recorded in
`_source`. The generator is `games/cult_of_the_lamb/tables.py`. No descriptions,
dialogue, localization archive or game artwork are redistributed; the icons are
drawings of our own in the colours of the game. The strings name what a save
holds; no affiliation is implied.

## Slay the Spire names

`plugin/py_modules/ddsaves/data/slay_the_spire.json` contains the names of the
four heroes, four acts, rooms, bosses and other fights of Slay the Spire, a few
words of its interface and the internal ids of its cards and relics, in all
seven languages of Continue?, taken from the locally installed game. Slay the
Spire and these third-party strings belong to Mega Crit. The SHA-256 of the
source file is recorded in `_source`; the generator is
`games/slay_the_spire/tables.py`. No descriptions, localization archive or game
artwork are redistributed; the icons are drawings of our own in the colours of
the game. No affiliation is implied.

## Celeste names

`plugin/py_modules/ddsaves/data/celeste.json` contains the names of the eleven
areas of Celeste and of their checkpoints and eight words of its interface in six
languages, together with the names of the rooms that are checkpoints and the
numbers of berries, taken from the locally installed game. Celeste and its text
belong to Maddy Makes Games and Extremely OK Games. The SHA-256 of every source
file is recorded in `_source`; the generator is `games/celeste/tables.py`. No
dialog, map, real save or game artwork is redistributed; the icons are drawings
of our own in the colours of the game. No affiliation is implied.

## Stardew Valley names

`plugin/py_modules/ddsaves/data/stardew_valley.json` contains the titles and
objectives of the 64 quests of the journal, the names of the seasons and about
twenty words of the interface of Stardew Valley in six languages, together with
the lists of things that belong to each collection, taken from the locally
installed game. Stardew Valley and its text belong to ConcernedApe. The SHA-256
of every source file is recorded in `_source`; the generator is
`games/stardew_valley/tables.py`. No dialog, map, real save or game artwork is
redistributed; the icons are drawings of our own in the colours of the game. No
affiliation is implied.

## Dead Cells names

`plugin/py_modules/ddsaves/data/dead_cells.json` contains the names of the 85
levels and passages of Dead Cells and nine short texts of its interface in six
languages, together with the internal ids of the things that can be unlocked,
taken from the locally installed game. Dead Cells and its text belong to Motion
Twin and Evil Empire. The SHA-256 of every source file is recorded in `_source`;
the generator is `games/dead_cells/tables.py`. No dialog, real save or game
artwork is redistributed; the icons are drawings of our own in the colours of the
game. No affiliation is implied.

## Hollow Knight names

`plugin/py_modules/ddsaves/data/hollow_knight.json` contains the names of the 50
zones and five nails of Hollow Knight in English and Russian, the name of its
Steel Soul mode in six languages and the internal names of the marks its save
holds. Hollow Knight and its text belong to Team Cherry. The other words of the
card are our own. The generator is `games/hollow_knight/tables.py`. The legacy en/ru
zone and nail names have no recovered source hash. The SHA-256 entries in `_source.files`
cover `Assembly-CSharp.dll` and the Steam achievement schema used for counters.
No dialog, real save or game artwork is
redistributed; the icons are drawings of our own. No affiliation is implied.

## Nine Sols names

`plugin/py_modules/ddsaves/data/nine_sols.json` contains the titles of the zones
and root nodes of Nine Sols and nine words of its interface in seven languages,
together with the internal ids of the things its map and its collections count,
taken from the locally installed game. Nine Sols and its text belong to Red Candle
Games. The SHA-256 of the source file is recorded in `_source`; the generator is
`games/nine_sols/tables.py`. No dialog, real save or game artwork is redistributed;
the icons are drawings of our own in the colours of the game. No affiliation is
implied.

## Crash Bandicoot N. Sane Trilogy names

`plugin/py_modules/ddsaves/data/crash_bandicoot.json` contains the names of the levels
and bosses of the three games and 38 hints of the loading screen in English, German
and Spanish, together with what lies in each level and the times of the relics, taken
from an installed copy. The generator is `games/crash_bandicoot/tables.py`, and
`_source` names the files with their SHA-256. Crash Bandicoot and these texts belong to
Activision Publishing, Inc. The other words of the card are our own. No dialog, real
save or game artwork is redistributed; the icons are drawings of our own in the
colours of the game. No affiliation is implied.

## Clair Obscur: Expedition 33 names and objectives

`plugin/py_modules/ddsaves/data/expedition_33.json` contains texts of Clair Obscur:
Expedition 33 in the seven languages of Continue?: the names of 66 maps and 132 rest
points, the 16 short lines of the main story, the three acts, the epilogue with its two
endings, six characters and 14 words of the interface, together with the identifiers of
the things and quests its counters use. They come from an installed copy; the generator
is `games/expedition_33/tables.py`, and `_source` names the files with their SHA-256.
Clair Obscur: Expedition 33 and its text belong to Sandfall Interactive and Kepler
Interactive. No dialog, real save or game artwork is redistributed; the icons are
drawings of our own. No affiliation or endorsement is implied.

## Cyberpunk 2077 names and objectives

`plugin/py_modules/ddsaves/data/cyberpunk2077.json` contains texts of Cyberpunk 2077
and Phantom Liberty in the seven languages of Continue?: the names of 128 places,
the titles of 377 jobs, the short lines of their objectives and 27 words of the
interface, together with the identifiers of the gigs and scanner hustles and the
district each of them counts for. They come from an installed copy; the generator is
`games/cyberpunk2077/tables.py`, and `_source` names the files with their SHA-256.
Cyberpunk 2077 and its text belong to CD PROJEKT S.A. No dialog, real save or game
artwork is redistributed; the icons are drawings of our own. No affiliation or
endorsement by CD PROJEKT RED is implied.

## Ghost of Tsushima DIRECTOR'S CUT names and objectives

`plugin/py_modules/ddsaves/data/ghost_of_tsushima.json` contains texts of Ghost of
Tsushima DIRECTOR'S CUT in its six languages the card knows: the titles of 276 tales
and the short lines of their objectives, the names of 293 places, 11 titles of the
legend, four acts, four stances and 34 words of the interface, together with the names
of the steps behind every counter and the rounded outlines of the places. They come
from an installed copy; the generator is `games/ghost_of_tsushima/tables.py`, and
`_source` names the files with their SHA-256. The game has no Ukrainian: plain words in
that language are our own. Ghost of Tsushima and its text belong to Sony Interactive
Entertainment and Sucker Punch Productions. No dialog, real save or game artwork is
redistributed; the icons are drawings of our own. No affiliation or endorsement is
implied.

## God of War Ragnarök names and goals

`plugin/py_modules/ddsaves/data/god_of_war_ragnarok.json` contains texts of God of War
Ragnarök in its six languages the card knows: the names of 128 places, the titles of 68
quests of the story and of Valhalla with the 202 lines the journal says about them, and
16 words for what can be found, together with the keys and totals of the counters behind
them. They come from an installed copy; the generator is `tools/god_of_war_tables.py`,
and `_source` names the files with their SHA-256. The game has no Ukrainian: plain words
in that language are our own. God of War Ragnarök and its text belong to Sony Interactive
Entertainment and Santa Monica Studio. No dialog, real save or game artwork is
redistributed; the icons are drawings of our own. No affiliation or endorsement is
implied.

## Hogwarts Legacy names and tasks

`plugin/py_modules/ddsaves/data/hogwarts_legacy.json` contains texts of Hogwarts Legacy
in its six languages the card knows: the titles of 166 quests and the 736 short lines that
name the task of a step, the names of 137 places, five houses and 15 sections of the map
and the Collections, together with the identifiers of the 519 things those sections count.
They come from an installed copy; the generator is `tools/hogwarts_tables.py`, and
`_source` names the files with their SHA-256. The game has no Ukrainian: plain words in
that language are our own. Hogwarts Legacy and its text belong to Warner Bros. Games,
Avalanche Software and Portkey Games. No dialog, real save or game artwork is
redistributed; the icons are drawings of our own. No affiliation or endorsement is implied.

## Life is Strange: Double Exposure names, hints and choices

`plugin/py_modules/ddsaves/data/life_is_strange_double_exposure.json` contains texts of
Life is Strange: Double Exposure in six languages: the titles of the five chapters and of
29 scenes with the one line the chapter menu has for each, the 20 short hints of the album,
the 14 major questions with their answers and six words of the interface. They come from an
installed copy; the generator is `games/life_is_strange_double_exposure/tables.py`, and
`_source` names the files with their SHA-256. Life is Strange: Double Exposure and its text
belong to Square Enix and Deck Nine Games. No dialog, real save or game artwork is
redistributed; the icons are drawings of our own. No affiliation or endorsement is implied.

## Little Nightmares names

`plugin/py_modules/ddsaves/data/little_nightmares.json` contains the names of
the nine chapters and of three counters in the languages the game and its
Enhanced Edition have, and the identifiers of the things that lie in each
chapter. They are taken from the locally installed games; the names belong to
Tarsier Studios and Bandai Namco Entertainment. The SHA-256 of every source file
is recorded in `_source`; the generator is `games/little_nightmares/tables.py`.
The words for Little Nightmares II are our own. No affiliation is implied.

## Fran Bow names and pictures of things

`plugin/py_modules/ddsaves/data/fran_bow.json` contains the titles of the seven
chapters of Fran Bow, the names of the 139 things that fit into Fran's purse in
the five languages the game has them in, and the English names of its 18
achievements with the chapter each belongs to.
`plugin/py_modules/ddsaves/data/fran_bow_icons/` contains the small pictures
the game draws for the same 139 things. Both are taken from the locally
installed game; Fran Bow, its text and its pictures belong to Killmonday Games.
The SHA-256 of every source file is recorded in `_source`; the generators are
`games/fran_bow/tables.py` and `games/fran_bow/pictures.py`. No dialogue, scene
or save of a person is redistributed. No affiliation is implied.

## Hades and Hades II selected UI terms

`plugin/py_modules/ddsaves/data/hades.json` contains names from Hades in its six
languages: regions, weapons and their aspects, resources, the 55 prophecies of
the Fated List, the 21 lines of the Security Log that say how an attempt ended,
and 15 words of the interface, together with the identifiers and numbers a
prophecy or a collection asks for. They come from the HelpText SJSON files and
the Lua scripts that lie next to the game as plain text.

`plugin/py_modules/ddsaves/data/hades2.json` contains names from Hades II in the
seven languages of Continue?: regions, weapons and their aspects, Arcana
cards, incantations, trials and the things they cost, the 89 prophecies of the
Fated List, for 22 of them what to do, the 21 lines of the page Past Deeds that
say how a night ended, and 25 words of the interface, together with the
identifiers, prices and numbers a prophecy, a Forget-Me-Not or a collection asks
for. They come from the HelpText, ScreenText, ShellText and TraitText SJSON files
and the Lua scripts that lie next to the game as plain text.

Hades, Hades II and these strings belong to Supergiant Games and their
respective rights holders. `games/hades/tables.py` and `games/hades2/tables.py`
make the two tables from an installed copy; both tables name their source files
with SHA-256 under `_source.files`. Hades has no Ukrainian, so its names stay
English there (`_source.fallbacks`). A few connecting words are our own. No game
artwork or real save is redistributed; the icons are drawings of our own in the
colours of the games. No affiliation or endorsement by the game creators is
implied.

## Titles in the descriptions of the community

The files in `community_readers/` name chapters and levels the way their games
do. `2582320.json` has the 30 chapter titles of Mixtape in six languages, from
the open localization files of the game (`Chapter.Title` in `Game.locres`).
`2101390.json` has the 27 level titles of Lost and Found Co. in English and
Chinese, from the list of achievements Steam keeps on every computer that has
the game. They belong to their rights holders. No affiliation is implied.
