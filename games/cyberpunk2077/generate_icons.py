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


STAR = tuple((128 + math.cos(-math.pi / 2 + i * math.pi / 5) * (95 if i % 2 == 0 else 43),
              128 + math.sin(-math.pi / 2 + i * math.pi / 5) * (95 if i % 2 == 0 else 43)) for i in range(10))


def rank(x, y):
    if not 40 <= x <= 216 or not 43 <= y <= 217:
        return False
    return any(polygon(x, y, ((42, top + 46), (128, top), (214, top + 46),
                              (214, top + 73), (128, top + 27), (42, top + 73)))
               for top in (43, 94, 145))


def badge(x, y):
    return 33 <= x <= 223 and 33 <= y <= 223 and polygon(x, y, STAR)


def checklist(x, y):
    outline = 58 <= x <= 198 and 40 <= y <= 220 and not (74 <= x <= 182 and 56 <= y <= 204)
    clip = 96 <= x <= 160 and 30 <= y <= 67
    rows = any(stroke(x, y, 129, cy, 165, cy, 7) or
               stroke(x, y, 88, cy, 98, cy + 10, 5) or
               stroke(x, y, 98, cy + 10, 113, cy - 9, 5) for cy in (98, 140, 182))
    return outline or clip or rows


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
    for name, predicate in (("level", rank), ("street_cred", badge), ("finished_quests", checklist), ("play_seconds", clock)):
        (args.output / (name + ".png")).write_bytes(png(predicate))


if __name__ == "__main__":
    main()
