// Geometry regression for the Deck game-page overlay (PR #3 + polish).
// Extracts the REAL heroOf()/deckGeometry() (and their constants) from plugin/dist/index.js, runs them in a vm
// against a minimal fake DOM and checks the five layouts we know from the field.
// Usage: node test_deck_hero_geometry.cjs <repo-root>
"use strict";
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm"), assert = require("node:assert/strict");

const root = process.argv[2] || path.resolve(__dirname, "..", "..");
const file = fs.existsSync(path.join(root, "plugin/dist/index.js")) ? path.join(root, "plugin/dist/index.js") : path.join(root, "dist/index.js");
const src = fs.readFileSync(file, "utf8");

// Pull one top-level declaration (from its first line to the first line that is exactly "}") out of the bundle.
function grabFunction(name) {
  const start = src.search(new RegExp("^function " + name + "\\(", "m"));
  assert.ok(start >= 0, "function " + name + " not found in " + file);
  const end = src.indexOf("\n}\n", start);
  assert.ok(end > start, "end of " + name + " not found");
  return src.slice(start, end + 2);
}
function grabConst(name) {
  const m = src.match(new RegExp("^const [^\\n]*\\b" + name + "\\s*=[^\\n]*;$", "m"));
  assert.ok(m, "const " + name + " not found");
  return m[0];
}
const constLines = [...new Set(["DECK_H", "PLAY_BAR", "BAR_GAP"].map(grabConst))];
if (/^const [^\n]*\bHERO_MIN\s*=/m.test(src) && !constLines.some(l => /\bHERO_MIN\s*=/.test(l))) constLines.push(grabConst("HERO_MIN"));
const hasWatch = /^function watchHero\(/m.test(src);
const code = constLines.join("\n") + "\n" + grabFunction("heroOf") + "\n" + grabFunction("deckGeometry") +
  (hasWatch ? "\n" + grabFunction("watchHero") : "") +
  "\nglobalThis.__geo = { heroOf, deckGeometry, DECK_H, PLAY_BAR, BAR_GAP" + (hasWatch ? ", watchHero" : "") + " };";

// Class names as Steam's webpack modules expose them (DFL.appDetailsHeaderClasses).
const CLS = { TopCapsule: "appdetailsheader_TopCapsule_1a2b", HeaderBackgroundImage: "appdetailsheader_HeaderBackgroundImage_3c4d" };
const ctx = { DFL: { appDetailsHeaderClasses: CLS }, Array, Math, Number, console };
vm.createContext(ctx);
vm.runInContext(code, ctx, { filename: "index.js#heroOf+deckGeometry" });
const { heroOf, deckGeometry, DECK_H, PLAY_BAR, BAR_GAP, watchHero } = ctx.__geo;

// ── minimal fake DOM: only what the geometry code is allowed to touch ──
class El {
  constructor(tag, cls = [], h = 0) { this.tagName = tag; this._cls = new Set(cls); this.offsetHeight = h; this.children = []; this.parentElement = null; }
  get classList() { const s = this._cls; return { contains: c => s.has(c) }; }
  get className() { return [...this._cls].join(" "); }
  append(...kids) { for (const k of kids) { k.parentElement = this; this.children.push(k); } return this; }
  get previousElementSibling() { const p = this.parentElement; if (!p) return null; const i = p.children.indexOf(this); return i > 0 ? p.children[i - 1] : null; }
  get nextElementSibling() { const p = this.parentElement; if (!p) return null; const i = p.children.indexOf(this); return p.children[i + 1] || null; }
  querySelector(sel) {
    assert.ok(/^\.[\w-]+$/.test(sel), "unexpected selector " + sel);
    const c = sel.slice(1), walk = n => { for (const k of n.children) { if (k._cls.has(c)) return k; const r = walk(k); if (r) return r; } return null; };
    return walk(this);
  }
  getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: this.offsetHeight, bottom: this.offsetHeight }; }
}
// InnerContainer children as patchAppPage() builds them: [hero, <style> of DeckPanel, .gh-root, PlaySection, Activity…]
function page({ capsuleH, bgH = capsuleH, playH = PLAY_BAR, activityH = 900, capsuleClass = true }) {
  const inner = new El("DIV", ["appdetails_InnerContainer"]);
  const hero = new El("DIV", capsuleClass ? [CLS.TopCapsule] : ["header"], capsuleH);
  hero.append(new El("DIV", [CLS.HeaderBackgroundImage], bgH));
  const style = new El("STYLE");
  const ghRoot = new El("DIV", ["gh-root"], DECK_H);
  const play = new El("DIV", ["appdetails_PlaySection"], playH);
  const activity = new El("DIV", ["appdetails_Activity"], activityH);
  inner.append(hero, style, ghRoot, play, activity);
  return { inner, hero, style, ghRoot, play, activity };
}
const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 1e-9, `${msg}: got ${a}, want ${b}`);
function expectGeo(g, want, label) {
  for (const k of ["s", "rootH", "barBottom", "barRight"]) near(g[k], want[k], `${label}.${k}`);
}
// The numbers the pre-PR deckGeometry(win) produced for a full-window hero — must stay pixel-identical.
function legacy(W, H) {
  const s = H / DECK_H;
  if (Math.abs(s - 1) < 0.02) return { s: 1, rootH: DECK_H, barBottom: PLAY_BAR + BAR_GAP, barRight: W - 28 };
  return { s, rootH: DECK_H, barBottom: (PLAY_BAR + BAR_GAP) / s, barRight: W / s - 28 };
}

