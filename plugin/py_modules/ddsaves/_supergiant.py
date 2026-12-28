"""Saves of Hades and Hades II: the SGB1 header, then the whole state of the game as a Lua table.

    header   "SGB1", checksum, version, time, the region, the counters of the profile menu, equipped things, the room
    state    one LZ4 block; inside it a table in the luabins format (a count of values, then typed values)

    Profile1.sav         written at home, between two runs
    Profile1_Temp.sav    written at every door of a run; the newer of the two is where the player is

Nothing here is encrypted. The size of the file, the size of the unpacked state, the nesting and the number of values
are bounded, and only the asked parts of the table are kept in memory.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import struct

from ddsaves import _lz4
from ddsaves._common import documents_dirs, is_unsafe_path, num, proton_user, select
from ddsaves._engines import SaveFormatError, _open_regular, bounded_read_bytes

MAX_FILE = 32 * 1024 * 1024
MAX_STATE = 64 * 1024 * 1024
MAX_VALUES = 3_000_000
MAX_DEPTH = 64
MAX_KEYS = 512
MAX_ENTRIES = 4096
PROFILE = re.compile(r"Profile[0-9]+(_Temp)?\.sav\Z")


_SIZE, _SIZES, _DOUBLE = struct.Struct("<I").unpack_from, struct.Struct("<II").unpack_from, struct.Struct("<d").unpack_from


def read_lua(data: bytes, wanted) -> dict:
    """The one table of the state, with only the `wanted` keys of its first level.

    The format is luabins: "-" nil, "0" and "1" booleans, "N" a double, "S" a string, "T" a table. A state has some
    hundred thousand values, so keys and values are read in one loop without a call for each of them.
    """
    at, values = 1, 0

    def table(depth: int, wanted=None) -> dict:
        nonlocal at, values
        first, second = _SIZES(data, at)
        at += 8
        values += 2 * (first + second)
        if values > MAX_VALUES or depth >= MAX_DEPTH:
            raise SaveFormatError("Lua: too many values or too deep")
        found, key, is_key = {}, None, True
        for _ in range(2 * (first + second)):
            kind = data[at]
            at += 1
            if kind == 0x53:
                start = at + 4
                at = start + _SIZE(data, at)[0]
                value = str(data[start:at], "utf-8", "replace")
            elif kind == 0x4E:
                value = _DOUBLE(data, at)[0]
                at += 8
                if value.is_integer():
                    value = int(value)
            elif kind == 0x54:
                value = table(depth + 1)
            elif kind == 0x31 or kind == 0x30:
                value = kind == 0x31
            elif kind == 0x2D:
                value = None
            else:
                raise SaveFormatError("Lua: unknown type of a value")
            if is_key:
                key = value
            elif wanted is None or key in wanted:
                found[key] = value
            is_key = not is_key
        return found

    try:
        if data[:1] != b"\1":
            raise SaveFormatError("Lua: one table expected")
        at += 1
        state = table(0, frozenset(wanted)) if data[1] == 0x54 else None
    except (struct.error, IndexError, OverflowError, TypeError, ValueError) as error:
        raise SaveFormatError("Lua: truncated or broken table") from error
    if state is None or at != len(data):
        raise SaveFormatError("Lua: one whole table expected")
    return state


def header(raw: bytes, version: int, counters: int) -> dict:
    """The start of the file: {"location", "counters": (...), "equipped": [...], "room", "state": (offset, size)}.

    `counters` is how many whole numbers this version keeps between the region and the two flags of the mode.
    """
    def take(layout):
        nonlocal at
        value = struct.unpack_from(layout, raw, at)
        at += struct.calcsize(layout)
        return value

    def text():
        nonlocal at
        size = take("<I")[0]
        value = raw[at:at + size]
        if size > 256 or len(value) != size:
            raise SaveFormatError("SGB1: string bound")
        at += size
        return value.decode("utf-8")

    at = 20
    try:
        if raw[:4] != b"SGB1" or struct.unpack_from("<I", raw, 8)[0] != version:
            raise SaveFormatError("SGB1: unknown version")
        location = text()
        numbers = take(f"<{counters}I")
        if any(flag not in (0, 1) for flag in take("<BB")):
            raise SaveFormatError("SGB1: flags of the mode")
        count = take("<I")[0]
        if not location or count > MAX_KEYS:
            raise SaveFormatError("SGB1: empty region or too many keys")
        equipped = [text() for _ in range(count)]
        room = text()
        text()   # the room to load next
        size = take("<I")[0]
    except (struct.error, UnicodeError) as error:
        raise SaveFormatError("SGB1: truncated header") from error
    return {"location": location, "counters": numbers, "equipped": equipped, "room": room, "state": (at, size)}


def _written(path, version: int):
    """When the game wrote this save, by its header, or None for another file."""
    with _open_regular(path) as descriptor:
        head = os.read(descriptor, 20)
    if len(head) < 20 or head[:4] != b"SGB1" or struct.unpack_from("<I", head, 8)[0] != version:
        return None
    return struct.unpack_from("<Q", head, 12)[0]


def candidates(path_or_dir, appid: int, folder: str, version: int):
    """The save written last, of every profile and of both kinds."""
    if path_or_dir is not None:
        path = Path(path_or_dir)
        if is_unsafe_path(path):
            return None
        if path.is_file():
            return path if path.suffix == ".sav" else None
        folders = [path, path / "Saves"]
    else:
        # Hades II writes to "Saved Games" of the user, Hades to a folder of that name inside Documents.
        homes = [Path(os.environ["USERPROFILE"])] if os.environ.get("USERPROFILE") else []
        homes += documents_dirs() + [user / part for user in proton_user(appid) for part in ("", "Documents")]
        folders = [home / "Saved Games" / folder / part for home in homes for part in ("", "Saves")]
    found = []
    for base in folders:
        if is_unsafe_path(base) or not base.is_dir():
            continue
        for count, path in enumerate(base.iterdir()):
            if count >= MAX_ENTRIES:
                raise SaveFormatError("SGB1: too many files in the folder")
            if PROFILE.fullmatch(path.name) and not is_unsafe_path(path) and path.is_file():
                try:
                    written, changed = _written(path, version), path.stat().st_mtime
                except OSError:
                    continue
                if written is not None:
                    found.append((written, changed, path.stem.endswith("_Temp"), path))
    found.sort(reverse=True)
    return list(dict.fromkeys(row[-1] for row in found))


def find(path_or_dir, appid: int, folder: str, version: int):
    from ddsaves._common import save_candidates
    return next(iter(save_candidates(candidates(path_or_dir, appid, folder, version))), None)


def reach(state, path: str):
    """`GameState.Resources.Gems` of the state, or None."""
    for key in path.split("."):
        state = state.get(key) if isinstance(state, dict) else None
    return state


def part(state, path: str) -> dict:
    """A table of the state; an empty one when the save has none there."""
    found = reach(state, path)
    return found if isinstance(found, dict) else {}


def valid_number(value):
    # The comparison rejects NaN/infinity before ceil(), int() or formatting.
    return type(value) in (int, float) and 0 <= value <= 2**53 - 1


def number(value):
    return value if valid_number(value) else 0


def minutes(seconds) -> str:
    """The time of a run as the games write it: 18:24."""
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _steps(state, need):
    """(done, all) of one condition of a prophecy: [where, names or {name: least} or number, a detail?]."""
    where, what, *detail = need
    there = reach(state, where)
    if isinstance(what, (int, float)):
        start = detail[0] if detail else 0
        have = len(there) if isinstance(there, dict) else number(there)
        return min(max(have - start, 0), what - start), what - start
    there = there if isinstance(there, dict) else {}
    if isinstance(what, dict):
        return sum(number(there.get(key)) >= least for key, least in what.items()), len(what)
    enough = detail[0] if detail else len(what)
    return min(sum(bool(there.get(key)) for key in what), enough), enough


def fulfilment(state, ways):
    """How far a prophecy is, counted the way the list of the game ticks it off; of several ways the furthest one."""
    best = (0, 1)
    for needs in ways:
        rows = [(need, *_steps(state, need)) for need in needs]
        if len(rows) > 1:     # among other conditions "30 of something" is one line of the list
            rows = [(need, int(done >= all), 1) if isinstance(need[1], (int, float)) else (need, done, all)
                    for need, done, all in rows]
        done, whole = sum(row[1] for row in rows), sum(row[2] for row in rows)
        if whole and done / whole >= best[0] / best[1]:
            best = done, whole
    return best


def prophecies(state, known):
    """The list of the Fates: how many came true, and what to look at next.

    Next is ("reward", name) when a prophecy came true and its reward was not taken, else ("closest", name, done, all)
    of the one with the largest part done, or ("open", name) when nothing is done for any of them. Instead of the name,
    "what" says what to do for a prophecy of one step, where the game has words for it.
    """
    said = reach(state, "GameState.QuestStatus")
    said = said if isinstance(said, dict) else {}
    fulfilled, reward, closest, first = 0, None, None, None
    for row in known:
        status = {said.get(ident) for ident in row["ids"]}
        if status & {"Complete", "CashedOut"}:
            fulfilled += 1
            if "Complete" in status and reward is None:
                reward = ("reward", row["name"])
        elif "Unlocked" in status:
            done, whole = fulfilment(state, row["needs"])
            first = first or ("open", row.get("what") or row["name"])
            if done and (closest is None or done / whole > closest[2] / closest[3]):
                closest = ("closest", row["name"], done, whole)
    return fulfilled, reward or closest or first


def prophecy(word, following):
    """The line of the card for that: "Closest prophecy: The Queen's Bouquet, 3 / 5"."""
    if not following:
        return None
    kind, name, *steps = following
    line = select(word[kind]).format(name=select(name))
    if not steps or steps[1] == 1:
        return line
    return select(word["steps"]).format(line=line, done=num(steps[0]), all=num(steps[1]))


def load(path, version: int, counters: int, wanted) -> dict:
    """The header and the asked parts of the state. When a new version of the game writes the state in another way,
    "state" is empty and the card still has what the header says."""
    raw = bounded_read_bytes(path, max_bytes=MAX_FILE)
    head = header(raw, version, counters)
    at, size = head["state"]
    head["state"] = {}
    if size and at + size == len(raw):
        try:
            head["state"] = read_lua(_lz4.unpack(raw[at:], limit=MAX_STATE), wanted)
        except SaveFormatError:
            pass
    return head
