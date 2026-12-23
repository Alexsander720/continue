## Summary

<!-- What changed and why? Link any related Issue or Discussion. -->

## PR Type

- [ ] Game reader (`games/<slug>/`) — see [docs/add-a-game.md](https://github.com/Alexsander720/continue/blob/main/docs/add-a-game.md)
- [ ] Game for the community list (`community_readers/<appid>.json`) — see [community_readers/README.md](https://github.com/Alexsander720/continue/blob/main/community_readers/README.md)
- [ ] Bugfix / UI / runtime (`plugin/`, `pc/`, `site/`)
- [ ] Documentation / translation / tooling

## Game Reader PR Checklist

<!-- Skip this section if your PR does not add or modify a game reader. -->

- [ ] Followed [docs/add-a-game.md](https://github.com/Alexsander720/continue/blob/main/docs/add-a-game.md) and scaffolded under `games/<slug>/` (`python tools/new_game.py <slug> --appid <APPID> --name "<Title>"`)
- [ ] Reader is stdlib-only, strictly read-only, and safe under Linux `bubblewrap` (`NATIVE_DIRS` declared if using native Linux save paths)
- [ ] Every displayed field is proven across >=2 ordered saves (`proof.md` + `stages.json`); unproven fields stay hidden in `unproven[]`
- [ ] Real saves stay out of Git (`stages/.gitignore`); local-stage tests use `@unittest.skipUnless`, plus portable synthetic unit tests for CI
- [ ] Local checks passed:
  - `python -I tools/run_game_tests.py <slug>`
  - `python tools/gate/check_cards.py <slug>`
  - `python tools/gate/check_cards.py --allow-missing-stages <slug>`
  - `python tools/scan_private.py`

## Community List Checklist

<!-- Skip this section if your PR does not touch community_readers/. -->

- [ ] `name` is the exact Steam title, `author` is the name you want shown
- [ ] Every field was compared with the game at two or more moments of one playthrough (describe them below)
- [ ] No save files, account numbers or user names; ran `python tools/build_community_catalog.py` and committed `catalog-v1.json`

## Bugfix / UI / Docs PR Checklist

<!-- Skip this section if your PR is strictly a new game reader under games/. -->

- [ ] Ran relevant checks: `python tools/local_ci.py`, `python tools/check_links.py`, and `node --check` on touched `.js` files
- [ ] EN / UK / RU strings and docs updated together where affected (no invented translations for game titles)
- [ ] Verified affected target(s): Steam Deck / Windows PC Big Picture / `site/` showcase (note tested setups vs remaining limits below)
- [ ] No personal paths, Steam IDs, save files, or secrets (`python tools/scan_private.py` -> 0 findings)

## Verification & Remaining Limits

<!-- Paste actual check outputs or screenshots, and clearly note anything not verified (e.g. real Steam Deck or Windows Big Picture hardware). -->
