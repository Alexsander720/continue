# Starter Community JSON Readers

Ready-to-adapt reader templates in seven languages for the four most common text formats (`json`, `ini`, `xml`, `regex`). [`community_readers.py`](../../plugin/py_modules/community_readers.py) also reads Unreal Engine `gvas`, `sqlite` and `msgpack`. A definition is data: no code from it is ever executed.

| Template | Format | Save Root | Good starting point for |
| --- | --- | --- | --- |
| [`template_json_rpg.json`](template_json_rpg.json) | `json` | `documents` | RPG / Godot / Unity JSON saves with localized region maps |
| [`template_json_steam_cloud.json`](template_json_steam_cloud.json) | `json` | `remote` | Steam Cloud (`userdata/<uid>/<appid>/remote`) JSON profiles |
| [`template_ini_gamemaker.json`](template_ini_gamemaker.json) | `ini` | `localappdata` | GameMaker / classic INI saves (`[Section] key=value`) |
| [`template_xml_unity_prefs.json`](template_xml_unity_prefs.json) | `xml` | `appdata` | XML save slots with localized unit suffixes |
| [`template_regex_text_log.json`](template_regex_text_log.json) | `regex` | `saved_games` | Plain-text key/value saves (Thompson NFA, zero backtracking) |
| [`template_linux_roguelike.json`](template_linux_roguelike.json) | `json` | `linux_data` | Native SteamOS / Linux `~/.local/share` indie saves |

## How to use

1. Copy the closest template to `<data_dir>/community_readers/<appid>.json` (replace `<appid>` with your game's Steam AppID — built-in readers always take precedence).
2. Update `root`, `path`, and field extraction paths to match your game's real save file.
3. Validate locally before launching Steam:

```bash
python tools/validate_community_reader.py path/to/<appid>.json --save path/to/copy_of_save
```

See the full schema reference in [`docs/community-readers.md`](../../docs/community-readers.md). When it works, [share it](../../community_readers/README.md) so other players get the game too.
