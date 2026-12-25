"""Crash Bandicoot N. Sane Trilogy (Steam 731490): the slots of the three games, SAVE_0.sav to SAVE_11.sav.

A slot is one file of the engine's own open format (IGB): the numbers of the load screen come first, then the objects the
game keeps. Every level has a CZoneInfoUserSession among them: how often it was finished, the three best times, the relic
and a mask of what was collected there. games/crash_bandicoot/tables.py takes the names of the levels, what lies in each
of them and the times of the relics from the files of the game.
"""
import math
import os
import re
import struct
from pathlib import Path

from ddsaves._card import Facts, empty, finish
from ddsaves._common import is_unsafe_path, labels, num, percent, proton_user, select, steam_userdata, table
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 731490
MAX_BYTES, MAX_DIR_ENTRIES, MAX_OBJECTS = 2 * 1024 * 1024, 256, 20000
VERSION, SUMMARY = 0xB400000C, 0x30
FOLDERS = ("Crash Bandicoot(TM) N. Sane Trilogy", "Game")
_SLOT = re.compile(r"(?:ALCHEMYXSAVE|SAVE|MACK)_([0-9]{1,2})\.sav", re.IGNORECASE)
_LEVEL = re.compile(r"/([lb][123]\d\d)_[^/]*")
_SPOILED = (struct.error, IndexError, KeyError, ValueError, OSError)
# EZoneCollectibleType of the game's scripts: the bit of a thing in the mask of a level
_THINGS = {1: "gem_clear", 2: "gem_blue", 3: "gem_green", 4: "gem_purple", 5: "gem_red", 6: "gem_yellow", 7: "gem_orange",
           8: "gem_clear_2", 9: "crystal", 10: "key"}
_COLORED = tuple(_THINGS[bit] for bit in range(2, 8))
_RELICS = ("relic", "relic_sapphire", "relic_gold", "relic_platinum")
_NONMONOTONIC = {
    "lives": "lost on every fall and won with Wumpa Fruit",
    "best_time": "belongs to the last level, and a better time is shorter",
    "relic_time": "belongs to the last level",
}


def _folders():
    own = os.environ.get("CONTINUE_CRASH_BANDICOOT_SAVE_DIR")
    roaming = [Path(folder) for folder in [os.environ.get("APPDATA")] if folder]
    if profile := os.environ.get("USERPROFILE"):
        roaming.append(Path(profile) / "AppData/Roaming")
    roaming += [user / "AppData/Roaming" for user in proton_user(APPID)]
    found = [Path(own)] if own else []
    found += [folder / name for folder in roaming for name in FOLDERS] + list(steam_userdata(APPID, "remote"))
    return [folder for folder in dict.fromkeys(found) if not is_unsafe_path(folder) and folder.is_dir()]


def _files(path_or_dir):
    if path_or_dir is not None:
        target = Path(path_or_dir)
        if is_unsafe_path(target):
            return []
        if target.is_file():
            return [target]
        folders = [target] if target.is_dir() else []
    else:
        folders = _folders()
    files = []
    for folder in folders:
        try:
            with os.scandir(folder) as entries:
                files += [Path(entry.path) for _, entry in zip(range(MAX_DIR_ENTRIES), entries) if _SLOT.fullmatch(entry.name)]
        except OSError:
            continue
    return files


def _text(raw, at=0):
    end = raw.find(b"\0", at)
    return raw[at:end if end >= 0 else None].decode("latin-1")


def _summary(data):
    """The table for the load screen {name: value} and the offset of what follows it."""
    tag, size = struct.unpack_from("<II", data, SUMMARY)
    if struct.unpack_from("<I", data, SUMMARY - 4)[0] != VERSION or tag != 3 or size % 12 or not 0 < size <= 1200:
        raise SaveFormatError("not a slot of this game")
    rows, at, blocks = SUMMARY + 8, SUMMARY + 8 + size, []
    for _ in range(2):                                              # the names, then the values
        length = struct.unpack_from("<I", data, at)[0]
        blocks.append(data[at + 4:at + 4 + length])
        at += 4 + length
    out = {}
    for row in range(rows, rows + size, 12):
        kind, name, value = struct.unpack_from("<III", data, row)
        if kind < 3:
            out[_text(blocks[0], name)] = (_text(blocks[1], value) if kind == 2
                                           else struct.unpack_from("<f" if kind else "<i", blocks[1], value)[0])
    return out, at


