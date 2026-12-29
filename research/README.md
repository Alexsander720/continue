# Game Save Research Blueprints

Each directory under `research/games/<slug>/` holds ground-truth save format research, pure-stdlib decoders, official localization extraction notes, and synthetic CI tests for a game that is **currently BLOCKED awaiting 3+ sequential real playthrough saves from one playthrough** (Continue?'s five-part proof gate).

Nothing in `research/games/` is wired into the shipped runtime (`plugin/py_modules/ddsaves/`). Once real sequential saves are verified against the proof gate, the pack graduates into `games/<slug>/` and into the public runtime.

## Help Unlock These Games

If you play any of the games below and have 2–4 saves from different stages of one playthrough, you can bundle them safely with `pc/collect_save.py <appid>` (or the in-plugin **Collect save for game request** button) and share them in [GitHub Discussions #6](https://github.com/Alexsander720/continue/discussions/6).

| Game | AppID | Pack |
|---|---:|---|
| Alan Wake 2 (Epic Games Store) | none | `research/games/alan_wake_2/` |
| Black Myth: Wukong | 2358720 | `research/games/black_myth_wukong/` |
| BLEACH Rebirth of Souls | 1689620 | `research/games/bleach_rebirth_of_souls/` |
| Darwin's Paradox | 2989180 | `research/games/darwins_paradox/` |
| Dead as Disco | 3404260 | `research/games/dead_as_disco/` |
| Doki Doki Literature Club Plus! | 1388880 | `research/games/ddlc_plus/` |
| ENSLAVED: Odyssey to the West | 245280 | `research/games/enslaved/` |
| Hollow Knight: Silksong | 1030300 | `research/games/hollow_knight_silksong/` |
| Life is Strange: Reunion | 2624870 | `research/games/life_is_strange_reunion/` |
| OneShot: World Machine Edition | 2915460 | `research/games/oneshot_wme/` |
| Onimusha: Way of the Sword | 2638890 | `research/games/onimusha_way_of_the_sword/` |
| Plague Inc: Evolved | 246620 | `research/games/plague_inc/` |
| Sid Meier's Civilization VI | 289070 | `research/games/civilization_vi/` |
| Sifu | 2138710 | `research/games/sifu/` |
| Superliminal | 1049410 | `research/games/superliminal/` |
| TEKKEN 8 | 1778820 | `research/games/tekken_8/` |
| The Wolf Among Us Remastered | 3884860 | `research/games/wolf_among_us/` |

## Running Research Tests

```console
python -I tools/run_game_tests.py --root research <slug>
```

Celeste and Cyberpunk 2077 graduated to `games/` and the public runtime after sequential public-save verification.

Hades and Stardew Valley graduated to `games/` and the public runtime with seven and two sequential public-save stages respectively.

Dead Cells (588650) graduated to [games/dead_cells](../games/dead_cells/), Balatro, Dispatch and Hades II followed.

Fran Bow (362680) graduated to [games/fran_bow](../games/fran_bow/). The early blueprint had guessed the save format of an
older build; it is gone.
