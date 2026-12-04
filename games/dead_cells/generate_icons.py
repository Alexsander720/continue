"""Create original white silhouette icons; stdlib-only 4x supersampled RGBA PNGs."""
import argparse
import math
from pathlib import Path
import struct
import zlib

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

SIZE = 256
SCALE = 4


def circle(x, y, cx, cy, radius):
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def stroke(x, y, ax, ay, bx, by, radius):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return circle(x, y, ax + t * dx, ay + t * dy, radius)


def runs(x, y):
    ankle = 102 <= x <= 151 and 48 <= y <= 137
    toe = ((x-153)/62)**2 + ((y-167)/29)**2 <= 1
    heel = 78 <= x <= 148 and 126 <= y <= 193
    sole = 80 <= x <= 210 and 185 <= y <= 202
    cuts = (94 <= y <= 106 and x <= 124) or (120 <= y <= 132 and x <= 119)
    return (ankle or toe or heel or sole) and not cuts


def cells_earned(x, y):
    membrane = circle(x,y,128,128,83) and not circle(x,y,128,128,66)
    nucleus = circle(x,y,139,119,29)
    return membrane or nucleus


def gold_earned(x, y):
    coin = circle(x,y,128,128,84)
    ring = circle(x,y,128,128,68) and not circle(x,y,128,128,58)
    diamond = abs(x-128) + abs(y-128) < 30
    return coin and not (ring or diamond)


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
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    for part in (args.output,*args.output.parents):
        if part.exists() or part.is_symlink():
            if part.is_symlink() or _is_reparse_link(part.lstat()):
                raise ValueError('linked output')
    for name in ('runs', 'cells_earned', 'gold_earned'):
        target=args.output/(name+'.png')
        if target.exists() or target.is_symlink():
            if target.is_symlink() or _is_reparse_link(target.lstat()):
                raise ValueError('linked output')
    args.output.mkdir(parents=True,exist_ok=True)
    for name,predicate in (('runs',runs),('cells_earned',cells_earned),('gold_earned',gold_earned)):
        (args.output/(name+'.png')).write_bytes(png(predicate))

if __name__=='__main__':
    main()
