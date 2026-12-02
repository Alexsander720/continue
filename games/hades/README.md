# hades

Runs, Darkness (active allocated meta points), and Heat (active pact setting), plus the officially localized home location.

Runtime: `ddsaves.hades.read(path_or_dir=None, *, language=None)`. Contribution reader delegates directly.

%USERPROFILE%/Saved Games/Hades/Profile[0-9]*.sav and its Saves/ subdirectory. Proton: proton_user(1145360) / Saved Games/Hades (and Saves/). Backups .bak* are excluded. Explicit .sav file or directory is accepted.

Unproven: place (constant), god_mode and hell_mode. No clear count, bosses, completion percent, invented totals or arbitrary save text are displayed.

Six official languages plus explicit Ukrainian-to-English fallback. No inferred names or totals. See [proof.md](proof.md) for stages, source hashes, limits and five acceptance gates. Saves and full tables are local gitignored input. Only minimal runtime terms are shipped; see NOTICE.md.

```console
python games/hades/tables.py "<local Hades installation>"
# Reproduce from the staged local extraction:
python games/hades/tables.py --extract games/hades/data/hades_extract.json
python tools/run_game_tests.py hades
python tools/gate/check_cards.py hades
python games/hades/generate_icons.py plugin/assets/game_icons/1145360
```
