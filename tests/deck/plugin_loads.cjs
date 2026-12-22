// Loads the whole shipped bundle the way Decky does and returns the plugin object. No browser, network or device.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const [bundlePath, missing] = process.argv.slice(2);
const source = fs.readFileSync(bundlePath, 'utf8').replace(/export \{ index as default \};?\s*$/, 'globalThis.__plugin = index;');
const gone = new Set((missing || '').split(',').filter(Boolean));
// Decky exports whose class module was not found are plain `undefined`; everything else answers like a component or a class map.
const any = () => new Proxy(function () {}, { get: (_, k) => k === Symbol.toPrimitive ? () => 'x' : k === 'then' ? undefined : any(), apply: () => undefined, construct: () => ({}) });
const DFL = new Proxy({}, { get: (_, k) => gone.has(k) ? undefined : k === 'definePlugin' ? fn => fn : any() });
const React = { createElement: (type, props, ...children) => ({ type, props: { ...props, children } }), Component: class {}, PureComponent: class {}, Fragment: 'Fragment',
  useState: () => [], useRef: () => ({}), useEffect() {}, useLayoutEffect() {}, useMemo: f => f(), useCallback: f => f, memo: f => f, forwardRef: f => f, createContext: () => ({}) };
const api = { call: async () => ({}), callable: () => async () => ({}), routerHook: { addPatch: (_, f) => f, removePatch() {}, addRoute() {}, removeRoute() {}, addGlobalComponent() {}, removeGlobalComponent() {} },
  addEventListener: (_, f) => f, removeEventListener() {}, toaster: { toast() {} }, fetchNoCors: async () => ({}), executeInTab: async () => ({}), injectCssIntoTab: async () => '', removeCssFromTab() {} };
const el = () => ({ style: {}, dataset: {}, classList: { add() {}, remove() {} }, appendChild() {}, append() {}, remove() {}, setAttribute() {}, addEventListener() {}, removeEventListener() {}, querySelectorAll: () => [], querySelector: () => null });
const document = { ...el(), head: el(), body: el(), documentElement: el(), createElement: el, getElementById: () => null, visibilityState: 'visible' };
const window = { DFL, SP_REACT: React, SP_REACTDOM: {}, SP_JSX: { jsx() {}, jsxs() {} }, document, addEventListener() {}, removeEventListener() {}, setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {},
  __DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit: { connect: () => api } };
const errors = [];
const ctx = vm.createContext({ ...window, window, globalThis: undefined, console: { ...console, log() {}, warn() {}, error: (...a) => errors.push(a) }, navigator: { userAgent: '', language: 'en' }, location: { href: '' },
  URL, URLSearchParams, TextDecoder, TextEncoder, Promise, fetch: async () => ({ ok: false, json: async () => ({}) }), MutationObserver: class { observe() {} disconnect() {} }, performance, queueMicrotask });
ctx.globalThis = ctx;
vm.runInContext(source, ctx, { filename: 'index.js' });
const plugin = ctx.__plugin(api);
assert.ok(plugin.title && plugin.content && plugin.icon && typeof plugin.onDismount === 'function', 'incomplete plugin object');
plugin.onDismount();
console.log('{"status":"PASS"}');
process.exit(0);
