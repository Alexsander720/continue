"""Writes a slot of Crash Bandicoot N. Sane Trilogy for tests, the opposite of ddsaves/crash_bandicoot.py."""
import struct

THINGS = ("", "gem_clear", "gem_blue", "gem_green", "gem_purple", "gem_red", "gem_yellow", "gem_orange", "gem_clear_2", "crystal", "key")
KINDS = ("igObject", "igObjectDirEntry", "igMemoryDirEntry", "CZoneInfoSaveList", "CZoneInfoSave", "CZoneInfoUserSession")


def _numbers(*values):
    return struct.pack(f"<{len(values)}I", *values)


def _text(value):
    raw = value.encode("ascii") + b"\0"
    return _numbers(len(raw)) + raw


def _sized(*parts):
    body = b"".join(parts)
    return _numbers(len(body) + 4) + body


def summary(values):
    """The table of the load screen: whole numbers, fractions and texts by name."""
    rows, names, data = b"", b"", b""
    for name, value in values.items():
        kind = 2 if isinstance(value, str) else 1 if isinstance(value, float) else 0
        rows += _numbers(kind, len(names), len(data))
        names += name.encode("ascii") + b"\0"
        data += value.encode("ascii") + b"\0" if kind == 2 else struct.pack("<f" if kind else "<i", value)
    return _numbers(3, len(rows)) + rows + _numbers(len(names)) + names + _numbers(len(data)) + data


def session(times=1, found=(), best=(), relic=0):
    """The 15 numbers of a level; the unused bytes hold garbage, as they do in the game."""
    mask = sum(1 << THINGS.index(thing) for thing in found)
    best = (*best, 0, 0, 0)[:3]
    return _numbers(0, 0, 1, times, 0, *best, 2, 2, 2, relic, 0x55AA00 + ("crystal" in found), mask, 0xAB00)


def save(percent=0.0, last="", levels=None, *, lives=4, gems=0, crystals=0, keys=0, relics=(0, 0, 0), size=0):
    """`levels`: {path of a level: session(...)}; `relics`: sapphire, gold, platinum."""
    values = {"save_version": 75, "percent_complete": float(percent), "life_count": lives, "key_count": keys, "gem_count": gems,
              "sapphire_count": relics[0], "gold_count": relics[1], "platinum_count": relics[2], "crystal_count": crystals}
    if last:
        values["previous_level_name"] = last
    levels = levels or {}
    texts = b"".join(map(_text, ("", *levels)))
    texts = _numbers(len(texts) + 8, len(levels) + 1) + texts
    fields = _numbers(16, 1, 0) + b"igIntMetaField\0\0"
    kinds = b"".join(_numbers(len(name) + 1, 1, 0, 1 if name == "igObject" else 0, 0, 0) for name in KINDS)
    kinds += b"".join(name.encode("ascii") + b"\0" + (b"\0" * 6 if name == "igObject" else b"") for name in KINDS)
    outside = _sized(_numbers(1, 0)) + _sized(_numbers(0)) + _sized(_numbers(0))
    entries = _numbers(1, 12, 0) + _numbers(2, 8)                       # an entry for objects, an entry for a piece of memory
    objects, owners = [_numbers(3, 12, 0)], [0, 1]                      # global number 1 is the memory, not an object
    for number, row in enumerate(levels.values()):
        objects.append(_numbers(4, 16, number + 1, len(owners) + 1))
        objects.append(_numbers(5, 8 + len(row)) + row)
        owners += [0, 0]
    index = struct.pack(f"<II{len(owners)}H", 8 + 2 * len(owners), len(owners), *owners)
    head = _numbers(len(entries), 2, len(kinds), len(KINDS), 0, len(objects), 0, 0, len(fields), 1, 0xFADA, 0xB400000C)
    data = b"".join((head, summary(values), texts, fields, kinds, outside, entries, index, _numbers(0), *objects))
    return data.ljust(size, b"\0")
