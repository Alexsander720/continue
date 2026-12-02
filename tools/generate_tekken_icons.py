"""Original TEKKEN card symbols, 256px white RGBA; 4x supersampled, stdlib only.

Authored geometric silhouettes. No game artwork, fonts, external images or data.
"""
import argparse
from pathlib import Path
import struct
import zlib

SIZE = 256
SCALE = 4


def polygon(x, y, points):
    inside = False
    ax, ay = points[-1]
    for bx, by in points:
        if (by > y) != (ay > y) and x < (ax - bx) * (y - by) / (ay - by) + bx:
            inside = not inside
        ax, ay = bx, by
    return inside


def rank(x, y):
    crown = polygon(x, y, [(49, 77), (91, 107), (128, 45), (165, 107), (207, 77),
                             (186, 160), (70, 160)])
    shield = polygon(x, y, [(76, 174), (180, 174), (171, 196), (128, 221), (85, 196)])
    return crown or shield


def power(x, y):
    return polygon(x, y, [(135, 29), (59, 143), (113, 143), (98, 228),
                           (199, 103), (143, 103), (163, 29)])


def rating(x, y):
    cup = ((x-128)/58)**2 + ((y-82)/63)**2 <= 1 and y >= 51
    handles = ((x-72)**2 + (y-83)**2 <= 32**2 and
               (x-72)**2 + (y-77)**2 >= 20**2 and x <= 77)
    handles |= ((x-184)**2 + (y-83)**2 <= 32**2 and
                (x-184)**2 + (y-77)**2 >= 20**2 and x >= 179)
    return (cup or handles or (116 <= x <= 140 and 134 <= y <= 191)
            or (83 <= x <= 173 and 189 <= y <= 210))


def matches(x, y):
    # Two mirrored padded fists, with a clear gap between the opponents.
    if x > 128:
        x = 256-x
    return polygon(x, y, [(33, 142), (33, 89), (43, 69), (99, 69), (113, 85),
                           (113, 127), (103, 144), (73, 157), (73, 191), (33, 191)])


def png(predicate):
    rows = bytearray()
    for y in range(SIZE):
        rows.append(0)
        for x in range(SIZE):
            covered = sum(predicate(x+(sx+.5)/SCALE, y+(sy+.5)/SCALE)
                          for sy in range(SCALE) for sx in range(SCALE))
            alpha = round(255*covered/SCALE**2)
            rows.extend((255, 255, 255, alpha) if alpha else (0, 0, 0, 0))
    def chunk(kind, data):
        return struct.pack('>I', len(data))+kind+data+struct.pack('>I', zlib.crc32(kind+data))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', struct.pack('>IIBBBBB', SIZE, SIZE, 8, 6, 0, 0, 0))
            +chunk(b'IDAT', zlib.compress(rows, 9))+chunk(b'IEND', b''))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', nargs='?', type=Path,
                        default=Path(__file__).resolve().parents[1]/'plugin/assets/game_icons/1778820')
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    for name, shape in [('rank', rank), ('power', power), ('rating', rating), ('matches', matches)]:
        (output/('tekken_'+name+'.png')).write_bytes(png(shape))


if __name__ == '__main__':
    main()
