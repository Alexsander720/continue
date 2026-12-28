"""Ghost of Tsushima DIRECTOR'S CUT: where Jin stands, the tale that is tracked and what is done on the two islands.

A slot is a plain picture of what the game keeps in memory. These parts of it are read:
  the world Jin is in and the point where he stands; behind it the tale that is tracked and the technique points;
  the bag with Supplies and Flowers;
  the state of every step of the story tree. A step is named by its path: numbers that lead to a list of names, and a name
  is a number too, see _number().
The words, the steps behind every counter, the objectives and the zones of the map: games/ghost_of_tsushima/tables.py.
"""
import math
import os
import re
import struct
from pathlib import Path

from ddsaves._common import (
    documents_dirs, empty, finish, is_unsafe_path, num, proton_user, ranked_saves, read_candidates,
    save_candidates, select, table,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 2215430
MAX_BYTES = 4 * 1024 * 1024
MAX_FILES = 4096
MAX_NAMES = 1 << 16
FOLDER = "Ghost of Tsushima DIRECTOR'S CUT"
SLOT = re.compile(r"(?:auto|manual_\d{4}|backup_\d{2}|quick_\d{2}|ngp_\w+)\.sav", re.I)
WORLD = re.compile(rb"(?s)\x03\0{3}(tsu|iki).(.{12})")      # the length of the name, the name, the point
NUMBERS = re.compile(rb"(?s).\0{3}\x02\0{3}Xp")             # how many numbers there are, then a name before each of them
NEAR = 2048                                                 # the numbers follow the point at once
FIRST_NAME = "t_root_single_player"
FIRST_STEP = re.compile(rb"(?s)(?=(..)\0\0[\0-\x02\xff].{4}[\0-\x03]\x01\0\0)")
STEP = struct.Struct("<BIBB")
RUNNING, DONE = 1, 2
GROUPS = {"story": ("journey", "tales", "mythic"),
          "activities": ("inari", "springs", "haiku", "bamboo", "shinto", "lighthouses", "pillars", "duels", "occupied"),
          "collections": ("banners", "artifacts", "records", "crickets"),
          "iki": ("iki_journey", "iki_tales", "iki_occupied", "iki_memories", "iki_sanctuaries", "iki_archery", "iki_records",
                  "iki_banners")}


def _folders():
    for documents in (*documents_dirs(), *(user / "Documents" for user in proton_user(APPID))):
        folder = documents / FOLDER
        if not is_unsafe_path(folder) and folder.is_dir():
            yield from folder.iterdir()                                     # one folder for every player


def _candidates(path_or_dir=None):
    folders = _folders()
    if path_or_dir is not None:
        path = Path(os.path.abspath(path_or_dir))
        if ".." in Path(path_or_dir).parts or is_unsafe_path(path):
            return None
        if path.is_file():
            return path if SLOT.fullmatch(path.name) else None
        folders = (path,)
    found = []
    for folder in folders:
        if is_unsafe_path(folder) or not folder.is_dir():
            continue
        for count, item in enumerate(folder.iterdir()):
            if count > MAX_FILES:
                raise SaveFormatError("too many files")
            if SLOT.fullmatch(item.name) and not is_unsafe_path(item) and item.is_file():
                found.append(item)
    return ranked_saves(found)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _number(name):
    """The number the game keeps instead of a name; capitals do not count."""
    value = 0
    for byte in name.lower().encode("ascii"):
        value = (value * 101 + byte) & 0xFFFFFFFFFFFFFFFF
    return value


class _Story:
    """The states of all steps. The list ends where the list of names begins, and nothing says where it starts."""

    def __init__(self, raw):
        names_at = raw.find(struct.pack("<Q", _number(FIRST_NAME)))
        end = names_at - 4
        count = struct.unpack_from("<I", raw, end)[0] if end > 0 else 0
        if not 0 < count <= MAX_NAMES:
            raise SaveFormatError("no list of names")
        self._places = {name: place for place, name in enumerate(struct.unpack_from(f"<{count}Q", raw, names_at))}
        rows = next(filter(None, (self._list(raw, hit.start(), end) for hit in FIRST_STEP.finditer(raw, 0, end))), None)
        if not rows:
            raise SaveFormatError("no list of steps")
        self._states, self._tales = {}, {}
        for path, state, value in rows:
            self._states[path] = state, value
            self._tales.setdefault(path[:-2], []).append((path[-2:], state))

    @staticmethod
    def _list(raw, at, end):
        rows, count = [], struct.unpack_from("<I", raw, at)[0]
        at += 4
        for _ in range(count):
            if at + STEP.size > end:
                return None
            state, value, flag, size = STEP.unpack_from(raw, at)
            at += STEP.size
            if state > DONE and state != 255 or flag > 3 or not 0 < size <= 8:
                return None
            rows.append((raw[at:at + 2 * size], state, value))
            at += 2 * size
        return rows if at == end else None

    def path(self, name):
        """What stands in the list for "a tale/its step", None for a name this version of the game does not have."""
        places = [self._places.get(_number(part)) for part in name.split("/")]
        return None if None in places else struct.pack(f"<{len(places)}H", *places)

    def state(self, name):
        return self._states.get(self.path(name), (0, 0))

    def done(self, name, mark=0):
        state, value = self.state(name)
        return bool(value & mark) if mark else state == DONE

    def steps(self, tale):
        """[(what stands for the name of the step, state)] of one tale."""
        return self._tales.get(self.path(tale), [])

    def over(self, tale):
        """The game leaves the steps of the ways not taken alone: a tale is over when something in it is done and nothing runs."""
        states = {state for _, state in self.steps(tale)}
        return DONE in states and RUNNING not in states


def _hero(raw):
    """The world Jin is in, the point in metres, the number of the tracked tale and where his numbers begin.

    The first world with numbers behind it is the one he is in: the save keeps the other island further on.
    """
    for hit in WORLD.finditer(raw):
        numbers = NUMBERS.search(raw, hit.end(), hit.end() + NEAR)
        point = struct.unpack("<3f", hit[2])
        if numbers and all(math.isfinite(value) and abs(value) < 1e7 for value in point):
            tracked = struct.unpack_from("<Q", raw, numbers.start() - 0x18)[0]
            return hit[1].decode("ascii"), (point[0] / 100, point[1] / 100), tracked, numbers.start()
    return None, None, None, 0                                              # the night of the landing, before the map opens


def _technique_points(raw, at):
    """How many are left to spend. Before each three numbers stands their name."""
    count, at = raw[at] if at else 0, at + 4
    for _ in range(count):
        size = struct.unpack_from("<I", raw, at)[0]
        name, at = raw[at + 4:at + 4 + size], at + 4 + size
        if name == b"Talent":
            return struct.unpack_from("<3I", raw, at)[2]
        at += 12
    return 0


def _bag(raw, name, start):
    key = struct.pack("<I", len(name)) + name.encode("ascii")
    at = raw.find(key, start)
    if at < 0:
        raise SaveFormatError("no such thing in the bag")
    kept, amount = struct.unpack_from("<2I", raw, at + len(key))
    if kept > 3 or amount > 10_000_000:
        raise SaveFormatError("not an amount")
    return amount if kept else 0


def _inside(ring, x, y):
    odd, points = False, list(zip(ring[::2], ring[1::2]))
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            odd = not odd
    return odd


def _place(names, world, point):
    """The region and the smallest zone around the point, its county when it stands in none."""
    if not world:
        return None
    zone = next((names["names"][name] for name, *rings in names["places"][world] if any(_inside(ring, *point) for ring in rings)),
                None)
    for county, region, *rings in names["counties"][world]:
        if any(_inside(ring, *point) for ring in rings):
            return f"{select(region)} - {select(zone or county)}"
    return select(zone)


def _now(names, story, tracked):
    """The tracked tale with the step that waits for the player, or else the act of the story."""
    for tale, (title, objectives) in names["tales"].items():
        if _number(tale) == tracked:
            lines = {story.path(step): line for step, line in objectives.items()}
            line = next((lines[step] for step, state in story.steps(tale) if state == RUNNING and step in lines), None)
            return select(title), None if line is None else select(names["lines"][line])
    begun = [title for step, title in names["acts"] if story.done(step)]
    return select(begun[-1] if begun else names["word"]["prologue"]), None


def _done(names, story):
    """{counter: (done, all there are)}. Where a tale has two ends, either of them counts."""
    rows = {"journey": names["journey"]["tsu"], "iki_journey": names["journey"]["iki"]}
    found = {key: (sum(map(story.over, tales)), len(tales)) for key, tales in rows.items()}
    for key, counter in names["counters"].items():
        steps = [[step] if isinstance(step, str) else step for step in counter["steps"]]
        found[key] = sum(any(story.done(step, counter.get("mark", 0)) for step in row) for row in steps), len(steps)
    return found


def _card(raw, path):
    names, F, story = table("ghost_of_tsushima"), Facts(), _Story(raw)
    word, (world, point, tracked, start) = names["word"], _hero(raw)
    place, (chapter, objective), done = _place(names, world, point), _now(names, story, tracked), _done(names, story)
    stances = [(key, select(name), int(story.done(step)), 1) for key, (step, name) in names["stances"].items()]
    katana = names["katana"] if story.state(names["katana"][-1])[0] in (RUNNING, DONE) else names["katana"][:-1]
    progress = {"legend": sum(map(story.done, names["legends"]["steps"])), "stances": sum(row[2] for row in stances),
                "sakai_katana": sum(map(story.done, katana)), "technique_points": _technique_points(raw, start),
                "supplies": _bag(raw, "Supplies", start), "flowers": _bag(raw, "Flowers", start)}

    F.sfact("legend", "badge", select(word["legend"]), select(names["legends"]["names"][progress["legend"]]))
    F.counters("stances", select(word["stances"]), stances, source="stances", numbers=False)
    if progress["sakai_katana"]:
        F.sfact("sakai_katana", "sword", select(word["katana"]), f"{progress['sakai_katana']}/{len(katana)}")
    titles = {key: select(counter["name"]) for key, counter in names["counters"].items()}
    titles["journey"] = titles["iki_journey"] = select(names["journey"]["name"])
    for group, keys in GROUPS.items():
        if group != "iki" or world == "iki" or story.over(names["journey"]["iki"][0]):      # a record of Iki lies on Tsushima
            F.counters(group, select(word[group]), [(key, titles[key], *done[key]) for key in keys if done[key][0]])
    for key, icon in (("technique_points", "bolt"), ("supplies", "bag"), ("flowers", "leaf")):
        F.sfact(key, icon, select(word[key]), num(progress[key]))
    progress.update({key: count for key, (count, _) in done.items()})
    proven = [*progress, *(key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value)]
    progress.update({key + "_total": total for key, (_, total) in done.items()})
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": place, "chapter": chapter, "objective": objective, "progress": progress, "facts": F.items,
                   "proven": proven, "unproven": [], "fact_sources": F.sources,
                   "nonmonotonic": {"technique_points": "points are spent on techniques", "supplies": "spent on gear",
                                    "flowers": "spent on new colours"}}, path,
                  extra=("stances", "supplies", "flowers", "activities", "collections", "iki"))


def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("ghost_of_tsushima: save not found")
        raw = bounded_read_bytes(path, max_bytes=MAX_BYTES)
        if len(raw) < 8 or struct.unpack_from("<I", raw, 4)[0] != len(raw):
            raise SaveFormatError("not a whole slot")
        return _card(raw, path)
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, struct.error, SaveFormatError):
        return empty("ghost_of_tsushima: the save could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
