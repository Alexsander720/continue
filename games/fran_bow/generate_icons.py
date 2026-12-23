"""Draw the original white silhouette for Fran Bow's card; stdlib-only 4x supersampled RGBA PNG.

    python games/fran_bow/generate_icons.py plugin/assets/game_icons/362680
"""
import argparse
import math
from pathlib import Path
import struct
import zlib

SIZE = 256
SCALE = 4


def curve(*points, steps=24):
    """A cubic Bezier curve as a list of points (without its last one)."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = points
    out = []
    for i in range(steps):
        t = i / steps
        k = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        out.append((k[0] * ax + k[1] * bx + k[2] * cx + k[3] * dx, k[0] * ay + k[1] * by + k[2] * cy + k[3] * dy))
    return out


def circle(cx, cy, radius, steps=48):
    return [(cx + math.cos(i * math.tau / steps) * radius, cy + math.sin(i * math.tau / steps) * radius)
            for i in range(steps)]


def mirrored(half):
    """Close a right half, listed from its top centre to its bottom centre, with its mirror image."""
    return half + [(SIZE - x, y) for x, y in reversed(half)]


def purse():
    # A small clasp purse: the bag, a gap, the metal frame and the two balls that snap it shut.
    body = mirrored(curve((128, 96), (158, 95), (178, 98), (192, 106))
                    + curve((192, 106), (204, 130), (234, 150), (234, 180))
                    + curve((234, 180), (234, 213), (188, 224), (128, 224)) + [(128, 224)])
    frame = mirrored(curve((128, 66), (160, 65), (186, 69), (200, 76))
                     + curve((200, 76), (209, 81), (213, 92), (217, 104))
                     + curve((217, 104), (220, 116), (205, 119), (202, 108))
                     + curve((202, 108), (199, 98), (196, 93), (188, 90))
                     + curve((188, 90), (168, 84), (150, 84), (128, 84)) + [(128, 84)])
    left, right = circle(112, 42, 14), circle(144, 42, 14)
    return [body, frame, left, right, [(106, 52), (118, 52), (124, 68), (110, 68)],
            [(150, 52), (138, 52), (132, 68), (146, 68)]]


def png(shapes):
    width = SIZE * SCALE
    cover = [[0] * SIZE for _ in range(SIZE)]
    for row in range(width):
        y = (row + .5) / SCALE
        line = bytearray(width)
        for shape in shapes:
            cuts = sorted(ax + (y - ay) * (bx - ax) / (by - ay)
                          for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1]) if (ay > y) != (by > y))
            for left, right in zip(cuts[::2], cuts[1::2]):
                first, last = max(0, math.ceil(left * SCALE - .5)), min(width, math.ceil(right * SCALE - .5))
                if last > first:
                    line[first:last] = b"\1" * (last - first)
        target = cover[row // SCALE]
        for x in range(SIZE):
            target[x] += sum(line[x * SCALE:(x + 1) * SCALE])
    rows = bytearray()
    for line in cover:
        rows.append(0)
        for value in line:
            alpha = round(255 * value / SCALE ** 2)
            rows.extend((255, 255, 255, alpha) if alpha else (0, 0, 0, 0))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "purse.png").write_bytes(png(purse()))


if __name__ == "__main__":
    main()
