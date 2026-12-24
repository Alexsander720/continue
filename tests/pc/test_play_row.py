"""The row with Play lies on the picture: no layer of Steam may darken it, whatever this Steam lets us know about its names."""
import json
import os
import subprocess
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
NAMES = {'readable names': {'PlaySection': 'row', 'AppDetailsRoot': 'page', 'AppButtons': 'buttons'},
         'only the row': {'PlaySection': 'row'}, 'only the page': {'AppDetailsRoot': 'page'},
         'no names': {}, 'empty names': {'PlaySection': '', 'AppDetailsRoot': ''}}
# The live page of Big Picture, shortened. The update of 21 December 2026 put a spinner and a span before the page.
PAGE = '''<style>.page{background:rgba(14,20,27,.25)}.row{background:rgba(0,0,0,.33);box-shadow:0 0 9px #000}.tabs{background:#123}</style>
<div class="BasicUI"><div class="hero"></div><style></style><div class="gh-root"></div>
<div class="Panel Focusable"><div>%s<div class="page Panel Focusable">
<div class="row Panel Focusable"><div class="Panel"><div role="button" class="Focusable"><span id="play">Play</span></div><div id="time">23.6 h</div></div></div>
<div class="tabs Panel Focusable">Activity</div></div></div></div></div>'''


def rule(names):
    script = ('const s=require("fs").readFileSync("plugin/dist/index.js","utf8"),a=s.indexOf("function playBarCss()");'
              'const DFL={basicAppDetailsSectionStylerClasses:JSON.parse(process.argv[1])};'
              'process.stdout.write(eval(s.slice(a,s.indexOf("\\n}\\n",a)+2)+";playBarCss()"))')
    return subprocess.check_output(['node', '-e', script, json.dumps(names)], cwd=ROOT, text=True, encoding='utf-8')


@pytest.fixture(scope='module')
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel=os.environ.get('CONTINUE_TEST_BROWSER_CHANNEL'))
        yield browser.new_page()
        browser.close()


@pytest.mark.parametrize('before', ['', '<div class="spinner"></div><span></span>'], ids=['first', 'third'])
@pytest.mark.parametrize('names', NAMES.values(), ids=NAMES)
def test_nothing_darkens_the_row_with_play(page, names, before):
    page.set_content(PAGE % before + '<style>' + rule(names) + '</style>')
    seen = page.evaluate('''() => {
        const css = (s, k) => getComputedStyle(document.querySelector(s))[k];
        return {page: css('.page', 'backgroundColor'), row: css('.row', 'backgroundColor'), edge: css('.row', 'boxShadow'),
                tabs: css('.tabs', 'backgroundColor'), play: css('#play', 'textShadow'), time: css('#time', 'textShadow')}}''')
    assert (seen['page'], seen['row'], seen['edge']) == ('rgba(0, 0, 0, 0)', 'rgba(0, 0, 0, 0)', 'none')
    assert seen['tabs'] == 'rgb(17, 34, 51)'          # the tabs below keep their own look
    assert seen['play'] == 'none' != seen['time']     # text on the picture has a shadow, text on a button needs none
