# dead_cells

Steam AppID: `588650`. Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

This contribution blueprint displays no facts. Read [proof.md](proof.md) for
verified schema or additional blockers, save-path evidence, source SHA-256
values and localization coverage.

Run `python tools/run_game_tests.py dead_cells` for offline synthetic tests.
Run `python tools/gate/check_cards.py dead_cells` for the expected proof failure.
Generate local language tables with `python games/dead_cells/tables.py GAME_FILES`.
Generated game content and real stages stay ignored and must not be committed.

Save decoding is additionally blocked by the unknown binary schema. The working
asset generator extracts official names; the reader deliberately refuses saves.
