# Templates for adding a game

Take the one closest to the save of your game and change the paths and names. The texts are there in seven languages; only English is required. Apart from the formats below Continue? also reads Unreal Engine saves (`gvas`), `sqlite` and `msgpack`: for those start from any template and change `format`.

| Template | Format | Where the save is | Good for |
| --- | --- | --- | --- |
| [`template_json_rpg.json`](template_json_rpg.json) | `json` | `documents` | A save in JSON where places need proper names (Godot, Unity) |
| [`template_json_steam_cloud.json`](template_json_steam_cloud.json) | `json` | `remote` | A JSON save in the Steam Cloud folder (`userdata/<account>/<appid>/remote`) |
| [`template_ini_gamemaker.json`](template_ini_gamemaker.json) | `ini` | `localappdata` | GameMaker and other saves with `[Section]` and `key=value` |
| [`template_xml_unity_prefs.json`](template_xml_unity_prefs.json) | `xml` | `appdata` | An XML save where a value needs a unit after it |
| [`template_regex_text_log.json`](template_regex_text_log.json) | `regex` | `saved_games` | Plain text without a fixed structure |
| [`template_linux_roguelike.json`](template_linux_roguelike.json) | `json` | `linux_data` | A native Linux game with its save in `~/.local/share` |

## How to use

1. Save the template as `<appid>.json`, where `<appid>` is the number of your game from the address of its Steam page.
2. Change `root`, `path` and the paths of the values to match the save of your game.
3. Check it on a copy of the save. The last part of the answer is the card itself:

   ```bash
   python tools/validate_community_reader.py path/to/<appid>.json --save path/to/copy_of_save
   ```
4. Put the file into Downloads, open the settings of this game in Continue? and press **Add a game description (JSON)**.

Every field is explained in [Add a game with one JSON file](../../docs/community-readers.md). When it works, [share it](../../community_readers/README.md) so that other players get the game too.
