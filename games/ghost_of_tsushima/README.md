# Ghost of Tsushima DIRECTOR'S CUT (`2215430`)

## Where the saves are
`Documents/Ghost of Tsushima DIRECTOR'S CUT/<steam id>/` (also a `Documents` kept in OneDrive), the same folder inside Proton. The card
shows the slot that was written last: `auto.sav`, `manual_*.sav`, `quick_*.sav`, `backup_*.sav` or the slot of a second playthrough.
`user.sav` next to them holds only settings.

## What the card shows
**Where you stopped:** the region and the smallest place on the map around Jin ("Izuhara - Komoda Town"), the tale you track and the
objective that waits in it, in the words of the game. When nothing is tracked, the act of the story: "Act II: Reclaim Castle Shimura".

**Facts:** the title of your legend, the four stances (a stance you don't have yet is dim), the upgrades of the Sakai Katana out of 6.

**Story:** tales of Jin's Journey out of 24, Tales of Tsushima out of 61, Mythic Tales out of 7.
**Activities:** Inari shrines out of 49, hot springs 18, haiku 19, bamboo strikes 16, Shinto shrines 16, lighthouses 8, Pillars of Honor 23,
duels 25, occupied locations 56.
**Collections:** Sashimono banners out of 80, Mongol artifacts 50, records 40, singing crickets 20.
**Iki Island**, once you have been there: its story out of 9 tales, Tales of Iki 8, occupied locations 6, memories of your father 5, animal
sanctuaries 9, archery challenges 8, records 25, Sakai banners 30.

**At the end:** unspent technique points, supplies, flowers.

## Files
- `tables.py` takes the lists behind the counters, the words, the objectives and the zones of the map out of the installed game.
  `tools/sucker_punch.py` reads its files; it needs the module `lz4` (`pip install lz4`), the plugin does not.
- `proof.md` says which stages back every field.
- `test_reader.py` builds its own slots with `tests/ghost_saves.py`.
