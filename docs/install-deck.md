# Install on Steam Deck

**English** · [Українська](install-deck.uk.md) · [Русский](install-deck.ru.md)

You need [Decky Loader](https://decky.xyz). The tested and recommended combination is SteamOS 3.9.8 with Decky Loader 4.0.0. Other SteamOS/Decky combinations have not been verified for this release.

## Install

1. Download `continue-deck-0.3.0.zip` from the [latest release](https://github.com/Alexsander720/continue/releases/latest). Do not unpack it.
2. In Gaming Mode press `…`, open Decky and its settings (the gear) and turn on **General → Developer mode**. The **Developer** section appears only after that.
3. Open **Developer → Install Plugin from ZIP File → Browse**, choose the file and confirm.
4. Open the page of a game.

Decky lists the plugin as **Continue**, because a name there cannot have a question mark.

Decky can also take a link instead of a file: **Developer → Install Plugin from URL**. Copy the address of the ZIP file itself, not of the release page.

### With one command

Open Konsole in Desktop Mode and run:

```bash
curl -fL https://raw.githubusercontent.com/Alexsander720/continue/main/deck/install_deck.sh -o install_deck.sh && bash install_deck.sh --version 0.3.0
```

The command pins the ZIP to version 0.3.0; without `--version` the script uses the latest release. It compares its SHA-256 and puts the plugin into Decky's folder. If that folder belongs to the system, the script says so; run it once more with `sudo bash install_deck.sh --version 0.3.0`. It also understands `status`, `update` and `uninstall`.

## Settings

Press `…` and open **Continue** in Decky. When the page of a game is open, **Customize card fields** at the top changes the card of that very game. **How much to show** offers **Brief**, **Essentials** or **Everything**, once for all games and once for this one. Below it every line has a switch and two arrows, and you can add lines of your own.

| Setting | What it does |
|---|---|
| **Battery use** | **Light** is chosen at first: video on game pages only while charging, none on Home. **Balanced** adds Home while charging. **Maximum** plays 1080p video everywhere, on battery too |
| **Live-background source** | Trailers from Steam. YouTube and your own Steam recordings work after you allow them in the same section |
| **Video cache limit** | 1, 2, 4 or 8 GB. When the space runs out, the oldest backgrounds are removed |
| **Continue? library tabs** | **Installed** on this Deck and **From PC** on your other computers. Off at first, and always off next to TabMaster |
| **Brightness bar** | Shows the level when you change the brightness, in games too |
| **Games added by the community** | Cards for [more games](community-readers.md), described by other players. Off at first |
| **No card or video in adult games** | Hides the card, the video and the music in games that Steam marks as adult. Off at first |

The language is the one you chose in Steam: English, Ukrainian, Russian, German, Spanish, Brazilian Portuguese or Simplified Chinese.

## Music

Choose **Music → Enable automatic music**. The first time Continue? downloads the tools it needs, about 180 MB, into its own folder; SteamOS stays as it is. With 30% of battery or less, connect the charger first. After that it finds a theme on YouTube for every game you open, and you do not need an account there.

The music can play on Home, on game pages or in both places. For one game you can choose another theme or none. While a game is running, nothing plays and nothing is downloaded.

## Updates

Once a day Continue? looks on GitHub for a new version and shows a button at the top of its panel. Decky installs it and checks the file. If Decky's window does not close or its list still shows the old version, close the window and restart Steam once.

## Remove

Open Decky's settings, then **Plugins**, press the three dots beside **Continue** and choose **Uninstall**. Your games and saves are not touched. The settings and the backgrounds stay in `~/homebrew/data/Continue`; delete this folder if you do not need them.

## If something does not work

| What happens | What to do |
|---|---|
| Decky has no **Developer** section | Turn on **General → Developer mode** in its settings |
| Decky does not accept the file | Download it again and do not unpack or rename it. A link must start with `https://` and end with `.zip` |
| Installed, but the pages look the same | Restart Steam once: **Steam → Power → Restart Steam** |
| The card has no place and no facts | The game is not in the [list](supported-games.md) yet, or it has no save on this Deck. Play until it saves, then open its page again |
| A still picture instead of a video | That is how **Light** works on battery. Choose another **Battery use**, or connect the charger |
| Music does not start | Press **Try again** in **Music**, or update the downloader there |
| Something is missing or wrong | Choose **Collect a developer report** at the bottom of the panel and [send it to me](alpha-testers.md) |

[Install on Windows](install-pc.md) · [Supported games](supported-games.md) · [Report a problem](alpha-testers.md) · [README](../README.md)
