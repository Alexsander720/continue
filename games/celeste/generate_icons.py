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


def polygon(x, y, points):
    inside = False
    ax, ay = points[-1]
    for bx, by in points:
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
        ax, ay = bx, by
    return inside


def strawberry(x, y):
    if not 39 <= x <= 217 or not 30 <= y <= 225:
        return False
    body = ((x - 128) / 79) ** 2 + ((y - 118) / 57) ** 2 <= 1
    body = body or polygon(x, y, ((49, 118), (207, 118), (185, 176), (148, 216), (128, 225), (108, 216), (71, 176)))
    crown = polygon(x, y, ((128, 89), (70, 49), (108, 52), (128, 30), (148, 52), (186, 49)))
    seeds = any(((x - sx) / 4) ** 2 + ((y - sy) / 7) ** 2 <= 1
                for sx, sy in ((85, 110), (128, 115), (171, 110), (105, 151), (151, 151), (128, 188)))
    return (body or crown) and not seeds


def skull(x, y):
    head = ((x - 128) / 83) ** 2 + ((y - 111) / 78) ** 2 <= 1
    jaw = 82 <= x <= 174 and 148 <= y <= 216
    eyes = circle(x, y, 94, 112, 22) or circle(x, y, 162, 112, 22)
    nose = polygon(x, y, ((128, 136), (117, 159), (139, 159)))
    teeth = 191 <= y <= 218 and (106 <= x <= 115 or 141 <= x <= 150)
    return (head or jaw) and not (eyes or nose or teeth)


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
    for name, predicate in (("strawberries", strawberry), ("deaths", skull), ("play_seconds", clock)):
        (args.output / (name + ".png")).write_bytes(png(predicate))


if __name__ == "__main__":
    main()
