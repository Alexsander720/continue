"""Where the facts of a card stand: measured in a browser with the production styles and the production fitting code."""
import json
import os
import subprocess
from pathlib import Path

import pytest

sync_playwright = pytest.importorskip('playwright.sync_api').sync_playwright
ROOT = Path(__file__).resolve().parents[2]
PIXEL = ('data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 width=%2264%22 height=%2264%22%3E'
         '%3Crect width=%2264%22 height=%2264%22/%3E%3C/svg%3E')
SCRIPT = r"""
const fs = require('fs'), vm = require('vm');
const s = fs.readFileSync('plugin/dist/index.js', 'utf8'), pc = fs.readFileSync('pc/bp_public_controls.js', 'utf8');
const c = vm.createContext({DFL: {appDetailsHeaderClasses: {}, basicAppDetailsSectionStylerClasses: {}}});
vm.runInContext(s.slice(s.indexOf('// Shared game visuals start'), s.indexOf('// Shared game visuals end')), c);
vm.runInContext(s.slice(s.indexOf('const CSS = (accent'), s.indexOf('// The row with Play and')), c);
vm.runInContext('function playBarCss(){return ""}', c);
const fit = s.slice(s.indexOf('const FIT = {'), s.indexOf('const PB_LABELS ='));
vm.runInContext(fit, c);
const lines = pc.slice(pc.indexOf('const __deckFitBar = fitBar;'), pc.indexOf('function translateHubTheme('));
process.stdout.write(JSON.stringify({css: vm.runInContext('CSS("#fff",false)', c), hub: vm.runInContext('HUB_LOOK_CSS', c), fit, lines}));
"""
MEASURE = """([hub, zoom, words]) => {
  Object.assign(FIT, {rootH: 534, barBottom: 92, barRight: hub ? 921 : 826}); useHubLook(hub);
  const root = document.querySelector('.gh-root'), panel = root.querySelector('.gh-panel'), bar = root.querySelector('.gh-factbar');
  panel.querySelector('.gh-detail').textContent = 'word '.repeat(words);
  fitPanel(panel, bar, panel.querySelector('.gh-logo'), FIT.barRight - 36, null, true);
  const facts = [...bar.querySelectorAll('.gh-fact')], shown = facts.filter(f => f.style.display !== 'none');
  const box = e => e.getBoundingClientRect(), unit = box(root).height / 534;   // Chrome counts in screen units from 128 on
  return {all: facts.length, shown: shown.map(f => f.id), lines: lineStarts(bar).size, flow: bar.classList.contains('gh-flow'),
    scale: Number(/scale\\(([\\d.]+)/.exec(bar.style.transform)[1]), starts: facts.filter(f => f.classList.contains('gh-rowstart')).map(f => f.id),
    gap: (box(bar).top - box(panel).bottom) / unit, type: Number(/scale\\(([\\d.]+)/.exec(panel.style.transform)[1]), right: Math.max(...shown.map(f => box(f).right)) / unit,
    width: Math.round(box(panel).width / unit), height: bar.offsetHeight, top: FIT.barTop, realTop: (box(bar).top - box(root).top) / unit, shade: root.style.getPropertyValue('--gh-tall-facts')};
}"""


def fact(name, value='12 345'):
    return (f'<div class="gh-fact" id="{name}"><img class="gh-icon-img gh-icon-own" src="{PIXEL}">'
            f'<div><div class="gh-fl">Some label</div><div class="gh-fv">{value}</div></div></div>')


def group(name, cells):
    row = f'<div class="gh-ic"><img src="{PIXEL}"><span class="gh-ic-v">41/48</span></div>' * cells
    return (f'<div class="gh-fact gh-icons gh-ic-fav" id="{name}"><div><div class="gh-fl">Group</div>'
            f'<div class="gh-ic-row">{row}</div></div></div>')


def people(name, count):
    row = f'<div class="gh-pp"><img src="{PIXEL}"><span>Somebody</span></div>' * count
    return (f'<div class="gh-fact gh-people" id="{name}"><div class="gh-hd"><div class="gh-fl">Alive</div></div>'
            f'<div class="gh-pp-row">{row}</div></div>')


@pytest.fixture(scope='module')
def fitted():
    code = json.loads(subprocess.check_output(['node', '-e', SCRIPT], cwd=ROOT, text=True, encoding='utf-8'))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel=os.environ.get('CONTINUE_TEST_BROWSER_CHANNEL'))

        def run(facts, hub=False, zoom=1.0, words=12):
            page = browser.new_page(viewport={'width': int((949 if hub else 854) * zoom), 'height': int(534 * zoom)})
            page.set_content(f'<style>body{{margin:0}}{code["css"]}{code["hub"] if hub else ""}.gh-root{{zoom:{zoom}}}'
                             '*{animation:none!important}</style><div class="gh-root"><div class="gh-shade"></div>'
                             f'<div class="gh-panel"><img class="gh-logo" src="{PIXEL}"><div class="gh-kicker">Where you left off</div>'
                             '<div class="gh-title">A place</div><div class="gh-sub">A quest</div><div class="gh-detail"></div></div>'
                             f'<div class="gh-factbar">{"".join(facts)}</div></div>')
            page.add_script_tag(content=code['fit'] + (code['lines'] if hub else ''))
            try:
                return page.evaluate(MEASURE, [hub, zoom, words])
            finally:
                page.close()
        yield run
        browser.close()


