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


def runs(x,y):
    shaft=stroke(x,y,128,204,128,69,8)
    tip=45<=y<=98 and abs(x-128)<=(y-45)*.45
    cross=stroke(x,y,105,177,151,177,7)
    leaves=any(((x-cx)/rx)**2+((y-cy)/ry)**2<=1 for cx,cy,rx,ry in [(74,165,16,9),(64,139,15,10),(69,112,13,11),(84,91,12,12),(182,165,16,9),(192,139,15,10),(187,112,13,11),(172,91,12,12)])
    return shaft or tip or cross or leaves


def darkness(x,y):
    outer=35<=y<=216 and abs(x-128)<=min((y-35)*.53,(216-y)*.9)
    facet=stroke(x,y,128,71,104,150,4) or stroke(x,y,104,150,128,196,4)
    return outer and not facet


def heat(x,y):
    body=((x-128)/64)**2+((y-158)/66)**2<=1
    tongue=35<=y<=158 and abs(x-(135-(y-35)*.12))<=(y-35)*.42
    curl=((x-166)/29)**2+((y-122)/43)**2<=1 and x<177
    hollow=((x-126)/22)**2+((y-181)/32)**2<=1
    return (body or tongue or curl) and not hollow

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
    for name in ('runs', 'darkness', 'heat'):
        target=args.output/(name+'.png')
        if target.exists() or target.is_symlink():
            if target.is_symlink() or _is_reparse_link(target.lstat()):
                raise ValueError('linked output')
    args.output.mkdir(parents=True,exist_ok=True)
    for name,predicate in (('runs',runs),('darkness',darkness),('heat',heat)):
        (args.output/(name+'.png')).write_bytes(png(predicate))

if __name__=='__main__':
    main()
