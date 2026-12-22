// Decky 4 replaces SP_JSX.jsx with a stub while React constructs its components, then restores the function it saved before
// any plugin was loaded. Our layers must survive that, other plugins' wrappers, and a second copy of this code.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const source = fs.readFileSync(process.argv[2], 'utf8');
const from = source.indexOf('const jsxLayers = [];'), code = source.slice(from, source.indexOf('\n}\n', source.indexOf('function keepJsxLayer(')) + 3);
assert.ok(from > 0 && code.length > 500);
const native = { jsx: (t, p, k) => ({ t, p, k }), jsxs: (t, p, k) => ({ t, p, k, s: 1 }) };
const J = { ...native }, logs = [];
const copy = () => { const c = vm.createContext({ window: { SP_JSX: J }, log: (...a) => logs.push(a.join(' ')) }); vm.runInContext(code + '\nthis.keep = keepJsxLayer;', c); return c.keep; };
const tag = name => (fn, type, props, key) => props?.mark ? fn(type, { ...props, seen: [...(props.seen || []), name] }, key) : undefined;
const seen = method => (J[method]('div', { mark: 1 }, 'key').p.seen || []).join();

const keep = copy(), offA = keep('a', tag('a')), offB = keep('b', tag('b'));
for (const m of ['jsx', 'jsxs']) assert.equal(seen(m), 'b,a');
assert.deepEqual({ ...J.jsx('p', { x: 1 }, 'k') }, { t: 'p', p: { x: 1 }, k: 'k' }, 'other elements are untouched');
assert.equal(J.jsx, J.jsx, 'the same function is returned between writes');

// Decky: stub on, stub off, many times.
for (let i = 0; i < 50; i++) {
  J.jsx = () => ({ stub: true });
  assert.equal(J.jsx('div', {}).stub, true, 'the stub is in effect');
  J.jsx = native.jsx; J.jsxs = native.jsxs;
  assert.equal(seen('jsx'), 'b,a'); assert.equal(seen('jsxs'), 'b,a');
}

// Another plugin wraps what it reads and later puts it back.
const read = J.jsx; let foreign = 0;
J.jsx = (t, p, k) => { foreign++; return read(t, p, k); };
assert.equal(seen('jsx'), 'b,a', 'layers apply once through a foreign wrapper'); assert.equal(foreign, 1);
J.jsx = read;
assert.equal(seen('jsx'), 'b,a'); assert.equal(foreign, 1);

// A second plugin with the same code, removed in either order.
for (const order of [0, 1]) {
  const keep2 = copy(), off2 = keep2('c', tag('c'));
  J.jsx = native.jsx;
  assert.equal(seen('jsx'), 'c,b,a');
  if (order) { const off = keep('d', tag('d')); assert.equal(seen('jsx'), 'c,d,b,a'); off(); }
  off2(); assert.equal(seen('jsx'), 'b,a');
}

// A handler that fails must not break Steam, and is reported once.
const offBad = keep('bad', () => { throw new Error('boom'); });
assert.equal(seen('jsx'), 'b,a'); seen('jsx');
assert.equal(logs.length, 1); offBad();
// A failure inside Steam's own function must not leave the layers switched off.
J.jsx = () => { throw new Error('steam'); };
assert.throws(() => J.jsx('div', {}), /steam/);
J.jsx = native.jsx; assert.equal(seen('jsx'), 'b,a');

offA(); assert.equal(seen('jsx'), 'b'); offB(); offB();
assert.equal(J.jsx, native.jsx); assert.equal(J.jsxs, native.jsxs);
assert.ok(Object.getOwnPropertyDescriptor(J, 'jsx').writable, 'the plain property is back');

// The outer copy stays when the inner plugin leaves first.
const offInner = keep('a', tag('a')), offOuter = copy()('c', tag('c'));
offInner(); assert.equal(seen('jsx'), 'c'); offOuter(); assert.equal(seen('jsx'), '');

// Unloading leaves a foreign wrapper in place; the chain it still holds must no longer reach our handler.
const offHeld = keep('held', tag('held')), held = J.jsx, wrapper = (t, p, k) => held(t, p, k);
J.jsx = wrapper; assert.equal(seen('jsx'), 'held');
offHeld(); assert.equal(J.jsx, wrapper); assert.equal(seen('jsx'), '', 'an unloaded layer stays silent');
const offNew = keep('new', tag('new')); assert.equal(seen('jsx'), 'new', 'a reloaded plugin acts once'); offNew();
J.jsx = native.jsx;
console.log('{"status":"PASS"}');