const results = [], failures = [];
function scenario(name, fn) {
  try { const detail = fn(); results.push({ name, status: "PASS", ...detail }); }
  catch (e) { failures.push(name); results.push({ name, status: "FAIL", error: String(e && e.message || e) }); }
}

scenario("deck_handheld_854x534_full_hero", () => {
  const win = { innerWidth: 854, innerHeight: 534 }, p = page({ capsuleH: 534 });
  const hero = heroOf(p.style);
  assert.equal(hero, p.hero, "hero must be the TopCapsule before the <style>");
  const g = deckGeometry(win, hero);
  expectGeo(g, legacy(854, 534), "handheld");
  expectGeo(g, { s: 1, rootH: 534, barBottom: 92, barRight: 826 }, "handheld-abs");
  return { geometry: { s: g.s, rootH: g.rootH, barBottom: g.barBottom, barRight: g.barRight } };
});

scenario("deck_docked_1500x844_full_hero", () => {
  const win = { innerWidth: 1500, innerHeight: 844 }, p = page({ capsuleH: 844 });
  const hero = heroOf(p.style);
  assert.equal(hero, p.hero);
  const g = deckGeometry(win, hero);
  expectGeo(g, legacy(1500, 844), "docked");
  near(g.s, 844 / 534, "docked zoom");
  return { geometry: { s: +g.s.toFixed(6), rootH: g.rootH, barBottom: +g.barBottom.toFixed(6), barRight: +g.barRight.toFixed(6) } };
});

scenario("deck_clean_gameview_854x534_capsule454_bg534", () => {
  const win = { innerWidth: 854, innerHeight: 534 }, p = page({ capsuleH: 454, bgH: 534 });
  const hero = heroOf(p.style);
  assert.equal(hero, p.hero);
  const g = deckGeometry(win, hero);
  // .gh-root (and .gh-bg with inset:0 inside it) must reach the bottom of the viewport, behind the transparent Play bar
  assert.equal(g.rootH, 534, "Clean Gameview: .gh-root must not be clipped above the Play bar (rootH)");
  expectGeo(g, legacy(854, 534), "clean-gameview == handheld");
  if ("barInside" in g) assert.equal(g.barInside, true, "barInside");
  return { geometry: { s: g.s, rootH: g.rootH, barBottom: g.barBottom, barRight: g.barRight } };
});

scenario("desktop_bigpicture_1353x761_hero_band_351", () => {
  const win = { innerWidth: 1353, innerHeight: 761 }, p = page({ capsuleH: 351, bgH: 351, activityH: 1200 });
  const hero = heroOf(p.style);
  assert.equal(hero, p.hero);
  const g = deckGeometry(win, hero);
  expectGeo(g, { s: 1, rootH: 351, barBottom: BAR_GAP, barRight: 1353 - 28 }, "desktop-band");
  if ("barInside" in g) assert.equal(g.barInside, false, "barInside");
  return { geometry: { s: g.s, rootH: g.rootH, barBottom: g.barBottom, barRight: g.barRight } };
});

scenario("initial_mount_capsule0_activity1800", () => {
  const win = { innerWidth: 854, innerHeight: 534 }, p = page({ capsuleH: 0, bgH: 0, activityH: 1800 });
  const hero = heroOf(p.style);
  assert.notEqual(hero, p.activity, "heroOf must NEVER pick the Activity feed below the <style>");
  assert.notEqual(hero, p.play, "heroOf must NEVER pick the PlaySection below the <style>");
  assert.notEqual(hero, p.ghRoot, "heroOf must not pick our own .gh-root");
  const g = deckGeometry(win, hero);
  expectGeo(g, legacy(854, 534), "initial-mount falls back to the window");
  // once Steam lays the capsule out, the same element (observed by ResizeObserver) gives the real geometry
  if (hero) { hero.offsetHeight = 534; expectGeo(deckGeometry(win, hero), legacy(854, 534), "after-layout"); }
  return { hero: hero ? hero.className : null, geometry: { s: g.s, rootH: g.rootH, barBottom: g.barBottom, barRight: g.barRight } };
});

