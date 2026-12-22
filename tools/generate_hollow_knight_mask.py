"""Original health-mask symbol for the Hollow Knight card, 256px white RGBA.

A smooth cracked mask with two eye holes: two curves, two ellipses and one
polygon. No game artwork, fonts, external images or data; stdlib only.
"""
import argparse
import math
from pathlib import Path

from generate_tekken_icons import png, polygon

ROOT = Path(__file__).resolve().parents[1]
COPIES = ('plugin/assets/game_icons/367520/masks.png',
          'pc/assets/game_icons/367520/masks.png',
          'site/media/367520/masks.png')
TOP, BROW, CHIN = 22, 112, 236
HALF_WIDTH = 91
CRACK = [(121, -4), (134, -4), (127, 32), (142, 51), (130, 74), (137, 100),
         (125, 74), (133, 52), (118, 35)]


def _half_width(y):
    """Round brow above, a longer taper to a blunt chin below."""
    if not TOP <= y <= CHIN:
        return -1
    t, power = ((BROW - y) / (BROW - TOP), 2.4) if y <= BROW else ((y - BROW) / (CHIN - BROW), 2.25)
    return HALF_WIDTH * math.sqrt(max(0, 1 - t ** power))


def _eye(x, y):
    dx, dy = abs(x - 128) - 40, y - 145
    lean = math.radians(-6)
    across = dx * math.cos(lean) + dy * math.sin(lean)
    along = dx * math.sin(lean) - dy * math.cos(lean)
    return (across / 21) ** 2 + (along / 32) ** 2 <= 1


def mask(x, y):
    return (abs(x - 128) <= _half_width(y)
            and not _eye(x, y) and not polygon(x, y, CRACK))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', nargs='*', type=Path,
                        default=[ROOT / name for name in COPIES])
    data = png(mask)
    for path in parser.parse_args().output:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


if __name__ == '__main__':
    main()
