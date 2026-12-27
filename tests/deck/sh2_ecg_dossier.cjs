// Node smoke test for SILENT HILL 2 Live ECG & Survival Dossier components in plugin/dist/index.js
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const indexPath = path.resolve(__dirname, "..", "..", "plugin", "dist", "index.js");
const src = fs.readFileSync(indexPath, "utf8");

// Extract the SH2 helper & component section cleanly
const start = src.indexOf("// SH2 ECG vital monitor and survival dossier");
const end = src.indexOf("function GameHubPanel(");
assert(start > 0 && end > start, "SH2 ECG block must exist before GameHubPanel");
const block = src.slice(start, end);

// Lightweight mock React hooks & element factory
let stateVals = [];
let stateIdx = 0;
let listeners = {};
const ctx = {
  useState: (init) => {
    const idx = stateIdx++;
    if (!(idx in stateVals)) stateVals[idx] = init;
    return [stateVals[idx], (v) => { stateVals[idx] = typeof v === "function" ? v(stateVals[idx]) : v; }];
  },
  useRef: value => ({current:value}),
  useEffect: (fn) => { fn(); },
  h: (tag, props, ...children) => ({ tag, props: props || {}, children: children.flat().filter(Boolean) }),
  t: (k) => k,
  withUnit: (n, unit) => Number(n).toLocaleString('ru-RU', { style: 'unit', unit, unitDisplay: 'short', maximumFractionDigits: 1 }),
  window: {
    addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
    removeEventListener: (ev, fn) => { listeners[ev] = (listeners[ev] || []).filter(f => f !== fn); },
  },
};
vm.createContext(ctx);
vm.runInContext(block + "\nthis.__exports = { sh2VitalMeta, sh2FmtDur, SH2_ECG_CSS, Sh2EcgSvg, Sh2DossierModal, Sh2EcgPill };", ctx);
const { sh2VitalMeta, sh2FmtDur, SH2_ECG_CSS, Sh2EcgSvg, Sh2DossierModal, Sh2EcgPill } = ctx.__exports;

// 1. Vital bands
assert.strictEqual(sh2VitalMeta(100).key, "sh2_vital_fine");
assert.strictEqual(sh2VitalMeta(100).color, "#7ec89b");
assert.strictEqual(sh2VitalMeta(55).key, "sh2_vital_caution");
assert.strictEqual(sh2VitalMeta(25).key, "sh2_vital_danger");
assert.strictEqual(sh2VitalMeta(10).key, "sh2_vital_critical");
assert.strictEqual(sh2VitalMeta(null).key, "sh2_vital_unknown");
assert.strictEqual(sh2FmtDur(3665).replace(/\s/g, " "), "1 ч 1 мин");
assert.strictEqual(sh2FmtDur(0).replace(/\s/g, " "), "0 мин");
assert(SH2_ECG_CSS.includes("@keyframes sh2EcgPulse"));

// 2. Sh2EcgSvg renders pure inline SVG (no copyrighted bitmap img tags)
const svg = Sh2EcgSvg({ hp: 100 });
assert.strictEqual(svg.tag, "svg");
assert.strictEqual(svg.children[0].tag, "path");
assert.strictEqual(svg.children[0].props.stroke, "#7ec89b");

// 3. Sh2DossierModal renders both tabs & closes on Escape, with zero <img> tags
const sampleDossier = {
  health: 85, drinks: 4, syringes: 2, play_seconds: 5400,
  combat_difficulty: "Standard", puzzle_difficulty: "Standard",
  weapons: [{ id: "Pistol", name: "Handgun", kind: "ranged", total_ammo: 18 }],
  pocket: [{ id: "PhotoOfMary", name: "Mary's Photo", qty: 1 }],
  photos: { got: 3, total: 26 }, glimpses: { got: 1, total: 26 },
  memos: { got: 9 }, maps: { got: 2 },
  stats: { kills_total: 12, distance_km: 2.3 },
};
function walk(node, cb) {
  if (!node || typeof node !== "object") return;
  cb(node);
  for (const ch of node.children || []) walk(ch, cb);
}
let closed = false;
stateVals = [0]; stateIdx = 0;
const tab0 = Sh2DossierModal({ dossier: sampleDossier, onClose: () => { closed = true; } });
walk(tab0, n => assert.notStrictEqual(n.tag, "img", "Public SH2 Dossier must not render copyrighted <img> textures"));
// Trigger Escape
(listeners.keydown || []).forEach(fn => fn({ key: "Escape" }));
assert.strictEqual(closed, true, "Escape key must close Sh2DossierModal");

stateVals = [1]; stateIdx = 0;
const tab1 = Sh2DossierModal({ dossier: sampleDossier, onClose: () => {} });
let sawMary = false;
walk(tab1, n => {
  assert.notStrictEqual(n.tag, "img");
  if ((n.children || []).includes("Mary's Photo")) sawMary = true;
});
assert.strictEqual(sawMary, true, "Pocket tab must render pocket items");

// 4. Sh2EcgPill renders health percentage + vital label and supports gamepad DFL.Focusable
stateVals = [false]; stateIdx = 0;
const pill = Sh2EcgPill({ dossier: sampleDossier });
assert(JSON.stringify(pill).includes("85%"));

// 5. Gamepad DFL.Focusable onActivate + onCancel (B button) verification
ctx.DFL = { Focusable: "FocusableMock" };
stateVals = [false]; stateIdx = 0;
const gpadPill = Sh2EcgPill({ dossier: sampleDossier });
const focusNode = gpadPill.children[0];
assert.strictEqual(focusNode.tag, "FocusableMock", "Sh2EcgPill must use DFL.Focusable when present");
assert.strictEqual(typeof focusNode.props.onActivate, "function");
focusNode.props.onActivate();
assert.strictEqual(stateVals[0], true, "Gamepad A (onActivate) must open Sh2DossierModal");

let gpadClosed = false;
stateVals = [0]; stateIdx = 0;
const gpadModal = Sh2DossierModal({ dossier: sampleDossier, onClose: () => { gpadClosed = true; } });
const modalBox = gpadModal.children.find(x => x.props.className === "sh2-dos-box");
assert.strictEqual(modalBox.tag, "FocusableMock");
modalBox.props.onCancel();
assert.strictEqual(gpadClosed, true, "Gamepad B (onCancel) must close Sh2DossierModal");

console.log("sh2_ecg_dossier.cjs: OK");
