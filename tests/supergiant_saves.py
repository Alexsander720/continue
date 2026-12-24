"""Writes saves of Hades and Hades II for tests, the opposite of ddsaves/_supergiant.py."""
import struct


def lua(value):
    """luabins: a letter of the type, then the value. A list gets the keys 1, 2, 3... as in Lua."""
    if value is None:
        return b"-"
    if isinstance(value, bool):
        return b"1" if value else b"0"
    if isinstance(value, (int, float)):
        return b"N" + struct.pack("<d", value)
    if isinstance(value, str):
        return b"S" + _text(value)
    if isinstance(value, (list, tuple)):
        value = dict(enumerate(value, 1))
    return b"T" + struct.pack("<II", 0, len(value)) + b"".join(lua(key) + lua(item) for key, item in value.items())


def _text(value):
    raw = value if isinstance(value, bytes) else value.encode("utf-8")
    return struct.pack("<I", len(raw)) + raw


def lz4(data):
    """One block that holds everything as it is."""
    if len(data) < 15:
        return bytes([len(data) << 4]) + data
    rest = len(data) - 15
    return b"\xf0" + b"\xff" * (rest // 255) + bytes([rest % 255]) + data


def save(version, location, counters, state, *, written=0, equipped=(), room="", then="", flags=(0, 0)):
    block = lz4(b"\x01" + lua(state)) if isinstance(state, dict) else state
    return b"".join((
        b"SGB1", struct.pack("<IIQ", 0, version, written), _text(location), struct.pack(f"<{len(counters)}I", *counters), bytes(flags),
        struct.pack("<I", len(equipped)), *map(_text, equipped), _text(room), _text(then), struct.pack("<I", len(block)), block))
