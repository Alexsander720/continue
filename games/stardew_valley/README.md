# stardew_valley

Officially localized season and day, day-of-month, current gold, and played time in H:MM:SS.

Runtime: `ddsaves.stardew_valley.read(path_or_dir=None, *, language=None)`. Contribution reader delegates directly.

%APPDATA%/StardewValley/Saves/*/SaveGameInfo. Proton: proton_user(413150) / AppData/Roaming/StardewValley/Saves/*/SaveGameInfo. Native Linux/Deck: deck_home() / .config/StardewValley/Saves/*/SaveGameInfo. Explicit save file, farm directory or saves root is accepted.

Unproven: year and deepestMineLevel (constant across the Bob pair). No names, farm names, favoriteThing, relationships, completion totals or personal text are returned.

Six official languages plus explicit Ukrainian-to-English fallback. No inferred names or totals. See [proof.md](proof.md) for stages, source hashes, limits and five acceptance gates. Saves and full tables are local gitignored input. Only minimal runtime terms are shipped; see NOTICE.md.

```console
python games/stardew_valley/tables.py "<local Stardew installation>" --runtime-output plugin/py_modules/ddsaves/data/stardew_valley.json
# Reproduce from staged local extractions:
python games/stardew_valley/tables.py --from-extracted games/stardew_valley/data --runtime-output plugin/py_modules/ddsaves/data/stardew_valley.json
python tools/run_game_tests.py stardew_valley
python tools/gate/check_cards.py stardew_valley
python games/stardew_valley/generate_icons.py plugin/assets/game_icons/413150
```
