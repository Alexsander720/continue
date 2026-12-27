# Games added by the community

Each `<appid>.json` here teaches Continue? to read the saves of one more game. It is a description, not a program: where the save is and which values belong on the card. Games whose saves need more than that are read by Continue? itself.

Players get these games by switching on **Games added by the community** in Continue? (in the panel on the Steam Deck, under **Library** on the PC). Continue? then downloads `catalog-v1.json`, which is built from the files in this folder, and looks for a newer one once a week. Nobody has to update the plugin for a new game.

## Add a game

1. Write the description. [The five steps and two working examples](../docs/community-readers.md), [templates to start from](../examples/community_readers/README.md).
2. From the repository root run `python tools/validate_community_reader.py <appid>.json --save path/to/local_copy` on both local stages; review matched/missing fields. Keep saves on your computer and share only the definition and non-sensitive before/after observations. Then try it on your own device: put `<appid>.json` into Downloads, open the settings of this game and press **Add a game description (JSON)**.
3. Add the two fields a shared description needs: `name`, the game's title exactly as on Steam, and `author`, the name to show next to it.
4. Send it:
   - **with a pull request:** save it here as `<appid>.json`, run `python tools/build_community_catalog.py`, and commit both files;
   - **without Git:** paste it into a [community reader issue](https://github.com/Alexsander720/continue/issues/new?template=community_reader.yml).

Follow the [single route and format matrix](../docs/community-readers.md#choose-the-contribution-route): runtime reads JSON/INI/XML/GVAS/SQLite/MessagePack/regex text; inspector compares JSON/INI/XML/GVAS/SQLite; inspector generates selected JSON/INI/XML drafts only. Use manual templates/schema for GVAS/SQLite, or the Python scaffold for custom formats.

## What is in the list

| Game | On the card | How it was checked |
|---|---|---|
| Mixtape | The chapter you are in, by the title the game gives it; chapters finished out of 34 | The save keeps the chapters in the order they were played: 30 finished ones and the one just started |
| Split Fiction | Side stories out of 12, benches out of 6, jumps; trick points of Mio and Zoe if you switch them on | Steam's achievements agree: "all side stories" is unlocked at 12, "all 6 benches" still locked at 4 |
| Lost and Found Co. | The level played last; levels at 100% out of 27 | Two levels of one save, before and after, and the achievement of the finished one |

## What gets in

- **Every field is proven on your own saves.** Compare at least two moments of one playthrough. The value has to change the way the game shows it: a chapter that goes from 3 to 4, a counter that grew by the two items you picked up. A number that looks right once is not enough.
- **Names come from the game.** Chapter titles, places and totals are written as the game writes them. If you do not know the name behind an id, leave the id out of `map`; Continue? then shows nothing instead of a guess.
- **Nothing personal.** No save files, no account numbers in `path` (`YOUR_STEAM_ID` together with `"account_dir_wildcard": true` finds the right folder), no user names.
- **No spoilers.** Show where the player is, not what comes next.
- Games that already have a built-in reader are not accepted, and neither are encrypted saves: a description cannot decrypt anything.

Every pull request is checked automatically: a description that Continue? itself would not accept does not pass.