def _sessions(data, at):
    """Code of a level -> the numbers of its CZoneInfoUserSession. Everything is counted from the tables of the file."""
    def numbers(at, count):
        return struct.unpack_from(f"<{count}I", data, at)

    def blocks(at, count):
        """Offsets of `count` blocks that start with their kind and size."""
        for _ in range(count):
            kind, size = numbers(at, 2)
            yield kinds[kind], at + 8
            at += size

    entries_size, entry_count, kinds_size, kind_count, _, object_count, _, _, fields_size = numbers(0, 9)
    if max(entry_count, kind_count, object_count) > MAX_OBJECTS:
        raise SaveFormatError("too many objects")
    size, count = numbers(at, 2)
    texts, place = [], at + 8
    for _ in range(min(count, MAX_OBJECTS)):
        length = numbers(place, 1)[0]
        texts.append(_text(data[place + 4:place + 4 + length]))
        place += 4 + length
    at += size + fields_size
    kinds, place = [], at + 24 * kind_count
    for row in range(at, place, 24):
        length, _, _, fields = numbers(row, 4)
        kinds.append(_text(data[place:place + length]))
        place += length + 6 * fields
    at += kinds_size
    for _ in range(3):                                              # names from other files, names and list of the pools
        at += numbers(at, 1)[0]
    entries = [kind for kind, _ in blocks(at, entry_count)]
    at += entries_size
    size, count = numbers(at, 2)
    owners = struct.unpack_from(f"<{count}H", data, at + 8)
    order = [number for number, owner in enumerate(owners) if entries[owner] != "igMemoryDirEntry"]
    objects = dict(zip(order, blocks(at + size + 4, object_count)))
    out = {}
    for kind, body in objects.values():
        if kind == "CZoneInfoSave":
            path, number = numbers(body, 2)
            level, (target, row) = _LEVEL.search(texts[path]), objects[number]
            if level and target == "CZoneInfoUserSession":
                out[level[1]] = numbers(row, 14)
    return out


def _slot(path):
    """One slot, or None for a file that is not one. `at`: where the objects start."""
    name = _SLOT.fullmatch(path.name)
    if is_unsafe_path(path) or (name and int(name[1]) > 11):
        return None
    try:
        data = bounded_read_bytes(path, max_bytes=MAX_BYTES)
        summary, at = _summary(data)
        count = {key: summary[f"{key}_count"] for key in ("life", "gem", "crystal")}
        count.update({key: summary.get(f"{key}_count", 0) for key in ("key", "sapphire", "gold", "platinum")})
        done, last = summary["percent_complete"], summary.get("previous_level_name", "")
        if not (math.isfinite(done) and 0 <= done <= 200 and min(count.values()) >= 0 and isinstance(last, str)):
            return None
        part = int(last[5]) if re.match(r"crash[123]/", last) else int(name[1]) // 4 + 1 if name else 1
        started = done > 0 or bool(last) or any(value for key, value in count.items() if key != "life")
        return {"path": path, "data": data, "at": at, "part": str(part), "last": last, "done": done, "count": count,
                "rank": (started, path.stat().st_mtime, done, path.name.lower())}
    except _SPOILED:
        return None


def _clock(hundredths) -> str:
    """0:55.44, the way the stopwatch of the game counts, with the decimal mark of the language."""
    point = num(0.5)[1]
    return f"{hundredths // 6000}:{hundredths // 100 % 60:02d}{point}{hundredths % 100:02d}"


def _levels(slot, known):
    """What the slot keeps about every level and boss of its game: finished, what was found there, relic, best time."""
    out = {}
    for code, row in _sessions(slot["data"], slot["at"]).items():
        if code[1] == slot["part"] and code in known:
            out[code] = {"done": 0 < row[3] < 1 << 31, "relic": row[11] if row[11] < 4 else 0,
                         "found": [thing for bit, thing in _THINGS.items() if row[13] >> bit & 1],
                         "best": min((time for time in row[5:8] if 0 < time < 1 << 31), default=0)}
    return out


def _hint(level, here, colored, all_colored):
    """The hint of the loading screen, as long as the gem or the crystal it speaks about is still missing."""
    goal = level.get("goal")
    missing = set(all_colored) - set(colored) if goal == "colored" else goal and goal not in (*colored, *here["found"])
    return select(level["hint"]) if missing else None


