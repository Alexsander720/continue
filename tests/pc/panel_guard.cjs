// A game page must survive every game_styles.json entry and any failure inside our own panel.
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm'), assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../..');
const controls = fs.readFileSync(path.join(root, 'pc/bp_public_controls.js'), 'utf8');
const deck = fs.readFileSync(path.join(root, 'plugin/dist/index.js'), 'utf8');
const suffix = fs.readFileSync(path.join(root, 'pc/bp_suffix.js'), 'utf8');
const styles = JSON.parse(fs.readFileSync(path.join(root, 'pc/assets/game_styles.json'), 'utf8'));

// 1. Every style entry, including accent/rail-only ones without hub CSS, yields CSS or nothing, never an exception.
const effects = [];
const context = vm.createContext({ DFL: { appActionButtonClasses: {} }, PC_GAME_STYLES: styles,
  useEffect: fn => effects.push(fn) });
vm.runInContext(controls.slice(controls.indexOf('function translateHubTheme('), controls.indexOf('const PC_GAME_STYLES')), context);
vm.runInContext(controls.slice(controls.indexOf('function useHubThemeCss('), controls.indexOf('async function resolveCustomizationJob')), context);
let bare = 0;
for (const [appid, row] of Object.entries(styles)) {
  const classes = new Set();
  const anchor = { current: { ownerDocument: { documentElement: { classList: { add: c => classes.add(c), remove: c => classes.delete(c) } } } } };
  effects.length = 0;
  context.appid = appid; context.anchor = anchor;
  const css = vm.runInContext('useHubThemeCss(appid, anchor, 1080)', context);
  effects.forEach(fn => { const undo = fn(); if (typeof undo === 'function') undo(); });
  assert.equal(typeof css, 'string', `${appid}: theme CSS is not a string`);
  assert.ok(![...classes].some(c => /undefined/.test(c)), `${appid}: bogus hub class`);
  if (typeof row.css !== 'string') { bare++; assert.equal(css, '', `${appid}: CSS from an entry without hub CSS`); }
}
assert.ok(bare > 0, 'fixture lost its accent-only entries; keep at least one to guard the crash');
assert.equal(vm.runInContext("translateHubTheme(undefined, undefined, 1080)", context), '');

// 2. The panel boundary hides our panel on error, keeps Steam's page, and recovers on the next game.
const ctx2 = vm.createContext({ React: { Component: class { constructor(p) { this.props = p; this.state = {}; } setState(s) { Object.assign(this.state, s); } } },
  log: () => {} });
const start = deck.indexOf('const ContinueBoundary');
assert.ok(start > 0, 'ContinueBoundary missing from the Deck frontend');
vm.runInContext(deck.slice(start, deck.indexOf('\n};', start) + 3) + '\nthis.ContinueBoundary = ContinueBoundary;', ctx2);
const B = ctx2.ContinueBoundary;
const b = new B({ appid: 1, children: 'panel' });
assert.equal(b.render(), 'panel');
Object.assign(b.state, B.getDerivedStateFromError(new Error('boom')));
b.componentDidCatch(new Error('boom'));
assert.equal(b.render(), null);
b.componentDidUpdate({ appid: 1 });
assert.equal(b.render(), null, 'same game: stays hidden');
const prev = b.props; b.props = { appid: 2, children: 'panel' };
b.componentDidUpdate(prev);
assert.equal(b.render(), 'panel', 'next game: panel comes back');

// 3. Both mounts go through the boundary.
assert.match(deck, /h\(ContinueBoundary, \{ key: appid, appid \}, h\(GameHubPanel/);
assert.match(suffix, /return h\(ContinueBoundary, \{ appid \}, next \? h\(next/);
console.log(`PASS ${Object.keys(styles).length} style entries (${bare} without hub CSS) render safely; panel boundary recovers`);
