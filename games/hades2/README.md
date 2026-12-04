# hades2

Region (`place` across The Crossroads, Underworld, Surface, and Chaos), Runs, equipped Nocturnal Arm (`weapon`), Arcana grasp (`arcana`), Oath of the Unseen (`fear`), and Kudos (`kudos`).

Runtime: `ddsaves.hades2.read(path_or_dir=None, *, language=None)`. Contribution reader delegates directly.

`%USERPROFILE%/Saved Games/Hades II/Profile[0-9]*(?:_Temp)?.sav` and its `Saves/` subdirectory. Proton: `proton_user(1145350)` / `Saved Games/Hades II` (and `Saves/`). Backups `.bak*` are excluded. Explicit `.sav` file or directory is accepted; internal `SGB1` v18 timestamp resolves active mid-run `_Temp.sav` vs Crossroads `ProfileN.sav`.

All seven Continue? target languages (`en`, `ru`, `uk`, `de`, `es`, `pt-br`, `zh-cn`) come verbatim from official `HelpText.<lang>.sjson` files with zero fallbacks. See [proof.md](proof.md) for stages, SHA-256 provenance, limits, and acceptance gates. Only minimal runtime terms are shipped; see `NOTICE.md`.

```console
python games/hades2/tables.py "<local Hades II installation>"
python tools/run_game_tests.py hades2
python tools/gate/check_cards.py hades2
```
