# Decky Loader Plugin Store Readiness Checklist

This checklist tracks what Continue? already satisfies for `SteamDeckHomebrew/decky-plugin-database` (Testing Store -> Main Store) and what remains before opening a store PR.

---

## Already Ready (PASS)

- **Non-root execution:** `plugin/plugin.json` sets `"flags": []` (runs as the unprivileged `deck` user, no `root` flag).
- **Modern API version & metadata:** `plugin/plugin.json` sets `"api_version": 1`, `"name": "Continue"`, `"author": "Doctor_Nerd"`, `"tags": ["library", "style"]`.
- **Decky 3.3.1 / Python 3.14 compatibility:** `plugin/py_modules/game_visuals.py` treats `xml.etree.ElementTree` as optional; the entire backend is pure Python stdlib with zero bundled binaries or native `.so` wheels.
- **Sandboxed save readers:** `plugin/py_modules/reader_sandbox.py` runs save readers inside a read-only `bubblewrap` (`bwrap --unshare-all --new-session --die-with-parent`) child process with a 10 s timeout, 512 MB cap, and ancestor-symlink checks, falling back cleanly if user namespaces are unavailable.
- **Safe standalone default for Git builds (fixed in v0.1.6):** `plugin/main.py` (`Plugin._is_standalone()`) now defaults to standalone mode whenever no explicit owner-hub marker is present, so Git-built Decky Store packages use `STANDALONE_DEFAULTS` and seed game icons automatically even without a build-time `RELEASE.json`.
- **Explicit consent for optional media:** In standalone defaults (`plugin/main.py`), `youtube_consent: False`, `theme_music_consent: False`, `recording_enabled: False`, and `bg_source: "steam"`.
- **Clean unload:** `Plugin._unload()` cancels background media tasks; frontend `onDismount()` unpatches `/library/app/:appid` and all UI hooks.
- **Licensing:** GPL-3.0-or-later (`LICENSE` + `NOTICE.md`).

---

## Remaining Blockers Before Opening a Store PR

1. **Reproducible frontend build (`pnpm` v9 + `@decky/rollup` + `@decky/api`):**
   - **Current state:** `plugin/dist/index.js` is hand-authored ES module JS calling `window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit`; `plugin/package.json` has no `build` script, `@decky/api`/`@decky/ui`/`@decky/rollup` dependencies, or `pnpm-lock.yaml` (`lockfileVersion: 9.0`).
   - **Decky Store requirement:** Store CI runs `pnpm i --frozen-lockfile && pnpm run build` from source and rejects direct `__DECKY_SECRET_INTERNALS` usage.
   - **Action:** Move `plugin/dist/index.js` to `plugin/src/index.js` (no TypeScript rewrite needed since the UI already uses `React.createElement`), replace the 12-line bootstrap header with `@decky/api` (`definePlugin`, `call`, `routerHook`) + `@decky/ui`, add `rollup.config.js` using `@decky/rollup`, commit `pnpm-lock.yaml` (pnpm v9), and keep the `const DATA = ...` runtime path intact for PC compatibility.

2. **Store thumbnail PNG (`publish.image` in `plugin/plugin.json`):**
   - **Current state:** `plugin/plugin.json` has `"image": ""`.
   - **Decky Store requirement:** Direct HTTPS URL to a PNG image displayed in the store listing.
   - **Action:** Commit a clean 16:9 PNG banner (e.g., `docs/img/decky-store-banner.png`) and set `publish.image` to its raw GitHub HTTPS URL.

3. **Submodule root layout (`plugin/` subfolder vs repository root):**
   - **Current state:** This repository is a monorepo (`plugin/`, `pc/`, `games/`, `site/`, `tools/`, `docs/`).
   - **Decky Store requirement:** `SteamDeckHomebrew/decky-plugin-database` mounts each plugin as a Git submodule at `plugins/<slug>/` and expects `plugin.json`, `package.json`, `pnpm-lock.yaml`, `rollup.config.js`, `main.py`, `py_modules/`, `LICENSE`, and `NOTICE.md` at the submodule root (no empty `backend/` folder).
   - **Action:** Publish a generated `decky-store` branch (or mirror repo via `git subtree split --prefix=plugin` plus `LICENSE` and `NOTICE.md`) synced on each release tag, and point the `decky-plugin-database` submodule at it.

4. **Real Steam Deck verification of the built artifact:**
   - Install the `pnpm run build` output on a real Steam Deck running Decky 3.3.1 (Python 3.14), verify supported game pages, unsupported game pages, and clean plugin disable/unload before opening the PR to `SteamDeckHomebrew/decky-plugin-database`.