def test_a_few_facts_take_one_large_line(fitted):
    deck = fitted([fact('a'), fact('b'), fact('c')])
    assert (deck['lines'], deck['scale'], deck['flow'], deck['shade']) == (1, 1.45, False, '0px')
    assert fitted([fact('a'), fact('b'), fact('c')], hub=True)['scale'] == 1   # nothing is blown up on a big screen


def test_plain_facts_keep_icon_under_icon(fitted):
    deck = fitted([fact(n) for n in 'abcdefg'])
    assert (deck['lines'], deck['flow'], len(deck['shown'])) == (2, False, 7)


@pytest.mark.parametrize('hub', [False, True])
def test_a_long_card_keeps_its_counters(fitted, hub):
    card = [fact('level', '43'), group('main', 3), group('side', 9), group('found', 4), group('island', 4), fact('money', '7')]
    result = fitted(card, hub=hub)
    assert result['shown'] == ['level', 'main', 'side', 'found', 'island', 'money'] and result['flow']
    assert result['lines'] <= 3 and result['gap'] >= 0
    assert result['right'] <= (921 if hub else 826) + 1
    assert abs(result['top'] - result['realTop']) < 1.5


def test_the_last_facts_go_and_a_narrow_one_fills_the_gap(fitted):
    result = fitted([group('one', 8), group('two', 8), group('three', 6), group('wide', 9), fact('narrow', '7')])
    assert result['shown'] == ['one', 'two', 'three', 'narrow']


def test_a_long_description_takes_a_line_back(fitted):
    card = [fact('level'), group('main', 3), group('side', 9), group('found', 4), group('island', 5)]
    short, long = fitted(card, words=3), fitted(card, words=60)
    assert short['lines'] == 3 and long['lines'] == 2 and len(long['shown']) < 5
    assert long['gap'] >= -1


def test_the_type_gets_a_little_smaller_before_a_line_of_facts_goes(fitted):
    facts = [group('here', 5), group('favors', 7), group('found', 7), fact('silver'), fact('time')]
    short, long, longer = (fitted(facts, words=words) for words in (10, 35, 60))
    assert short['type'] >= 1 and short['shown'] == ['here', 'favors', 'found', 'silver', 'time']
    assert 0.88 <= long['type'] < 1 and long['shown'] == short['shown'] and long['gap'] >= 0
    assert longer['type'] >= 1 and longer['lines'] == 2      # not even that would help: the usual size and a line less
    assert longer['shown'][:2] == ['here', 'favors'], 'two wide rows of counters take a line each'


@pytest.mark.parametrize('hub', [False, True], ids=['deck', 'pc'])
def test_tall_portraits_do_not_push_into_the_text(fitted, hub):
    card = fitted([fact('totems'), fact('clues'), fact('effects'), people('alive', 8), fact('trophies')], hub=hub, words=30)
    assert card['shown'] == ['totems', 'clues', 'effects', 'alive', 'trophies'] and card['gap'] >= 0


def test_a_row_wider_than_the_screen_is_kept(fitted):
    closer, folded = (fitted([fact('weapon'), group('found', cells), fact('silver')]) for cells in (11, 15))
    for card in (closer, folded):
        assert card['shown'] == ['weapon', 'found', 'silver'] and card['lines'] == 3 and card['right'] <= 827
    assert 30 < folded['height'] - closer['height'] < 40, 'the first one only moves its pictures closer together'


def test_the_text_over_a_video_gets_wider_before_a_line_of_facts_goes(fitted):
    facts = [group('here', 5), group('favors', 7), group('found', 7), fact('silver'), fact('time')]
    usual = fitted(facts, words=10)
    assert usual['width'] == 470
    wide = next((r for w in range(11, 25) if (r := fitted(facts, words=w))['width'] > usual['width']), None)
    assert wide is not None and wide['width'] == 560
    assert wide['shown'] == usual['shown'] and wide['type'] >= 1 and wide['gap'] >= 0


def test_a_card_of_three_lines_gets_a_taller_shade(fitted):
    tall = fitted([group('one', 8), group('two', 8), group('three', 8)])
    assert tall['lines'] == 3 and float(tall['shade'][:-2]) == pytest.approx(534 - tall['top'] + 40, abs=.01)


def test_the_first_fact_of_a_line_has_no_separator(fitted):
    result = fitted([fact('a'), group('b', 9), group('c', 9), fact('d')], hub=True)
    assert result['lines'] == 2 and result['starts'] == ['a', 'c']


def test_the_size_of_the_screen_changes_nothing(fitted):
    card = [fact('level'), group('main', 3), group('side', 9), group('found', 4), fact('money'), fact('time')]
    results = [fitted(card, hub=True, zoom=zoom, words=30) for zoom in (1.0, 1.348, 2.7)]
    for key in ('shown', 'lines', 'scale', 'starts'):
        assert len({json.dumps(r[key]) for r in results}) == 1, key
