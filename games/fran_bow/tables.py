"""Build plugin/py_modules/ddsaves/data/fran_bow.json from the user's own copy of Fran Bow.

    python games/fran_bow/tables.py "<Steam library>/steamapps/common/Fran Bow"

Four small tables are taken: which chapter a room belongs to, the chapter titles, the names of things that fit into
Fran's purse and which achievements a chapter has. Python standard library only; the game's files are read, never changed.
The pictures of the things come from pictures.py.

* `globalgamemanagers` lists every scene of the build (`Assets/Rooms/Ch2/Ant/anthouse.unity`, …).
* `resources.assets` holds the two Adventure Creator managers: the inventory (id, name, line number of its translation)
  and the speech manager (every translatable line with its six translations).
* `level<N>` and `sharedassets<N>.assets` hold what happens in scene N; one kind of action unlocks an achievement.
* `Managed/Assembly-CSharp.dll` lists the achievements with their English names, the only ones the game has.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "plugin/py_modules/ddsaves/data/fran_bow.json"
MAX_FILE = 256 * 1024 * 1024
# Translation columns of the speech manager. Players who choose English in the game get the sixth one ("English2").
COLUMNS = {"pt-br": 0, "de": 2, "ru": 3, "es": 4, "en": 5}
# chapter -> (line with its number, line with its title). Chapter 3 has a title but no separate number line; its number
# is written the way the game writes the other undivided ones.
CHAPTERS = {"1": (8761, 8762), "2a": (8763, 8764), "2b": (8765, 8766), "3": (None, 8767),
            "4a": (8768, 8769), "4b": (8770, 8771), "5": (8772, 8773)}
# Rooms lie in folders by chapter. The parts of a chapter and the scenes outside those folders follow the game's own
# scene changes: the title card of a chapter is shown in the cut scene that leads into it.
FOLDERS = (("Ch1/", "1"), ("Ch2/Ant/", "2a"), ("Ch2/", "2b"), ("Ch3/", "3"),
           ("Ch4/Ep1/", "4a"), ("Ch4/Ep2/", "4a"), ("Ch4/Ep3/", "4b"), ("Ch5/", "5"))
OTHER = {
    "cut_Remor": "1", "cut_Mid": "1", "Minigames/MazeGame": "1", "cut_Maze": "2a",
    "cut_twins": "2b", "Minigames/GlidingPuzzle": "2b", "Minigames/frogger_one": "2b", "Minigames/frogger_two": "2b",
    "Minigames/frogger_tre": "2b", "cut_Frog": "2b", "Ch3/Intro/waterfrogroom": "2b", "Ch3/Intro/pursebridge": "2b",
    "Ch3/Intro/remorbridge": "2b", "Ch3/Intro/hangbridge": "2b",
    "cut_fall": "3", "Minigames/RunBow": "3", "cut_Troll": "3", "cut_crash": "4b", "cut_finale": "5",
}
NO_CHAPTER = {"SplashScreen", "language", "Warnings", "mainmenu", "chselect", "cut_intro", "credits"}
UNUSED = "dont translate!!!"
# The achievements in the order of the list in Assembly-CSharp.dll, and in the order of the numbers used by the scenes.
KEYS = ("BURNER", "DRUGGER", "DOLL", "PLAYER", "RETURNER", "CHECKER", "BLUESCREEN", "ELECTRO", "CANDY", "MINI1", "MINI2",
        "MINI3", "GAME", "BALOOBOBI", "LOVE", "WUNNY", "MEMORIAL", "SECRET")
BY_NUMBER = ("DRUGGER", "MINI1", "CANDY", "BURNER", "DOLL", "BALOOBOBI", "MINI2", "PLAYER", "LOVE", "RETURNER", "MINI3",
             "BLUESCREEN", "CHECKER", "WUNNY", "MEMORIAL", "ELECTRO", "SECRET", "GAME")


class Fields:
    """Reads the values of one serialized Unity object in order; everything is aligned to four bytes."""

    def __init__(self, blob, at):
        self.blob, self.at = blob, at

    def _take(self, form, size):
        value = struct.unpack_from(form, self.blob, self.at)
        self.at += size
        return value

    def number(self):
        return self._take("<i", 4)[0]

    def real(self):
        return self._take("<f", 4)[0]

    def flag(self):
        value = self.number()
        if value & 0xFFFFFF00 or value & 0xFF > 1:
            raise ValueError("flag expected")
        return bool(value)

    def link(self):
        self._take("<iq", 12)

    def text(self):
        size = self._take("<I", 4)[0]
        if size > 200_000 or self.at + size > len(self.blob):
            raise ValueError("text expected")
        value = self.blob[self.at:self.at + size].decode("utf-8")
        self.at = (self.at + size + 3) & ~3
        return value

    def many(self, read):
        size = self.number()
        if not 0 <= size < 200_000:
            raise ValueError("list expected")
        return [read() for _ in range(size)]


def read_file(path):
    if path.is_symlink() or path.stat().st_size > MAX_FILE:
        raise ValueError("unexpected game file: " + path.name)
    return path.read_bytes()


def after_name(blob, name):
    """Where the fields of the one object with this name begin."""
    raw = name.encode()
    needle = struct.pack("<I", len(raw)) + raw
    at = blob.find(needle)
    if at < 0 or blob.find(needle, at + 1) >= 0:
        raise ValueError("object not found or not unique: " + name)
    return (at + len(needle) + 3) & ~3


def read_scenes(blob):
    first = b"Assets/Rooms/SplashScreen.unity"
    at = blob.find(first)
    if at < 8:
        raise ValueError("scene list not found")
    fields = Fields(blob, at - 8)
    prefix, suffix = "Assets/Rooms/", ".unity"
    scenes = [name[len(prefix):-len(suffix)] for name in fields.many(fields.text)
              if name.startswith(prefix) and name.endswith(suffix)]
    if len({name.rsplit("/", 1)[-1] for name in scenes}) != len(scenes):
        raise ValueError("scene names are no longer unique")
    return scenes


def _cursor(f):
    f.link(); f.flag(); f.number(); f.number(); f.number(); f.real(); f.real(); f.flag(); f.flag(); f.real(); f.real()
    f.many(f.real); f.flag(); f.flag(); f.text(); f.number(); f.number()


def _variable(f):
    f.text(); f.number(); f.number(); f.number(); f.real(); f.text(); f.many(f.text); f.real(); f.real(); f.real()
    f.number(); f.text(); f.flag(); f.flag(); f.flag(); f.number(); f.number(); f.flag(); f.many(f.number)


def _picture_and_cursor(f):
    f.link(); _cursor(f)


def _item(f):
    item = {"name": f.text(), "id": f.number(), "shown": f.text()}
    f.flag(); f.flag(); f.number(); f.many(lambda: _variable(f))
    f.flag(); f.number(); f.flag(); f.flag(); f.link(); f.link(); f.link(); f.link(); _cursor(f)
    item["line"] = f.number()
    f.number(); f.number(); f.flag(); f.number(); f.number(); f.flag(); f.text(); f.number(); f.text(); f.number()
    f.link(); f.link(); f.many(lambda: _picture_and_cursor(f)); f.many(f.link); f.many(f.number)
    f.link(); f.link(); f.flag()
    return item


def read_items(blob):
    fields = Fields(blob, after_name(blob, "Fran Bow_InventoryManager"))
    return fields.many(lambda: _item(fields))


def _line(f):
    f.flag()
    line = {"id": f.number()}
    f.text(); f.text()
    line["text"] = f.text()
    f.text(); kind = f.number()
    line["translations"] = f.many(f.text)
    f.link(); f.link(); f.many(f.link); f.many(f.link); f.number()
    if not 0 <= kind <= 20:
        raise ValueError("line expected")
    return line


def read_lines(blob):
    """The lines are one long list inside the speech manager: find the first place that reads as one to its end."""
    start = after_name(blob, "Fran Bow_SpeechManager")
    for at in range(start, min(start + 64 * 1024, len(blob) - 4), 4):
        if not 3000 <= struct.unpack_from("<i", blob, at)[0] < 200_000:
            continue
        fields = Fields(blob, at)
        try:
            lines = fields.many(lambda: _line(fields))
        except (ValueError, struct.error):
            continue
        return {line["id"]: line for line in lines}
    raise ValueError("speech lines not found")


def read_achievement_names(blob):
    """{key: English name}: name and description stand one after the other among the texts of the program."""
    at = blob.find("I burn you!".encode("utf-16-le")) - 1
    if at < 0:
        raise ValueError("list of achievements not found")
    texts = []
    while len(texts) < 2 * len(KEYS):
        size, head = (blob[at], 1) if blob[at] < 128 else ((blob[at] & 63) << 8 | blob[at + 1], 2)
        texts.append(blob[at + head:at + head + size - 1].decode("utf-16-le"))
        at += head + size
    if texts[-1] != "Find the picture behind the door":
        raise ValueError("list of achievements has changed")
    return dict(zip(KEYS, (text.strip() for text in texts[::2])))


def read_unlocks(blob):
    """The achievements a scene file unlocks: the last two fields of every such action are its number and a flag."""
    text, found, at = b"Triggers an achivement", set(), -1        # the description of the action, spelled like this
    needle = struct.pack("<I", len(text)) + text
    while (at := blob.find(needle, at + 1)) >= 0:
        f = Fields(blob, at)
        f.text(); f.flag(); f.flag(); f.text(); f.flag(); f.number(); f.flag(); f.flag()
        f.number(); f.number(); f.link(); f.link(); f.link()          # how the last run ended
        f.number(); f.number(); f.link(); f.link(); f.link()          # what follows
        enabled = f.flag()
        f.flag(); f.flag(); f.flag(); [f.real() for _ in range(5)]    # marks of the editor
        number = f.number()
        if f.number() != 1 or not 0 <= number < len(BY_NUMBER):
            raise ValueError("unlock expected")
        if enabled:
            found.add(BY_NUMBER[number])
    return found


def achievements(scenes, unlocks, names):
    """{chapter: [[Steam's name of the achievement, English name]]} in the order of the story."""
    out = {}
    for key in BY_NUMBER:
        chapters = {chapter_of(scenes[number]) for number, keys in unlocks.items() if key in keys}
        if len(chapters) != 1:
            raise ValueError("achievement without one chapter: " + key)
        out.setdefault(chapters.pop(), []).append(["ACH_" + key, names[key]])
    return dict(sorted(out.items()))


def chapter_of(scene):
    if scene in OTHER:
        return OTHER[scene]
    return next((chapter for folder, chapter in FOLDERS if scene.startswith(folder)), None)


def localized(original, translations):
    """What the game shows in each language: the translation, or the original where there is none."""
    if not translations:
        return {"en": original}
    names = {code: translations[column].strip().strip("«»").strip() for code, column in COLUMNS.items()}
    names["en"] = names["en"] or original
    return {code: names[code] for code in ("en", "ru", "de", "es", "pt-br") if names[code]}


def build(scenes, items, lines):
    def line(number):
        return localized(lines[number]["text"], lines[number]["translations"])

    def number(key, line_id):
        if line_id is None:
            return {code: text.replace("5", key) for code, text in number("5", CHAPTERS["5"][0]).items()}
        return {code: text.rstrip(":. ") for code, text in line(line_id).items()}

    chapters = {key: {"number": number(key, first), "title": line(title)} for key, (first, title) in CHAPTERS.items()}
    rooms = {}
    for scene in scenes:
        chapter = chapter_of(scene)
        if chapter is None and scene not in NO_CHAPTER:
            raise ValueError("scene without a known chapter: " + scene)
        if chapter:
            rooms[scene.rsplit("/", 1)[-1]] = chapter
    names = {}
    for item in items:
        if item["shown"] != UNUSED:   # left over from later plans, never given to the player
            translations = lines.get(item["line"], {}).get("translations")
            names[str(item["id"])] = localized(item["shown"] or item["name"], translations)
    return {"scenes": dict(sorted(rooms.items())), "chapters": chapters,
            "items": dict(sorted(names.items(), key=lambda row: int(row[0])))}


def write(data, output, game_dir):
    output = Path(os.path.abspath(output))
    if output.resolve().is_relative_to(Path(game_dir).resolve()):
        raise ValueError("output must be outside the game's folder")
    output.write_bytes((json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    folder = args.game_dir / "Fran Bow_Data"
    raw = {name: read_file(folder / name) for name in ("globalgamemanagers", "resources.assets")}
    data = build(read_scenes(raw["globalgamemanagers"]), read_items(raw["resources.assets"]),
                 read_lines(raw["resources.assets"]))
    scenes, unlocks = read_scenes(raw["globalgamemanagers"]), {}
    for number in range(len(scenes)):
        for name in (f"level{number}", f"sharedassets{number}.assets"):
            blob = read_file(folder / name)
            if keys := read_unlocks(blob):
                unlocks[number], raw[name] = keys, blob
    raw["Managed/Assembly-CSharp.dll"] = read_file(folder / "Managed/Assembly-CSharp.dll")
    data["achievements"] = achievements(scenes, unlocks, read_achievement_names(raw["Managed/Assembly-CSharp.dll"]))
    data["_source"] = {"files": [{"path": "Fran Bow_Data/" + name, "sha256": hashlib.sha256(blob).hexdigest()}
                                 for name, blob in raw.items()], "fallbacks": {"uk": "en", "zh-cn": "en"}}
    write(data, args.output, args.game_dir)
    print(f"{len(data['scenes'])} rooms, {len(data['chapters'])} chapters, {len(data['items'])} things")


if __name__ == "__main__":
    main()
