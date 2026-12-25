"""Saves of Little Nightmares and Little Nightmares II, built value by value for the tests."""
import struct


def text(value):
    raw = value.encode() + b"\0"
    return struct.pack("<i", len(raw)) + raw


def _header(name):
    return b"GVAS" + struct.pack("<ii", 2, 517) + bytes(10) + text("branch") + struct.pack("<ii", 3, 0) + text(name)


def slot(level=None, found=(), deaths=0, seconds=0.0, **more):
    """<account>_SaveSlot<n>_meta.sav of the first game."""
    fields = {"TD": [str(deaths)], "TPT": [f"{seconds:.6f}"], "C": list(found), **({"CPL": [level]} if level else {}), **more}
    rows = b"".join(text(key) + struct.pack("<i", len(values)) + b"".join(map(text, values)) for key, values in fields.items())
    return _header("AtlasMetaState") + text("None") + struct.pack("<ii", 0, len(fields)) + rows


def _value(value):
    if isinstance(value, float):
        return 10, struct.pack("<f", value)
    if isinstance(value, int):
        return 2, struct.pack("<i", value)
    if isinstance(value, str):
        return 19, text(value)
    return 64, struct.pack("<i", len(value)) + b"".join(map(text, value))


def boards(owner, name, values):
    """A HeliosSave of the second game with one list of named values."""
    rows = b""
    for key, value in values.items():
        kind, raw = _value(value)
        rows += text(key) + struct.pack("<ii", kind, len(raw)) + raw
    return (_header("/Script/Helios.HeliosSave") + text("None") + struct.pack("<ii", 0, 1) + text(owner) + struct.pack("<i", 1)
            + text(name) + struct.pack("<ii", 0, len(values)) + rows)


def progression(level, deaths=0, broken=0, defeated=0, held=0.0, seconds=0.0):
    """ProgressionMetaData_<slot>.sav"""
    numbers = {"SaveSlotName": level, "Deaths": deaths, "BrokenItems": broken, "EnemiesKilled": defeated, "TimeHandHeld": held,
               "CurrentPlayTime": seconds}
    return boards("__Manager_<MetaGameProgression>", "MetaGameProgressionChalkboard",
                  {"/Persistent/MetaGameProgression/" + key: value for key, value in numbers.items()})


def profile(hats=(), remains=()):
    """MetaData.sav"""
    return boards("__CollectibleProxyManager_<2>", "chalkboard",
                  {"/Persistent/Collectibles/0": list(hats), "/Persistent/Collectibles/1": list(remains)})
