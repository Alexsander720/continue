"""Shape of the single observed container. All tag aliases are local symbols.

A pair (tag, n) stands for one field identifier with indices 0 through n-1.
Different pairs under a parent require different field identifiers.
"""

WIDTHS = {"B": 4, "D": 2, "H": 1, "K": 4, "L": 1, "T": 8, "X": 4,
          "Short": 2, "Byte": 1}

CHILDREN = {
    "root": (("A", 1), ("C", 1), ("E", 1), ("F", 1), ("I", 1), ("M", 8),
             ("O", 2), ("P", 2), ("R", 1), ("U", 1), ("V", 1), ("W", 1),
             ("Y", 1), ("Z", 1), ("Pair", 1), ("Pair", 1), ("Grid", 60),
             ("Tail", 1), ("Quad", 1), ("Last", 1), ("X", 1), ("Byte", 1), ("Byte", 1)),
    "A": (("B", 2),) * 8,
    "C": (("D", 16), ("D", 16), ("D", 8), ("D", 4), ("D", 4)),
    "E": (("D", 24), ("D", 8), ("D", 24), ("D", 64), ("D", 8), ("D", 8)),
    "F": (("G", 1024),),
    "G": (("H", 128),),
    "I": (("J", 64), ("L", 1)),
    "J": (("K", 1), ("L", 1), ("L", 1), ("L", 2)),
    "M": (("N", 27),) + (("B", 1),) * 3,
    "N": (("B", 1),) * 3,
    "O": (("B", 1),),
    "P": (("Q", 27), ("Short", 1), ("Short", 1)),
    "Q": (("B", 1),) * 2,
    "R": (("S", 4),),
    "S": (("H", 71), ("L", 1), ("T", 1)),
    "U": (("K", 64),) * 2,
    "V": (("D", 192),) * 7,
    "W": (("X", 1),) * 14,
    "Y": (("B", 1024),),
    "Z": (("B", 512),),
    "Pair": (("K", 1),) * 6 + (("B", 1),),
    "Grid": (("X", 4),),
    "Tail": (("Short", 6), ("D", 2)),
    "Quad": (("K", 1),) * 4,
    "Last": (("X", 1), ("X", 1), ("X", 4), ("X", 1)),
}


class BlockedError(ValueError):
    """No verified official display-name source yet."""


def generate(game_files=None, language="en", output=None):
    raise BlockedError("blocked pending official name sources and sequential evidence")


if __name__ == "__main__":
    raise SystemExit(2)
