# Background scene packs

[English](scene-packs.md) · [Українська](scene-packs.uk.md) · [Русский](scene-packs.ru.md)

A scene pack replaces the trailer or still image behind one game with a local looping video. A pack can hold several scenes, for example day, sunset and night, and switch between them by the clock of your device.

Continue? ships no packs and never downloads them. Only import packs you made yourself or have the right to use.

## Install and choose

1. Put `continue-scene-<appid>-<name>-<version>.zip` in Downloads or on the Desktop.
2. Open the game's page, then the background section: Quick Access on Steam Deck, **Settings → Backgrounds** in Windows Big Picture.
3. Press **Import background pack (ZIP)**. A large pack needs a minute; the page stays usable.

Then choose a scene:

- **Steam Deck:** the background list in Quick Access.
- **Big Picture:** the picture button beside Play, or F8 for the next scene.
- **Desktop Steam:** the banner button, then **Live background**. The vertical position is remembered for each scene.

"By time of day" follows local time. The usual rules for live backgrounds still apply: power, preset, a running game and SFW mode can all leave the still image. **Remove pack** deletes the installed copy and leaves your ZIP alone.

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

- `wide` is used on ultrawide screens and on the desktop banner, `tv` on 16:9 and 16:10 screens. One of them is enough.
- `focus_y` is the vertical point, from 0 to 100, that stays visible when the video is cropped.
- `from` is optional. Set it for every scene or for none; without it the pack has no "by time of day" choice.
- Use silent H.264 MP4 or WebM whose last frame meets the first. Up to 12 scenes, 2 GB per file, 6 GB per pack.

Build the ZIP from a source checkout:

```
python tools/make_scene_pack.py <folder> --out <output folder>
```

An import accepts only the manifest and the files it names, checks that they are really videos, and keeps the previous version of the pack until the new one is complete.
