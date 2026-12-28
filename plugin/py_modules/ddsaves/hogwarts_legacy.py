"""Hogwarts Legacy (990080): the place, the tracked quest with its task, and what the map and the Field Guide still hide.

Source: HL-<n>-<m>.sav, a GVAS file with an SQLite database inside. Most saves pack it with Oodle: that needs the `ooz`
package, which only a PC can have, and without it there is no card. The place comes from SaveGameList.sav next to the save.
In the database FocusMission is the quest on the screen, the row "Main" of that quest names its current step, and every
point of the map has a state: 11 when it is done. The names, the task of every step and the things of the Collections come
from the game: tools/hogwarts_tables.py.
"""
import os
from pathlib import Path
import re
import sqlite3
import struct

from ddsaves._card import Facts, empty, finish
from ddsaves._common import is_unsafe_path, labels, newest, num, proton_user, read_bytes, select, table

APPID = 990080
SQLITE = b"SQLite format 3\x00"
DONE = 11                                       # EMapLocationState of a finished point of the map
TOP_LEVEL = 40
ON_MAP = {"merlin_trials": "SphinxPuzzle_", "ancient_magic": "AMagic_", "platforms": "FlyingBroom_Platform_",
          "balloons": "FlyingBroom_Balloon_", "astronomy": "KO_Astronomy_"}
IN_BAG = {"gold": ("Knuts", "ResourceInventory"), "healing_potions": ("WoundCleaning", "HealthPotionStorage")}
_SPENT = {"gold": "money is spent", "healing_potions": "potions are drunk"}
EXTRA = ("collections", *IN_BAG)


def default_files():
    roots = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
    roots += [user / "AppData/Local" for user in proton_user(APPID)]
    return [path for root in roots for name in ("Hogwarts Legacy", "Phoenix")
            for path in (root / name / "Saved/SaveGames").rglob("HL-*-*.sav")]


def find(path_or_dir=None):
    if path_or_dir is None:
        return newest(default_files())
    path = Path(path_or_dir)
    if is_unsafe_path(path):
        return None
    return path if path.is_file() else newest(path.rglob("HL-*-*.sav")) if path.is_dir() else None


def _property(entry, name, kind):
    """The bytes of a property inside one row of SaveGameList.sav, after its size."""
    at = entry.find(name + b"\0")
    after = at + len(name) + 1
    start = entry.find(kind + b"\0", after)
    return None if at < 0 or start < 0 or start - after > 16 else entry[start + len(kind) + 10:]


def _text(entry, name):
    data = _property(entry, name, b"StrProperty")
    if data is None or len(data) < 4:
        return None
    length = struct.unpack_from("<i", data)[0]
    if length < 0:
        return data[4:4 - 2 * length - 2].decode("utf-16-le", errors="replace") if length > -4096 else None
    return data[4:4 + length - 1].decode("utf-8", errors="replace") if 0 < length < 4096 else None


def _current_map(path):
    """The place the list of saves shows for this very file."""
    try:
        listing = read_bytes(path.parent / "SaveGameList.sav")
    except (OSError, ValueError):
        return None
    if not listing.startswith(b"GVAS"):
        return None
    for start in re.finditer(rb"FilenameSlot\0", listing):
        end = listing.find(b"FilenameSlot\0", start.end())
        entry = listing[start.start():end if end > 0 else start.start() + 1200]
        if _text(entry, b"FilenameSlot") == path.stem:
            used = _property(entry, b"bIsUsed", b"BoolProperty")            # the value stands before the end of the header
            return None if used is not None and entry[len(entry) - len(used) - 1] == 0 else _text(entry, b"CurrentMap")
    return None


def open_database(path):
    data = read_bytes(path)
    if SQLITE not in data:
        # Imported only here, so that a save that is not packed opens without `ooz`.
        from ddsaves._hogwarts_legacy_oodle import decompress_gvas_sqlite
        data = decompress_gvas_sqlite(path)
    connection = sqlite3.connect(":memory:")
    connection.deserialize(data[data.index(SQLITE):])
    connection.execute("PRAGMA query_only=ON")
    return connection


def _named(names, key):
    return select(names[key.casefold()]) if isinstance(key, str) and key.casefold() in names else None


