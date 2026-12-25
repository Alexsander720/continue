"""Logos that would be lost on the dark shade of the card: the rule itself, on drawings of the usual kinds."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = r"""
const fs = require('fs'), vm = require('vm');
const s = fs.readFileSync('plugin/dist/index.js', 'utf8'), c = vm.createContext({});
vm.runInContext(s.slice(s.indexOf('function logoLook('), s.indexOf('// Measured on a copy')), c);
const W = 96, H = 48;
const logo = boxes => {
  const d = new Uint8ClampedArray(W * H * 4);
  for (const [x, y, w, h, r, g, b, a = 255] of boxes)
    for (let v = y; v < y + h; v++) for (let u = x; u < x + w; u++) d.set([r, g, b, a], (v * W + u) * 4);
  return d;
};
const letters = (x0, x1, y, ...colour) => { const out = []; for (let x = x0; x < x1; x += 8) out.push([x, y, 4, 14, ...colour]); return out; };
const black = [12, 12, 14], white = [240, 240, 240], gold = [214, 178, 92], yellow = [250, 240, 90], red = [190, 30, 30];
const cases = {
  empty: [],
  light: letters(0, 96, 8, ...white),
  coloured: [...letters(0, 48, 8, ...red), ...letters(48, 96, 8, ...gold)],
  black: letters(0, 96, 8, ...black),
  black_and_gold: [...letters(0, 96, 4, ...black), [8, 30, 80, 14, ...gold]],
  black_and_white: [...letters(0, 48, 8, ...black), ...letters(56, 96, 8, ...white), ...letters(0, 48, 28, ...black), ...letters(56, 96, 28, ...white)],
  black_and_yellow: [...letters(0, 24, 8, ...black), ...letters(56, 96, 8, ...black), ...letters(0, 24, 24, ...black), ...letters(56, 96, 24, ...black), [28, 2, 22, 40, ...yellow]],
  white_with_a_dark_edge: [...letters(0, 96, 8, ...black).map(([x, y, w, h, ...rest]) => [x, y - 1, w + 3, h + 2, ...rest]), ...letters(0, 96, 8, ...white)],
  white_on_a_dark_plate: [[0, 0, 96, 48, ...black], ...letters(16, 80, 0, ...white).map(([x, y, w, h, ...rest]) => [x, 8, 7, 32, ...rest])],
};
c.logo = null; const out = {};
for (const [name, boxes] of Object.entries(cases)) { c.d = logo(boxes); out[name] = vm.runInContext(`logoLook(d,${W},${H})`, c); }
process.stdout.write(JSON.stringify(out));
"""


def test_dark_logos_are_shown_and_light_ones_left_alone():
    looks = json.loads(subprocess.check_output(['node', '-e', SCRIPT], cwd=ROOT, text=True, encoding='utf-8'))
    assert looks == {
        'empty': '', 'light': '', 'coloured': '',
        'black': 'invert',
        'black_and_gold': 'invert',     # Ghost of Tsushima: black letters over a gold plate
        'black_and_white': 'halo',      # Counter-Strike 2: turned round, the white half would be lost
        'black_and_yellow': 'halo',
        'white_with_a_dark_edge': '',
        'white_on_a_dark_plate': '',
    }


def test_every_screen_uses_the_same_rule():
    deck, desktop = (ROOT / 'plugin/dist/index.js').read_text('utf-8'), (ROOT / 'pc/desktop_page.js').read_text('utf-8')
    assert deck.count('logoLook(') == 2 and desktop.count('logoLook(') == 1
    for name in ('gh-logo-dark', 'gh-logo-halo'):
        assert f'.gh-logo.{name}{{filter:' in deck
    for name in ('is-dark-invert', 'is-dark-halo'):
        assert f'.continue-desktop-logo.{name}{{filter:' in desktop