// extra edge cases around the five
scenario("edge_hero_taller_than_window_is_clamped", () => {
  const win = { innerWidth: 854, innerHeight: 534 }, p = page({ capsuleH: 900 });
  const g = deckGeometry(win, heroOf(p.style));
  expectGeo(g, legacy(854, 534), "clamped");
  return {};
});
scenario("edge_no_preceding_sibling_falls_back_to_window", () => {
  const win = { innerWidth: 1500, innerHeight: 844 }, inner = new El("DIV"), style = new El("STYLE");
  inner.append(style, new El("DIV", ["appdetails_Activity"], 1800));
  const hero = heroOf(style);
  assert.equal(hero, null, "nothing before <style> → no hero");
  expectGeo(deckGeometry(win, hero), legacy(1500, 844), "no-hero");
  return {};
});
scenario("edge_detached_style_and_null_hero", () => {
  assert.equal(heroOf(null), null); assert.equal(heroOf(new El("STYLE")), null);
  expectGeo(deckGeometry({ innerWidth: 854, innerHeight: 534 }, null), legacy(854, 534), "null-hero");
  return {};
});

// (c) layout timing: the hero appears / is replaced / grows after the first paint and must still be followed.
function fakeWindow(W, H) {
  const ros = [], mos = [], listeners = new Map(), timers = new Map(); let tid = 0;
  class RO { constructor(cb) { this.cb = cb; this.els = new Set(); ros.push(this); } observe(e) { this.els.add(e); } unobserve(e) { this.els.delete(e); } disconnect() { this.els.clear(); this.off = true; } }
  class MO { constructor(cb) { this.cb = cb; mos.push(this); } observe(t, o) { this.t = t; this.o = o; } disconnect() { this.off = true; } }
  return {
    innerWidth: W, innerHeight: H, ResizeObserver: RO, MutationObserver: MO, ros, mos, listeners, timers,
    addEventListener: (n, f) => listeners.set(n, f), removeEventListener: (n, f) => { if (listeners.get(n) === f) listeners.delete(n); },
    setTimeout: (f, t) => { timers.set(++tid, f); return tid; }, clearTimeout: id => timers.delete(id),
    resizeHero(el, h) { el.offsetHeight = h; for (const r of ros) if (!r.off && r.els.has(el)) r.cb([]); },
    mutate() { for (const m of mos) if (!m.off) m.cb([]); },
  };
}
scenario("late_hero_mount_and_replacement_are_observed", () => {
  assert.equal(typeof watchHero, "function", "watchHero() (hero re-observation) not found in index.js");
  const win = fakeWindow(1353, 761), inner = new El("DIV"), style = new El("STYLE");
  inner.append(style, new El("DIV", ["appdetails_Activity"], 1800));
  const seen = []; const stop = watchHero(style, win, g => seen.push(g));
  expectGeo(seen.at(-1), legacy(1353, 761), "no hero yet → window");
  assert.ok(win.mos.length === 1 && win.mos[0].t === inner && win.mos[0].o.childList, "MutationObserver on the container");
  // Steam mounts the capsule (0 px) before our <style>
  const cap = new El("DIV", [CLS.TopCapsule], 0); cap.parentElement = inner; inner.children.unshift(cap); win.mutate();
  assert.ok(win.ros.some(r => r.els.has(cap)), "late hero must be ResizeObserved");
  win.resizeHero(cap, 351);
  expectGeo(seen.at(-1), { s: 1, rootH: 351, barBottom: BAR_GAP, barRight: 1325 }, "late hero laid out as band");
  // React replaces the capsule element
  const cap2 = new El("DIV", [CLS.TopCapsule], 761); cap2.parentElement = inner; inner.children[0] = cap2; win.mutate();
  assert.ok(win.ros.some(r => r.els.has(cap2)) && !win.ros.some(r => r.els.has(cap)), "observer follows the replacement");
  expectGeo(seen.at(-1), legacy(1353, 761), "replacement fills window");
  win.innerHeight = 534; win.innerWidth = 854; cap2.offsetHeight = 534; win.listeners.get("resize")();
  expectGeo(seen.at(-1), legacy(854, 534), "window resize");
  assert.equal(win.timers.size, 3, "bounded retries scheduled");
  stop();
  assert.ok(!win.listeners.has("resize") && win.timers.size === 0 && win.ros.every(r => r.off) && win.mos.every(m => m.off), "dispose cleans up");
  const n = seen.length; win.resizeHero(cap2, 300); win.mutate(); assert.equal(seen.length, n, "no updates after dispose");
  return { updates: n };
});

console.log(JSON.stringify({ file: path.relative(root, file).replace(/\\/g, "/"), status: failures.length ? "FAIL" : "PASS", failures, results }, null, 1));
process.exitCode = failures.length ? 1 : 0;
