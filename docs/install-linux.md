# Install on desktop Linux

Continue? can run without Decky on an ordinary Linux PC. It adds the card to Big Picture in the Steam you already use. On a Steam Deck install the [Decky plugin](install-deck.md) instead.

**This is experimental.** The installer and the program pass their tests, but nobody has tried them yet with a real Steam and a controller on Bazzite, ChimeraOS, Arch or Ubuntu. If you do, [tell how it went](alpha-testers.md): good news helps too.

You need Steam, Bash and Python 3.10 or newer. You do not need administrator rights or pip packages.

## Install

1. Download `continue-pc-0.3.0.zip` from the [latest release](https://github.com/Alexsander720/continue/releases/latest) and unpack all of it.
2. Open a terminal in the unpacked `Continue` folder and run the installer. To see first what it would do, add `--dry-run`: then nothing is written.

   ```bash
   bash pc/install_linux.sh install
   ```

3. Close your games, exit Steam and start it with one extra option:

   ```bash
   steam -cef-enable-debugging
   ```

4. Open Big Picture and the page of any game.

The option opens Steam's own debugging port on this PC, `127.0.0.1:8080`. Continue? adds itself to Steam's pages through it. While the port is open, other programs on this PC can control Steam's windows through it too, so the installer never turns it on for you and never restarts Steam.

To have the option every time, copy the Steam launcher of your distribution (a `.desktop` file) into `~/.local/share/applications/` and add `-cef-enable-debugging` to its `Exec=steam` line. Leave the rest of the line as it is, `%U` too.

With Steam from Flatpak the command is `flatpak run com.valvesoftware.Steam -cef-enable-debugging`. Nobody has checked that version yet. Experimental desktop Linux discovery covers native, Flatpak and Snap Steam roots, custom XDG save paths, and Bazzite’s symlinked `$HOME`; real desktop Linux acceptance is still pending.

## What goes where

| Place | What it is |
|---|---|
| `~/.local/share/continue-bp/app` | The program |
| `~/.local/share/continue-bp` | Your settings, downloaded backgrounds and the log, `logs/bp.log` |
| `~/.config/systemd/user/continue-bp.service` | A user service: it starts Continue? when you log in and waits for Steam |

If you use `XDG_DATA_HOME` or `XDG_CONFIG_HOME`, the installer follows them.

## Update and remove

Continue? does not update itself on Linux. Unpack the new package and run the installer again; your settings stay.

```bash
bash pc/install_linux.sh uninstall
```

This removes the program and the service. Settings, backgrounds and the log stay in `~/.local/share/continue-bp`, so delete that folder yourself if you do not need them. If you added the option to a launcher of Steam, take it out there.

## Without systemd, or with another port

- `--no-systemd` installs only the program. Start it yourself with `bash ~/.local/share/continue-bp/run.sh`, and add the same option to `status` and `uninstall`.
- `--port 8794` moves the port on which Continue? serves its pictures and videos. The usual one is 8793. Steam's own port stays 8080.

## If the card does not appear

1. Open `http://127.0.0.1:8080/json` in a browser on this PC. If the page does not open, Steam was started without the option.
2. See whether Continue? is running, and what it wrote last:

   ```bash
   bash pc/install_linux.sh status
   ```

   ```bash
   journalctl --user -u continue-bp.service -n 50
   ```

3. If the card is there but says that there is no save, the game may keep it in an unusual place. [Collect the save](add-a-game.md#send-your-saves) and add `--save-dir` with the right folder.

[Steam Deck](install-deck.md) · [Windows](install-pc.md) · [Report a problem](alpha-testers.md) · [README](../README.md)
