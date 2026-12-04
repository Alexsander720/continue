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


def day(x,y):
    panel=49<=x<=207 and 67<=y<=215
    inner=68<=x<=188 and 110<=y<=195
    rings=stroke(x,y,90,45,90,83,9) or stroke(x,y,166,45,166,83,9)
    marks=any(91<=y<=y1+8 and x1<=x<=x1+12 and y>=y1 for x1 in (87,119,151) for y1 in (129,159))
    return (panel and not inner) or rings or marks


def gold(x,y):
    rim=circle(x,y,128,128,85) and not circle(x,y,128,128,66)
    coin=circle(x,y,128,128,53)
    cut=stroke(x,y,128,95,128,161,5)
    return rim or (coin and not cut)


def play_seconds(x,y):
    ring=circle(x,y,128,128,87) and not circle(x,y,128,128,67)
    hands=stroke(x,y,128,128,128,78,9) or stroke(x,y,128,128,163,148,9)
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
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    for part in (args.output,*args.output.parents):
        if part.exists() or part.is_symlink():
            if part.is_symlink() or _is_reparse_link(part.lstat()):
                raise ValueError('linked output')
    for name in ('day', 'gold', 'play_seconds'):
        target=args.output/(name+'.png')
        if target.exists() or target.is_symlink():
            if target.is_symlink() or _is_reparse_link(target.lstat()):
                raise ValueError('linked output')
    args.output.mkdir(parents=True,exist_ok=True)
    for name,predicate in (('day',day),('gold',gold),('play_seconds',play_seconds)):
        (args.output/(name+'.png')).write_bytes(png(predicate))

if __name__=='__main__':
    main()
