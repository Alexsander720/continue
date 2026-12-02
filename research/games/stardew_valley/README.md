# stardew_valley

Steam AppID: `413150`. Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

This contribution blueprint displays no facts. Read [proof.md](proof.md) for
verified schema or additional blockers, save-path evidence, source SHA-256
values and localization coverage.

Run `python tools/run_game_tests.py stardew_valley` for offline synthetic tests.
Run `python tools/gate/check_cards.py stardew_valley` for the expected proof failure.
Generate local language tables with `python games/stardew_valley/tables.py GAME_FILES`.
Generated game content and real stages stay ignored and must not be committed.
