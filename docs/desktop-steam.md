# Desktop Steam

**English** · [Русский](desktop-steam.ru.md) · [Українська](desktop-steam.uk.md)

This feature is planned for v0.3.0. It adds Continue? to regular desktop Steam library game pages. The existing Big Picture game page is unchanged.

## What appears

- Under the native game logo: the resume location and the visible facts read from the local save. The accent follows the cover art, transparent logo margins are cropped, and a rescue treatment keeps dark logos legible. The latest achievement remains in Steam's own panel.
- In the play bar: HowLongToBeat Story and Completionist estimates, installed disk size, and the native Play action. Clicking the disk size opens the game folder. The Play action says **Continue** only when the save reader has a real resume location.
- In the library sidebar and the first shelf header: **All / C: / E:** drive filters. They include Steam games and supported non-Steam shortcuts and emulator games, grouped by the drive holding the game. The selected drive is remembered. The pills are hidden when only one drive is detected.

The desktop page appears only when Continue? has honest card data to show. Games without it keep Steam's native page.

![Desktop Steam game page with a resume location, card facts and play bar](img/desktop-sh2.jpg)

![Desktop Steam library with drive filters](img/desktop-drive-pills.png)

## Settings and defaults

Open **PC Settings → Backgrounds**:

| Setting | Default | Effect |
|---|---|---|
| Desktop Steam game page | On | Shows Continue? on regular desktop Steam game pages. |
| Desktop hero video | On | Allows the muted video behind the game logo when live backgrounds are enabled and the power and preset allow playback. |
| Library drive filter | On | Shows drive filter pills when more than one drive is detected. |
| Tidy game page | Off | Optional compact layout of the rest of the page (see below). |

The switches use their defaults when there is no saved preference. The global **Live backgrounds** switch also controls desktop video.

## Video and performance

The hero video is muted and pauses when the game page is hidden or scrolled away. The game uses still artwork when the **Light** preset is selected, the PC is on battery, live backgrounds are disabled, or **Desktop hero video** is off.

## Tidy game page (optional)

Off by default. When switched on, the page becomes two columns: activity on the left, a wider right column on the right. The right column starts with a full-width achievements card: progress, your latest unlock, earned and still-locked icons, and a count of hidden achievements; clicking it opens Steam's achievement list. Trading cards fit on one row and recordings and screenshots take less room. The controller card and an empty notes card are hidden; notes you have written stay visible.

The activity feed gets its own toolbar: **All events**, **Only mine** and **Friends**, plus a **News** button showing how many developer posts are hidden. When everything loaded is hidden, the feed says so and offers a button to bring it back. Community content collapses behind a bar at the bottom of the feed. Community, review and DLC buttons sit in the row of page links. Every choice is remembered.

Steam's own page elements are only hidden, never removed; switching the setting off brings the native layout back at once.

## Privacy

Save reading, resume facts, installed-drive discovery and drive filtering run locally. Saves are read-only; Continue? does not upload save contents, progress or library paths. If there is no cached HowLongToBeat estimate, the existing PC service can query Steam Store and HowLongToBeat using the game's Steam App ID and title, then cache the result locally. With **Tidy game page** on, achievement icons are fetched from Steam's own image servers through the PC service, the same pictures Steam itself shows.

## Troubleshooting

| Symptom | Check |
|---|---|
| Nothing appears on a game page | Make sure the PC service is running and **Desktop Steam game page** is on. Unsupported games and games without honest card data keep Steam's native page. |
| The video does not play | Check that **Desktop hero video** and **Live backgrounds** are on, the preset is not **Light**, and the PC is connected to power. A still image is expected in the other modes. |
| Drive pills are missing | The filter appears only when Steam detects more than one drive. Check **Library drive filter** in PC Settings → Backgrounds. |

## Turn the desktop features off

Turn off **Desktop Steam game page** to remove Continue? from game pages and hide the drive filter. Turn off **Desktop hero video** to keep the page with still artwork. Turn off **Library drive filter** to keep the game page without drive pills. Turning off **Live backgrounds** also keeps still artwork.
