# Linux Desktop Big Picture (experimental)

Run Continue? without Decky in a Linux desktop session with Steam Big Picture. The installer targets Bazzite, ChimeraOS, Arch and Ubuntu Desktop; these distributions still need live Steam/controller acceptance. Steam Deck Game Mode should use the [Decky package](install-deck.md).

Requires Bash, Python **3.10+**, and an ordinary desktop user account. A systemd user session is optional. No administrator privileges, pip packages or game launches are required.

## Install from this checkout

The already-published v0.1.7 ZIPs predate this installer. Use a complete source checkout containing `pc/install_linux.sh`, `plugin/`, `pc/`, and `plugin/dist/index.js`. Future PC packages also include the installer; extract the whole package before running it.

From the repository/package root:

```bash
bash pc/install_linux.sh install --dry-run
bash pc/install_linux.sh install
bash pc/install_linux.sh status
```

It prints its destinations, copies the application into `~/.local/share/continue-bp/app`, and creates `~/.config/systemd/user/continue-bp.service`. It enables and starts that service with `systemctl --user`. `XDG_DATA_HOME` and `XDG_CONFIG_HOME` are respected. Settings, cache and logs remain in the Continue data directory; the service log is `logs/bp.log`.

The service can start before Steam and wait for its UI. Inspect it with:

```bash
systemctl --user status continue-bp.service --no-pager
journalctl --user -u continue-bp.service -n 50
```

### Enable Steam debugging yourself

Continue needs Steam's local remote debugging endpoint at **127.0.0.1:8080**. It permits other local processes to control Steam's UI while enabled. The installer prints these instructions and never edits or restarts Steam.

When you choose to exit and relaunch Steam, run:

```bash
steam -cef-enable-debugging
```

For persistence, copy your distribution's Steam `.desktop` launcher into `~/.local/share/applications/` and, if you consent, add `-cef-enable-debugging` to its `Exec=steam` line. Preserve existing arguments and `%U`. Launch Steam with that user override. Do not restart Steam while a game is running. Confirm that `http://127.0.0.1:8080/json` lists `SharedJSContext`, then open Big Picture and a supported game's page.

Flatpak Steam may use `flatpak run com.valvesoftware.Steam -cef-enable-debugging`. Its filesystem restrictions and distro-specific Game Mode launchers need separate verification; the installer does not change them. Use `--save-dir` in the [save-request collector](add-a-game.md#collect-a-save-request-bundle) if automatic save discovery misses that layout.

### Options and manual startup

```bash
bash pc/install_linux.sh install --port 8794
bash pc/install_linux.sh install --no-systemd
bash ~/.local/share/continue-bp/run.sh
bash pc/install_linux.sh status --no-systemd
```

`--port` changes Continue's loopback **media port** (default 8793), not Steam's debugging port. Ports 1024–65535 except 8080 are accepted. `--no-systemd` installs a manual launcher without starting a background process. Use it when the desktop has no systemd user session; if a managed service already exists, uninstall that service first. `--dry-run` prints intended changes without writing files or changing services.

## Update and remove

Get the next complete checkout/package and rerun `install`. The Linux service does not run the Windows automatic updater. Stop a manually started service before replacing it. Application files are replaced; settings/cache/logs are retained.

```bash
bash pc/install_linux.sh uninstall --dry-run
bash pc/install_linux.sh uninstall
# For a manual installation:
bash pc/install_linux.sh uninstall --no-systemd
```

Uninstall stops Continue, removes its application/launcher and managed user service, and preserves settings, cache, logs and the install receipt for reinstall. It leaves Steam's debugging configuration alone; remove the launch flag from your own launcher if you added it. Keep a copy of the installer to manage an installed service.

Linux imports and defaults have automated coverage. Live Steam injection, controller navigation and suspend/resume require Linux hardware testing; Windows-only diagnostics and installers remain Windows tools.
