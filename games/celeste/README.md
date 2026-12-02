# Celeste (504230) - public reader 26

The live card shows the official localized LastArea name (plus B/C-side when
applicable), total strawberries, total deaths, and play time as H:MM:SS.
Four fields are proven on two sequential public stages; a separate three-stage
playthrough cross-checks the schema. See proof.md and stages.json for goldens,
source URLs and exact SHA-256 identities. No saves or full game tables ship.

Windows/Proton: `Saves/[0-9]*.celeste` under the Celeste install discovered
across Steam libraries. Native Linux/Deck: `~/.local/share/Celeste/Saves/`.
An explicit save file, Saves directory, or install root is also accepted.
The newest numbered slot wins; backups and settings are not searched.

Regenerate the selected runtime table with:
`python games/celeste/tables.py GAME_INSTALL --output plugin/py_modules/ddsaves/data/celeste.json`.
Only 11 area names and four official terms are selected in six source languages;
Ukrainian explicitly falls back to English. The play-time label is Continue?'s.
Other decoded research candidates, player names, flags, assists and guessed
totals are excluded. Chapter/objective remain null.

`python games/celeste/generate_icons.py plugin/assets/game_icons/504230` produces
original white 256x256 RGBA silhouettes using only stdlib geometry and PNG encoding.

Verify with `python tools/run_game_tests.py celeste` and
`python tools/gate/check_cards.py celeste` (real stages remain ignored locally).
