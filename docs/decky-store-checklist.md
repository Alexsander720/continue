# Decky Loader Plugin Store Status & Technical Checklist

## Distribution Status

**Continue? is not submitted to `SteamDeckHomebrew/decky-plugin-database`.**

The Decky Plugin Store policy does not accept plugins written with AI/LLM coding agents. Much of Continue?'s codebase was developed with AI coding agents (under human design, real-save testing, and verification), so out of respect for the store's rules we do not open a store submission PR.

Continue? is distributed directly via [GitHub Releases](https://github.com/Alexsander720/continue/releases/latest) (`Decky → Settings → Developer → Install from URL/ZIP`), while still following Decky's technical and security standards below.

---

## Technical & Security Compliance (Verified)

- **Non-root execution:** `plugin/plugin.json` sets `"flags": []` (runs as the unprivileged `deck` user, no `root` flag).
- **Modern API version & metadata:** `plugin/plugin.json` sets `"api_version": 1`, `"name": "Continue"`, `"author": "Doctor_Nerd"`, `"tags": ["library", "style"]`.
- **Decky 3.3.1 / Python 3.14 compatibility:** `plugin/py_modules/game_visuals.py` treats `xml.etree.ElementTree` as optional; the entire backend is pure Python stdlib with zero bundled binaries or native `.so` wheels.
- **Sandboxed save readers:** `plugin/py_modules/reader_sandbox.py` runs save readers inside a read-only `bubblewrap` (`bwrap --unshare-all --new-session --die-with-parent`) child process with a 10 s timeout, 512 MB cap, and ancestor-symlink checks, falling back cleanly if user namespaces are unavailable.
- **Safe standalone default for Git builds (fixed in v0.1.6):** `plugin/main.py` (`Plugin._is_standalone()`) defaults to standalone mode whenever no explicit owner-hub marker is present, seeding game icons automatically even without a build-time `RELEASE.json`.
- **Explicit consent for optional media:** In standalone defaults (`plugin/main.py`), `youtube_consent: False`, `theme_music_consent: False`, `recording_enabled: False`, and `bg_source: "steam"`.
- **Clean unload:** `Plugin._unload()` cancels background media tasks; frontend `onDismount()` unpatches `/library/app/:appid` and all UI hooks.
- **Licensing:** GPL-3.0-or-later (`LICENSE` + `NOTICE.md`).
- **Store-compatible build & banner verified:** A reproducible `pnpm` v9 + `@decky/rollup` + `@decky/api` build and a 1280×720 PNG banner (`docs/img/decky-store-banner.png`) were tested on a real Steam Deck (SteamOS 3.9.2, Decky v3.2.9, Python 3.14.6) before pausing store submission due to the LLM-code policy above.