def _card(slot, others):
    names, count = table("crash_bandicoot"), slot["count"]
    word, part, facts = names["words"], slot["part"], Facts()
    known = {code: level for code, level in names["levels"].items() if code[1] == part}
    total = names["totals"][part]
    game = select(names["parts"][part])
    code = (_LEVEL.search(slot["last"]) or ("", ""))[1]
    level = known.get(code, {})
    kinds = {f"relics_{kind}": count[kind] for kind in ("sapphire", "gold", "platinum")}
    progress = {"part": int(part), "completion": slot["done"], "lives": count["life"], "gems": count["gem"],
                "relics": sum(kinds.values()), **kinds}
    if total["crystals"]:
        progress["crystals"] = count["crystal"]
    if total["keys"]:
        progress["keys"] = count["key"]
    objective, sessions = None, {}
    try:
        sessions = _levels(slot, known)
    except _SPOILED:
        pass                                                        # the numbers of the load screen are still good
    facts.sfact("completion", "percent", None, percent(slot["done"]))
    if sessions:
        timed = [key for key in known if "relics" in known[key]]
        bosses = [key for key in known if key[0] == "b"]
        all_colored = [gem for gem in _COLORED if any(gem in known[key]["holds"] for key in timed)]
        nothing = {"done": False, "found": [], "relic": 0, "best": 0}
        found = {gem for key in timed for gem in sessions.get(key, nothing)["found"]}
        colored = [gem for gem in all_colored if gem in found]
        ahead = next((key for key in bosses if not sessions.get(key, nothing)["done"]), None)
        here = sessions.get(code, nothing)
        progress.update(stages=sum(sessions.get(key, nothing)["done"] for key in timed),
                        bosses=sum(sessions.get(key, nothing)["done"] for key in bosses), colored_gems=colored,
                        level_found=[thing for thing in level.get("holds", []) if thing in here["found"]]
                        + [_RELICS[here["relic"]]] * bool(here["relic"]))
        objective = _hint(level, here, colored, all_colored)
        if ahead:
            progress["boss_ahead"] = int(ahead[2:])
            facts.sfact("boss_ahead", "skull", select(word["boss_ahead"]), select(known[ahead]["name"]))
    facts.sfact("lives", "heart", None, num(count["life"]))
    if sessions and "relics" in level:
        if here["best"]:
            progress["best_time"] = here["best"]
            facts.sfact("best_time", "clock", select(word["best_time"]), _clock(here["best"]))
            if here["relic"] < 3:
                following = _RELICS[here["relic"] + 1]
                progress["relic_time"] = level["relics"][here["relic"]]
                facts.sfact("relic_time", "trophy", select(word[following]), _clock(progress["relic_time"]), picture=following)
        relic = _RELICS[here["relic"]]
        cells = [(thing, select(word[thing]), int(thing in here["found"]), 1) for thing in level["holds"]]
        facts.counters("on_level", select(word["on_level"]), [*cells, (relic, select(word[relic]), int(here["relic"] > 0), 1)],
                       source="level_found", numbers=False)
    own = {key: select(labels()["labels"][key]) for key in ("collected", "crystals", "gems", "relics")}
    rows = [("stages", select(word["stages"]), total["levels"]), ("crystals", own["crystals"], total["crystals"]),
            ("gems", own["gems"], total["gems"]), ("relics", own["relics"], total["levels"]),
            *((kind, select(word[kind]), None) for kind in kinds),
            ("keys", select(word["keys"]), total["keys"]), ("bosses", select(word["bosses"]), total["bosses"])]
    facts.counters("collected", own["collected"], [(key, name, progress[key], most) for key, name, most in rows if progress.get(key)])
    if progress.get("colored_gems"):
        facts.counters("colored_gems", select(word["colored"]),
                       [(gem, select(word[gem]), int(gem in colored), 1) for gem in all_colored], source="colored_gems", numbers=False)
    if others:
        progress.update({f"part_{other['part']}": other["done"] for other in others})
        facts.counters("trilogy", select(word["trilogy"]), [(f"part_{other['part']}", select(names["parts"][other["part"]]),
                                                             percent(other["done"])) for other in others])
    proven = ["chapter", *progress]
    if level:
        proven.insert(0, "place")
    if objective:
        proven.append("objective")
    progress.update({f"{key}_total": value for key, value in total.items() if value})
    return finish({
        "place": select(level["name"]) if level else None, "chapter": game, "objective": objective, "progress": progress,
        "facts": facts.items, "proven": proven, "fact_sources": facts.sources, "nonmonotonic": _NONMONOTONIC,
    }, slot["path"], extra=("lives", "colored_gems", "trilogy"))


def read(path_or_dir=None) -> dict:
    slots = [slot for path in _files(path_or_dir) if (slot := _slot(path))]
    if not slots:
        return empty("no save of Crash Bandicoot N. Sane Trilogy found")
    newest = max(slots, key=lambda slot: slot["rank"])
    others = {}
    for slot in sorted(slots, key=lambda slot: slot["rank"]):       # the newest started slot of each of the other two games
        if slot["rank"][0] and slot["part"] != newest["part"]:
            others[slot["part"]] = slot
    return _card(newest, [others[part] for part in sorted(others)])
