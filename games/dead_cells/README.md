# Dead Cells (588650)

LIVE public reader #30. Shows runs, lifetime cells earned and lifetime gold earned,
proven on seven forward public snapshots. Completed runs and boss-rune activation
are constant zero and hidden. No current place/chapter/objective is inferred.

Save discovery uses the existing Steam helpers on Windows and Steam Deck/Linux:
`<steam>/userdata/<account>/588650/remote/user_*.dat` and
`<library>/steamapps/common/Dead Cells/save/user_*.dat` (also for Proton installs).
Explicit slot files, save directories and installation directories are accepted.
The newest eligible slot is selected. No fixed drive, account or library is used.

Only the observed legacy envelope version 1 and supported HXS constructs are
accepted. Modern/changed formats fail closed until separately proven. Profile IDs
and arbitrary strings never appear on the card. See proof.md for all limitations,
raw golden values, progression, SHA-256 provenance and the five acceptance gates.

Generate official six-language name tables with `python games/dead_cells/tables.py GAME_FILES`.
They remain local and ignored; the numeric runtime card needs no game-text tables.
Generate original icons with `python games/dead_cells/generate_icons.py plugin/assets/game_icons/588650`.

Run `python tools/run_game_tests.py dead_cells` and
`python tools/gate/check_cards.py dead_cells` with the ignored evidence present.
