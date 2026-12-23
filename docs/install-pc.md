# Install on Windows

**English** · [Українська](install-pc.uk.md) · [Русский](install-pc.ru.md)

For Windows 10 and 11. Continue? shows up in Big Picture and in the ordinary Steam window. Administrator rights are not needed.

I use it on Windows 11 x64. I have not been able to try Windows 10, ARM64 or a PC without Python yet, so please [tell me](alpha-testers.md) if something goes wrong there.

## Install

1. Download `continue-pc-0.3.0.zip` from the [latest release](https://github.com/Alexsander720/continue/releases/latest) and unpack all of it into an ordinary folder.
2. Close your games and double-click `Continue\setup.cmd`. Windows may warn you about an unknown publisher: these are plain scripts without a paid signature. You can read every one of them, and you can [check the file](#check-the-file) first.
3. Setup asks whether it may switch on Steam's local debugging port. Without it Continue? cannot add anything to Steam's pages. [What that means](#the-debugging-port).
4. Setup offers to restart Steam. Say yes when your games are closed, or restart Steam yourself later.
5. Open the page of a game, in Big Picture or in the ordinary window.

If the PC has no Python 3.10 or newer, setup downloads the small official package from python.org, checks it and keeps it in Continue?'s own folder. Other programs do not see it.

Running setup again repairs the installation. Your settings stay.

## Settings

- **Big Picture:** **Continue?** in Steam's main menu, or **…** on a game page. [What is where](pc-first-start.md).
- **Ordinary Steam window:** the small button on the game's banner, then **All settings**. [More about this page](desktop-steam.md).

## The debugging port

Steam draws its pages in a built-in browser. Continue? adds its card through the local debugging port of that browser. Decky Loader uses the same port on the Steam Deck.

- Setup puts an empty file named `.cef-enable-remote-debugging` into the Steam folder. From its next start Steam listens on `127.0.0.1:8080`.
- Other computers cannot reach this address.
- **Any program on this PC can**, and through it a program can control the Steam window. This is the price of the PC version. If you do not want that, do not install it.
- When you remove Continue?, the file goes too, unless it was there before.

## What it puts on your PC

| What | Where |
|---|---|
| The program | `%LOCALAPPDATA%\Continue\app` |
| Settings, backgrounds, music and the log | `settings.json`, `data` and `logs\bp.log` in `%LOCALAPPDATA%\Continue` |
| Python, only if the PC has none | `%LOCALAPPDATA%\Continue\python` |
| A scheduled task, `ContinueBigPicture` | starts Continue? when you sign in to Windows and checks every 10 minutes that it runs |
| A local address for pictures and video | `127.0.0.1:8793`, only for this PC |

Videos from YouTube, theme music and the tools for them (yt-dlp, Node and FFmpeg) are downloaded only after you allow it. The tools come from their release pages and are compared with known checksums. The rights to the videos and the music belong to their owners.

## Updates

Once a day Continue? looks on GitHub for a new version. Nothing is installed until you press **Install update**. Continue? then downloads and checks the new version, says that it is preparing the update, and restarts. Steam's pages reconnect by themselves and show the new version number. If the new version does not start, the old one comes back.

## Remove

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Continue\app\pc\uninstall.ps1"
```

It asks whether to delete your settings and downloads as well. Restart Steam afterwards. Your games and saves are not touched.

## If something does not work

| What happens | What to do |
|---|---|
| Setup says that Steam was not found | Start Steam once in this Windows account, then run setup again |
| Steam looks the same as before | Choose **Steam → Exit**, start Steam again and open the page of a game |
| Still nothing | Run the check below. It says what is wrong, for example that another program has taken port 8080 or 8793 |
| The card has no place and no facts | The game is not in the [list](supported-games.md) yet, or it has no save on this PC |
| No video or no music | Allow it once in **Backgrounds** or in **Music** |
| Python cannot be downloaded | An antivirus or a network filter stopped it. Try another network; do not switch your protection off |
| Setup or removal says that `ContinueBigPicture` belongs to another installation | Open Task Scheduler, look at the path in this task and delete it only if you know what it is |

The check changes nothing and shows whether Continue? is running and what it is waiting for:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Continue\app\pc\status.ps1"
```

If setup itself fails, run `pc\diagnose.ps1` from the unpacked folder. It prints a report without names, folders and Steam IDs; add it to [your message](alpha-testers.md).

## Check the file

The release also has `continue-pc-0.3.0.zip.sha256`. Put it next to the ZIP and run this in the same folder. `True` means that the file is complete and unchanged.

```powershell
(Get-FileHash .\continue-pc-0.3.0.zip).Hash -eq ((Get-Content .\continue-pc-0.3.0.zip.sha256) -split '\s+')[0]
```

You can also build the same ZIP from the source code: `python tools/build_pc_zip.py`.

[Steam Deck](install-deck.md) · [Desktop Mode on Linux](install-linux.md) · [Report a problem](alpha-testers.md) · [README](../README.md)