def _quest(rows, names):
    """(title of the tracked quest, the task of its current step): a step without one task of its own has none."""
    tracked = [row[0] for row in rows("SELECT Text1 FROM MissionDynamic WHERE Type = 'FocusMission'") if isinstance(row[0], str)]
    if len(tracked) != 1:
        return None, None
    now = {row[0] for row in rows("SELECT Text1 FROM MissionDynamic WHERE Type = 'Main' AND MissionID = ?", tracked[0])}
    task = names["steps"].get(tracked[0].casefold(), {}).get(now.pop()) if len(now) == 1 else None
    return _named(names["missions"], tracked[0]), None if task is None else select(names["objectives"][task])


def _card(database, path):
    def rows(query, *values):
        return database.execute(query, values).fetchall()

    def misc(name):
        found = rows("SELECT DataValue FROM MiscDataDynamic WHERE DataOwner = 'Player' AND DataName = ?", name)
        return found[0][0] if found else None

    names, common, facts = table("hogwarts_legacy"), labels()["labels"], Facts()
    words = names["words"]
    place = _named(names["places"], _current_map(path))
    quest, task = _quest(rows, names)

    prefix = "Progression_PlayerLevel"
    levels = [int(lock[len(prefix):]) for lock, in rows("SELECT LockID FROM LocksDynamic")
              if isinstance(lock, str) and lock.startswith(prefix) and lock[len(prefix):].isdigit()]
    level = max(levels, default=0)
    house = _named(names["houses"], misc("HouseID"))
    done = [point for point, state in rows("SELECT MapLocationID, State FROM MapLocationDataDynamic") if state == DONE and isinstance(point, str)]
    progress = {field: sum(point.startswith(start) for point in done) for field, start in ON_MAP.items()}
    owned = {item.casefold() for item, in rows("SELECT ItemID FROM CollectionDynamic WHERE ItemState = 'Obtained'") if isinstance(item, str)}
    progress.update({category: len(owned & set(items)) for category, items in names["collections"].items()})
    for field, where in IN_BAG.items():
        value, invalid = rows("SELECT coalesce(sum(Count), 0), "
                              "coalesce(sum(CASE WHEN typeof(Count) != 'integer' OR Count < 0 THEN 1 ELSE 0 END), 0) "
                              "FROM InventoryDynamic WHERE CharacterID = 'Player0' AND ItemID = ? AND HolderID = ?",
                              *where)[0]
        if invalid or type(value) is not int or value < 0:
            raise ValueError("invalid inventory aggregate")
        progress[field] = value

    if 0 < level <= TOP_LEVEL:
        progress["player_level"] = level
        facts.sfact("level", "badge", None, num(level), source="player_level")
    if house:
        progress["house"] = house
        facts.sfact("house", "shield", None, house, picture="house_" + misc("HouseID").casefold())
    total = {**names["map"], **{category: len(items) for category, items in names["collections"].items()}}
    if any(not 0 <= progress[key] <= limit for key, limit in total.items() if key in progress):
        raise ValueError("invalid collection aggregate")
    for row, cells in (("exploration", ["Exploration", *ON_MAP]), ("collections", [key for key in names["collections"] if key != "Exploration"])):
        # A kind of find is named only after the first one turns up; a row with one kind bears its name.
        found = [key for key in cells if progress[key]]
        facts.counters(row, select(words[found[0] if len(found) == 1 else row]), [(key, select(words[key]), progress[key], total[key]) for key in found])
    for field, icon in (("gold", "coin"), ("healing_potions", "potion")):
        if progress[field]:
            facts.sfact(field, icon, select(common[field]), num(progress[field]))
    shown = [key for key, value in (("place", place), ("chapter", quest), ("objective", task)) if value]
    return finish({"place": place, "chapter": quest, "objective": task, "progress": progress, "facts": facts.items,
                   "fact_sources": facts.sources, "proven": [*shown, *progress], "unproven": [], "nonmonotonic": _SPENT}, path, extra=EXTRA)


def read(path_or_dir=None):
    path = find(path_or_dir)
    if path is None:
        return empty("hogwarts_legacy: no save found")
    database = None
    try:
        database = open_database(path)
        return _card(database, path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, RuntimeError, sqlite3.Error) as error:
        return empty(f"hogwarts_legacy: the save cannot be read ({type(error).__name__})")
    finally:
        if database is not None:
            database.close()
