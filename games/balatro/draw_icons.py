#!/usr/bin/env python3
"""Draws the coloured pixel icons of Balatro on a 32x32 grid. Our own drawings in the colours of the game.

    python games/balatro/draw_icons.py plugin/assets/game_icons/2379780

A pixel-art game keeps its colours on the card, so a Blue Deck gets a blue card back and a Gold Stake a gold chip.
Nothing is copied from the game: shapes are geometry and small pixel maps. Needs Pillow (a tool for contributors only)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image

GRID, SCALE = 32, 8
RED, RED_D = "#FE5F55", "#C9423C"
ORANGE, ORANGE_D = "#FDA200", "#C27A00"
BLUE, BLUE_D = "#009DFF", "#0072BD"
GREEN, GREEN_D = "#56A887", "#3B7A61"
PURPLE, PURPLE_D = "#8A71E1", "#6550B0"
GOLD, GOLD_D, GOLD_L = "#F3B958", "#BF8630", "#FFE09A"
SLATE, INK = "#4F6367", "#374244"
WHITE, GREY = "#FFFFFF", "#BFC7D5"
COPPER, COPPER_D = "#E07F4A", "#AE5A2C"


def canvas():
    return Image.new("RGBA", (GRID, GRID), (0, 0, 0, 0))


def rgba(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


def stamp(image, rows, colours, at=(0, 0)):
    """A pixel map: one character is one pixel, a space or a dot leaves the pixel alone."""
    for y, row in enumerate(rows):
        for x, char in enumerate(row):
            if char in colours and 0 <= at[0] + x < GRID and 0 <= at[1] + y < GRID:
                image.putpixel((at[0] + x, at[1] + y), rgba(colours[char]))


def outlined(image, colour=INK):
    """One dark pixel around the drawing, so that it stands on any background."""
    source, result = image.load(), image.copy()
    for y in range(GRID):
        for x in range(GRID):
            if source[x, y][3] == 0 and any(0 <= x + dx < GRID and 0 <= y + dy < GRID and source[x + dx, y + dy][3]
                                            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                result.putpixel((x, y), rgba(colour))
    return result


# ---- chips: one for every stake --------------------------------------------------------------------------------
CHIPS = {"white": (WHITE, GREY, SLATE, SLATE), "red": (RED, RED_D, WHITE, INK), "green": (GREEN, GREEN_D, WHITE, INK),
         "black": (SLATE, INK, RED, WHITE), "blue": (BLUE, BLUE_D, WHITE, INK), "purple": (PURPLE, PURPLE_D, WHITE, INK),
         "orange": (COPPER, COPPER_D, WHITE, INK), "gold": (GOLD, GOLD_D, WHITE, INK)}


def chip(kind, size=GRID, image=None, at=(0, 0)):
    image = image or canvas()
    main, dark, marks, others = CHIPS[kind]
    middle, radius = size / 2, size / 2 - 0.4
    for y in range(size):
        for x in range(size):
            dx, dy = x + 0.5 - middle, y + 0.5 - middle
            r = math.hypot(dx, dy) / radius
            if r > 1:
                continue
            turn = (math.degrees(math.atan2(dy, dx)) + 360) % 90
            if r > (0.92 if size > 20 else 0.88):
                colour = INK
            elif size <= 20:                                      # in the corner of another icon only the marks fit
                colour = marks if r > 0.52 and 26 < turn < 64 else dark if 0.45 < r <= 0.58 else main
            elif r > 0.64:
                colour = marks if 33 < turn < 57 else others if turn < 11 or turn > 79 else main
            elif r > 0.54:
                colour = dark
            else:
                colour = main
            image.putpixel((at[0] + x, at[1] + y), rgba(colour))
    return image


# ---- card backs: one for every deck ----------------------------------------------------------------------------
W, H = 18, 24                                                     # the printed field inside the white edge


def lattice(field, line):
    def paint(x, y):
        dx, dy = abs(x - (W - 1) / 2), abs(y - (H - 1) / 2)
        if x in (1, W - 2) and 1 <= y <= H - 2 or y in (1, H - 2) and 1 <= x <= W - 2:
            return line
        if x in (0, 2, W - 3, W - 1) or y in (0, 2, H - 3, H - 1):
            return field
        return line if int(dx + dy) % 5 == 0 or (dx < 1 and dy < 1) else field
    return paint


def waves(colours, a, b, c, d=0.0):
    """Marbled paper: bands of colours bent by two sines."""
    def paint(x, y):
        value = math.sin(x * a + 2.1 * math.sin(y * b + d)) + math.sin(y * c + 1.4 * math.sin(x * a * 0.8 + d))
        return colours[min(len(colours) - 1, int((value + 2) / 4 * len(colours)))]
    return paint


def stripes(colours, height, bend, wave):
    def paint(x, y):
        return colours[int((y + bend * math.sin(x * wave) + 40) / height) % len(colours)]
    return paint


def dotted(paint, dots):
    return lambda x, y: dots.get((x, y)) or paint(x, y)


def checkered(x, y):
    return RED if (x // 3 + y // 3) % 2 else SLATE


def zodiac(x, y):
    dx, dy = x - (W - 1) / 2, y - 9.5
    r = math.hypot(dx, dy)
    if 5.4 < r < 6.7 or 2.6 < r < 3.4 or math.hypot(dx, y - 19.5) < 1.9:
        return "#E8CF55"
    if r < 1.3 or math.hypot(dx, y - 24.5) < 1.5 or math.hypot(dx, y - 0.5) < 1.5:
        return WHITE
    return "#6A609C" if (x * 5 + y * 3) % 17 == 0 else "#4B4375"


def anaglyph(x, y):
    red, blue = x + y * 0.35 < 11.5 and y < 17 - x * 0.2, math.hypot(x - 16, y - 22) < 14.5
    return INK if red and blue else RED if red else BLUE if blue else "#D3E4FA"


def erratic(x, y):
    if x % 3 == 1 and y % 3 == 1:
        return (RED, BLUE, ORANGE)[(x // 3 * 2 + y // 3) % 3]
    return SLATE


def maze(x, y):
    rows = ("##################", "#...#.....#......#", "###.#.###.#.####.#", "#...#.#...#.#....#", "#.###.#.###.#.####",
            "#.....#.....#....#", "#####.#########..#", "#...#.....#...##.#", "#.#.#####.#.#..#.#", "#.#.......#.##.#.#",
            "#.###########..#.#", "#...........#.##.#", "####.######.#.#..#", "#....#....#...#.##", "#.####.##.#####..#",
            "#.#....#......##.#", "#.#.####.####..#.#", "#.#.#....#..##.#.#", "#.#.#.####.....#.#", "#...#.#....#####.#",
            "#####.#.####.....#", "#.....#......###.#", "#...######...#...#",
            "##################")
    return "#F0C3D8" if rows[y][x] == "#" else "#A8497E"


STARS = {(3, 3): WHITE, (12, 5): WHITE, (7, 10): "#FFE9A8", (15, 14): WHITE, (4, 17): WHITE, (10, 20): "#FFE9A8", (14, 23): WHITE}
BACKS = {
    "b_red": lattice(RED, WHITE), "b_blue": lattice(BLUE, WHITE), "b_yellow": lattice(ORANGE, WHITE),
    "b_green": lattice(GREEN, WHITE), "b_black": lattice(SLATE, WHITE), "b_abandoned": lattice("#D9987C", "#FFEFD6"),
    "b_magic": waves(("#F5C86B", "#7E6BC4", "#3C4368", "#7E6BC4", "#F5C86B", "#B79BE8"), 0.42, 0.36, 0.33),
    "b_nebula": dotted(stripes(("#3D5A66", "#3D5A66", "#6C5FA7", "#3D5A66", "#5C95A0"), 2.6, 3.0, 0.32), STARS),
    "b_ghost": waves(("#D9C75A", "#8F8640", "#34406B", "#5E86DA", "#34406B", "#EAF1FF"), 0.36, 0.30, 0.27, 1.3),
    "b_checkered": checkered, "b_zodiac": zodiac, "b_anaglyph": anaglyph, "b_erratic": erratic,
    "b_painted": stripes(("#F7C531", ORANGE, "#E0453A", "#E79BE8", "#46B4FF", WHITE, "#2E9C74"), 3.1, 2.4, 0.45),
    "b_plasma": stripes(("#F2B0BC", "#C98CA8", "#E3B4D0", "#A79BC9", "#BFC3EA", "#9AA6D6"), 4.4, 2.6, 0.7),
}


def card(paint, image, at, edge=WHITE):
    """A card seen from the back: a white edge with cut corners around the printed field, a dark line around it."""
    width, height = W + 4, H + 4
    for y in range(-1, height + 1):
        for x in range(-1, width + 1):
            if not (x in (-1, width) and y in (-1, 0, height - 1, height) or y in (-1, height) and x in (-1, 0, width - 1, width)):
                image.putpixel((at[0] + x, at[1] + y), rgba(INK))
    for y in range(height):
        for x in range(width):
            if (x in (0, width - 1)) and (y in (0, height - 1)):
                continue
            inner = 2 <= x < 2 + W and 2 <= y < 2 + H
            image.putpixel((at[0] + x, at[1] + y), rgba(paint(x - 2, y - 2) if inner else edge))
    return image


def deck(paint):
    """The pack: the card on top and the edges of two cards behind it."""
    image = canvas()
    for left, top, edge in ((3, 3, GREY), (5, 2, GREY)):
        card(lambda x, y: edge, image, (left, top), edge)
    return card(paint, image, (7, 1))


# ---- the rest --------------------------------------------------------------------------------------------------
SPADE = ("....#....", "...###...", "..#####..", ".#######.", "#########", "#########", ".##.#.##.", "....#....", "...###...")
DOLLAR = (
    "......aa......", "......aa......", "...aaaaaaaa...", "..aaaaaaaaaa..", ".aaaaaaaaaaaa.", ".aaabbaabbaaa.", ".aaa..aa..aaa.",
    ".aaa..aa..bbb.", ".aaa..aa......", ".aaaaaaa......", ".bbaaaaaaaaa..", "..bbaaaaaaaaa.", "....bbaaaaaaa.", "......aabbaaa.",
    "......aa..aaa.", ".aaa..aa..aaa.", ".aaa..aa..aaa.", ".aaaaaaaaaaaa.", ".bbaaaaaaaabb.", "..bbaaaaaabb..", "....bbaabb....",
    "......aa......", "......bb......")
CUP = (
    "...hhhhhhhhhhhhhhhhhh...", "...aaaaaaaaaaaaaaaaad...", "....haaaaaaaaaaaaadd....", ".aaahaaaaaaaaaaaaaddaaa.",
    "aaaahaaaaaaaaaaaaaddaaad", "aa..haaaaaaaaaaaaadd..ad", "aa..haaaaaaaaaaaaadd..ad", "aa..haaaaaaaaaaaaadd..ad",
    "aa..haaaaaaaaaaaaadd..ad", "aaa.haaaaaaaaaaaaadd.aad", ".aaahaaaaaaaaaaaaaddaad.", "..aahaaaaaaaaaaaaaddad..",
    ".....haaaaaaaaaaadd.....", ".....haaaaaaaaaaadd.....", "......haaaaaaaaadd......", ".......aaaaaaaadd.......",
    ".........aaaadd.........", "..........aadd..........", "..........aadd..........", ".........haaadd.........",
    "..........aadd..........", "........haaaaadd........", "......haaaaaaaaadd......", "......aaaaaaaaaddd......")


RIBBON = ("aaaaaab......aaaaaab", "aaaaaab......aaaaaab", "aaaaaab......aaaaaab", "aaaaaab......aaaaaab", ".aaaaaab....aaaaaab.",
          ".aaaaaab....aaaaaab.", ".aaaaaab....aaaaaab.", "aaaaaab......aaaaaab", "aaaaaab......aaaaaab", "aaaaaab......aaaaaab",
          "aaa.aab......aaa.aab", "aa...ab......aa...ab", "a.....b......a.....b")
STAR = (".....##.....", ".....##.....", "....####....", "....####....", "############", ".##########.", "..########..", "...######...",
        "...######...", "..####.###..", "..###...##..", ".##......##.")


def money():
    image = canvas()
    stamp(image, DOLLAR, {"a": GOLD, "b": GOLD_D}, (9, 4))
    return outlined(image)


def wins():
    image = canvas()
    stamp(image, CUP, {"a": GOLD, "h": GOLD_L, "d": GOLD_D}, (4, 4))
    stamp(image, SPADE, {"#": INK}, (11, 7))
    return outlined(image)


def rounds():
    image = canvas()
    for y in range(GRID):
        for x in range(GRID):
            r = math.hypot(x - 15.5, y - 15.5)
            if r <= 15.4:
                colour = INK if r > 14.2 else GOLD_L if r > 12.6 and x + y < 27 else GOLD_D if r > 12.6 and x + y > 36 else GOLD
                image.putpixel((x, y), rgba(colour))
    stamp(image, SPADE, {"#": INK}, (11, 11))
    return image


def achievements():
    """A gold medal with a star on a red ribbon."""
    image = canvas()
    stamp(image, RIBBON, {"a": RED, "b": RED_D}, (6, 17))
    for y in range(GRID):
        for x in range(GRID):
            r = math.hypot(x - 15.5, y - 11.5)
            if r <= 11.4:
                colour = INK if r > 10.2 else GOLD_L if r > 8.9 and x + y < 24 else GOLD_D if r > 8.9 and x + y > 30 else GOLD
                image.putpixel((x, y), rgba(colour))
    stamp(image, STAR, {"#": WHITE}, (10, 6))
    return outlined(image)


def with_chip(image, kind):
    return chip(kind, 16, image, (16, 16))


def pictures():
    result = {"achievements": achievements(), "challenges": deck(maze), "money": money(), "rounds": rounds(), "wins": wins(),
              "deck_stake_wins": with_chip(deck(BACKS["b_red"]), "gold")}
    result.update((f"deck_{key[2:]}", deck(paint)) for key, paint in BACKS.items())
    result.update((f"stake_{key}", chip(key)) for key in CHIPS)
    return result


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for name, image in sorted(pictures().items()):
        left, top, right, bottom = image.getbbox()
        scale = max(SCALE, 240 // max(right - left, bottom - top))      # a small sign fills its place too
        big, side = Image.new("RGBA", (GRID * SCALE, GRID * SCALE)), GRID * SCALE
        image = image.crop((left, top, right, bottom))
        image = image.resize((image.width * scale, image.height * scale), Image.Resampling.NEAREST)
        big.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
        big.save(folder / f"{name}.png", optimize=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
