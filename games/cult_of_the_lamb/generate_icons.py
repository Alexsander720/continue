"""Create original white silhouette icons; stdlib-only 4x supersampled RGBA PNGs."""
import argparse
import math
from pathlib import Path
import struct
import zlib

SIZE = 256
SCALE = 4


def circle(x, y, cx, cy, radius):
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def stroke(x, y, ax, ay, bx, by, radius):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return circle(x, y, ax + t * dx, ay + t * dy, radius)


RAYS = [(128 + math.cos(a) * 70, 128 + math.sin(a) * 70,
         128 + math.cos(a) * 91, 128 + math.sin(a) * 91) for a in (i * math.pi / 4 for i in range(8))]


def sun(x, y):
    return circle(x, y, 128, 128, 49) or any(stroke(x, y, *ray, 8) for ray in RAYS)


def follower(x, y):
    hood = ((x - 128) / 65) ** 2 + ((y - 105) / 66) ** 2 <= 1
    ears = ((x - 63) / 26) ** 2 + ((y - 101) / 15) ** 2 <= 1 or ((x - 193) / 26) ** 2 + ((y - 101) / 15) ** 2 <= 1
    robe = 139 <= y <= 216 and abs(x - 128) <= 36 + (y - 139) * .43
    face = ((x - 128) / 43) ** 2 + ((y - 111) / 39) ** 2 <= 1
    eyes = circle(x, y, 111, 108, 6) or circle(x, y, 145, 108, 6)
    return ((hood or ears or robe) and not face) or eyes


def clock(x, y):
    ring = circle(x, y, 128, 128, 89) and not circle(x, y, 128, 128, 69)
    hands = stroke(x, y, 128, 128, 128, 81, 9) or stroke(x, y, 128, 128, 163, 148, 9)
    return ring or hands


def png(predicate):
    rows = bytearray()
    for y in range(SIZE):
        rows.append(0)
        for x in range(SIZE):
            covered = sum(predicate(x + (sx + .5) / SCALE, y + (sy + .5) / SCALE)
                          for sy in range(SCALE) for sx in range(SCALE))
            alpha = round(255 * covered / SCALE ** 2)
            rows.extend((255, 255, 255, alpha) if alpha else (0, 0, 0, 0))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for name, predicate in (("day", sun), ("followers", follower), ("play_seconds", clock)):
        (args.output / (name + ".png")).write_bytes(png(predicate))


if __name__ == "__main__":
    main()
