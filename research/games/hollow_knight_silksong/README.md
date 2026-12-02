# hollow_knight_silksong

Steam AppID: `1030300`. Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

This is a contribution blueprint. The card displays no facts. Read [proof.md](proof.md)
for verified schema, source SHA-256 values, exact path construction, platform
limitations, localization coverage and remaining blockers.

Run `python tools/run_game_tests.py hollow_knight_silksong` for offline synthetic CI tests.
Run `python tools/gate/check_cards.py hollow_knight_silksong` to see the expected proof failure.
Local generated tables and stages are ignored; do not commit game content.

Save research is additionally blocked by the shipped encryption route. No decoder
or localization extraction is claimed. Tests verify the refusal boundary.
