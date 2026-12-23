# Background scene packs

[English](scene-packs.md) · [Українська](scene-packs.uk.md) · [Русский](scene-packs.ru.md)

A scene pack replaces the trailer or the picture behind one game with a looping video from your own disk. A pack can hold several scenes, for example day, sunset and night, and change them by the clock.

Continue? comes with no packs and never downloads them. Only import packs you made yourself or have the right to use.

## Install and choose

1. Put `continue-scene-<appid>-<name>-<version>.zip` in Downloads or on the Desktop.
2. Open the page of the game, then its backgrounds: on the Steam Deck the Continue? panel in Quick Access, on the PC **Settings → Backgrounds**.
3. Press **Import background pack (ZIP)**. A large pack takes about a minute to copy; you can go on using Steam meanwhile.

Then choose a scene:

- **Steam Deck:** the list of backgrounds in the same panel.
- **Big Picture on the PC:** the button with the picture beside Play, or F8 for the next scene.
- **Ordinary Steam window:** the small button on the banner of the game, then **Live background**. The vertical position is remembered for each scene.

With "by time of day" the scene follows the clock of your device. If you see a still picture instead of the video, live backgrounds are switched off, the device runs on battery, a game is running, or this game is on your list of games for adults. **Remove pack** deletes the installed copy; your ZIP stays where it is.

## Make a pack

Put the videos and `scene.json` in one folder:

```json
{
  "schema": 1,
  "appid": 2651280,
  "id": "new-york",
  "version": "1",
  "name": {"en": "New York", "ru": "Нью-Йорк"},
  "scenes": [
    {"id": "day", "name": {"en": "Day"}, "files": {"wide": "day-wide.mp4", "tv": "day-tv.mp4"}, "focus_y": 32, "from": "07:00"},
    {"id": "night", "name": {"en": "Night"}, "files": {"wide": "night-wide.mp4", "tv": "night-tv.mp4"}, "focus_y": 68, "from": "20:00"}
  ]
}
```

- `wide` is for ultrawide screens and the banner in the ordinary Steam window, `tv` for 16:9 and 16:10 screens. One of them is enough.
- `focus_y` is the height, from 0 (top) to 100 (bottom), that stays in view when the video is cropped.
- `from` is the time a scene starts. Set it for every scene or for none; without it the pack has no "by time of day".
- The videos are H.264 MP4 or WebM without sound, and the last frame should flow into the first. Up to 12 scenes, 2 GB per file, 6 GB per pack.

Build the ZIP with the tool from the source code:

```
python tools/make_scene_pack.py <folder> --out <output folder>
```

Continue? takes from the ZIP only `scene.json` and the files it names, checks that they really are videos, and keeps the previous version of the pack until the new one is complete.
