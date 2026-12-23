"""A background that appears or leaves must not shift the card's layers (live check on Steam, 22.12.2026)."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASE = r"""
const TrophyPill = undefined;
const h = (type, props, ...children) => ({type, props: {...props, children}});
const React = {cloneElement: (node, props, ...children) => ({...node, props: {...node.props, ...props, children}})};
const text = Array.from({length: 13}, (_, i) => 'label ' + i);
const card = bg => h('div', {className: 'gh-root'}, h('style'), null, bg, h('div', {className: 'gh-shade'}),
  h('div', {className: 'gh-panel'}, h('img', {className: 'gh-logo'}), null, h('div', {className: 'gh-title'}, 'Place'), h('div', {className: 'gh-detail'}, 'Text')),
  h('div', {className: 'gh-factbar'}, h('div', {className: 'gh-fact'}, h('div', {className: 'gh-fl'}, 'Level'))));
const names = node => node.props.children.map(x => x && (x.props.className || x.type));
const still = bpChooseFields(card(null), {}, [], text), live = bpChooseFields(card(h('video', {className: 'gh-bg'})), {}, [], text);
const assert = require('node:assert/strict');
assert.equal(names(still).indexOf('gh-shade'), names(live).indexOf('gh-shade'));
assert.equal(names(still).indexOf('gh-panel'), names(live).indexOf('gh-panel'));
const panel = prefs => names(bpChooseFields(card(null), prefs, [], text).props.children.find(x => x?.props?.className === 'gh-panel'));
assert.deepEqual(panel({}), ['gh-logo', null, 'gh-title', 'gh-detail']);
assert.deepEqual(panel({'part.1': false}), ['gh-logo', null, null, 'gh-detail']);   // hiding a field keeps the rest in place
const bar = h('div', {className: 'gh-root'}, h('div', {className: 'gh-factbar'},
  h('div', {className: 'gh-fact gh-clock'}, h('div', {className: 'gh-fl'}, 'Hours at the campfire')), h('div', {className: 'gh-fact'}, h('div', {className: 'gh-fl'}, 'Level'))));
const fields = [], shown = prefs => bpChooseFields(bar, prefs, fields, text).props.children[0].props.children.map(x => x.props.children[0].props.children[0]);
assert.deepEqual(shown({}), ['Level']);   // the time from the save is found by its mark, not by its words, and is off by default
assert.deepEqual(fields.map(f => [f.label, f.initial]), [['label 6', false], ['Level', true]]);
assert.deepEqual(shown({'time.0': true}), ['Hours at the campfire', 'Level']);
"""


def test_layers_keep_their_slots_when_the_background_changes():
    source = (ROOT / 'pc/bp_suffix.js').read_text(encoding='utf-8')
    body = source[source.index('function bpChooseFields('):source.index('function PcFieldPanel(')]
    done = subprocess.run(['node', '-e', body + CASE], capture_output=True, text=True, encoding='utf-8')
    assert done.returncode == 0, done.stderr
