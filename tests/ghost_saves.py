"""A slot of Ghost of Tsushima DIRECTOR'S CUT written step by step, for the tests."""
import struct

FREED = 0x20                                    # the mark of a place the Mongols lost


def number(name):
    """The number the game keeps instead of a name."""
    value = 0
    for byte in name.lower().encode("ascii"):
        value = (value * 101 + byte) & 0xFFFFFFFFFFFFFFFF
    return value


def text(name):
    return struct.pack("<I", len(name)) + name.encode("ascii")


def world(name, point, tracked=None, talent=None):
    """The island and the point in metres; the numbers of the player stand only behind the island he is on."""
    data = text(name) + b"\0" + struct.pack("<3f", point[0] * 100, point[1] * 100, 1234.5) + bytes(40)
    if talent is None:
        return data + b"\xff" * 2100
    data += struct.pack("<QQQ", number(tracked) if tracked else 0, 0, 0)
    rows = {"Xp": (0, 700, 0), "OmamoriSlotPiece": (0, 2, 4), "Talent": (0, 9, talent)}
    return data + struct.pack("<I", len(rows)) + b"".join(text(key) + struct.pack("<3I", *row) for key, row in rows.items())


def slot(done=(), running=(), freed=(), island="tsu", point=(0, 0), tracked=None, talent=0, supplies=0, flowers=0):
    """Steps are written like "a tale/its step"; every other step of the game is missing, as in a slot that never saw it."""
    states = {"t_root_single_player": (2, 0), **{step: (1, 0) for step in running},
              **{step: (2, 0) for step in done}, **{step: (2, FREED) for step in freed}}
    names, rows = [], []
    for step, (state, value) in states.items():
        path = step.split("/")
        names += [name for name in path if name not in names]
        rows.append(struct.pack(f"<BIBB{len(path)}H", state, value, 0, len(path), *map(names.index, path)))
    other = "iki" if island == "tsu" else "tsu"
    body = b"\x02\x01" * 40 + struct.pack("<I", len(rows)) + b"".join(rows)
    body += struct.pack(f"<I{len(names)}Q", len(names), *map(number, names))
    if island:
        body += world(other, (9, 9)) + world(island, point, tracked, talent)
    body += b"".join(text(name) + struct.pack("<2I", bool(amount), amount) for name, amount in
                     (("Predator", 3), ("Supplies", supplies), ("Flowers", flowers)))
    return struct.pack("<II", 334, 8 + len(body)) + body
